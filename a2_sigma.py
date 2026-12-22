from datetime import timedelta
from pathlib import Path
from a3_pricing import annees, vol_implicite_deribit, vol_implicite_deribit_put   

import math 
import numpy as np
import pandas as pd
import os 
from d4_deribit_test import nom                       # nom(e, K, "C") -> "BTC-5NOV26-82000-C"

DOSSIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees"))            # contient trades_AAAA-MM-JJ.csv
DEMI_VIE_MIN = 45                                     # un trade vieux de 45 min compte moitie moins
PAS_GRILLE = 500      # ecart entre les points renvoyes (en $)
POIDS_MIN = 0.5       # un strike compte s'il a au moins l'equivalent d'un demi trade tout frais
NB_MIN = 5            # il faut au moins 5 strikes pour ajuster une parabole
LARGEUR_MAX = 0.06     # on ne lit la parabole que pour |ln(K/F)| <= 6 % (au-dela, elle explose)

def trades_avant_t(echeance, t):
    """Retourne le DataFrame des trades normaux de l'echeance, executes avant t.
    t = la veille a 15:30 UTC du jour de marche J : le fichier lu est trades_J.csv.
    Colonnes ajoutees : t (datetime UTC), K (strike), type ("C" ou "P").
    Ex : BTC-5NOV26-82000-C | K=82000 | C | mark=0.001086 (BTC) | index=80367.25 ($) | 15:28:31 UTC (559 trades le 05/11)."""
    jour = (t + timedelta(days=1)).strftime("%Y-%m-%d")                 # J = lendemain de t
    d = pd.read_csv(DOSSIER / f"trades_{jour}.csv")
    d["t"] = pd.to_datetime(d.timestamp, unit="ms", utc=True)           # ms -> datetime UTC
    d = d[d.instrument_name.str.split("-").str[1] == nom(echeance, 0, "C").split("-")[1]]   # echeance exacte (ex. 7NOV26, pas 27NOV26)
    normaux = d.block_trade_id.isna() & d.combo_id.isna() & d.liquidation.isna() # ni bloc, ni combo, ni liquidation
    d = d[normaux & (d.t <= t)].copy()                                  # que le passe : pas de look-ahead
    d["K"] = d.instrument_name.str.split("-").str[2].astype(int)
    d["type"] = d.instrument_name.str[-1]
    return d


def vol_du_trade(r, echeance):
    """Retourne la vol implicite (decimal, 0.45 = 45 %) d'un trade, a partir de son mark_price.
    r : une ligne de trades_avant_t ; echeance : datetime UTC 08:00. NaN si le calcul est impossible."""
    F = r.index_price                                     # forward = index au moment du trade (r = 0)
    T = annees(r.t, echeance)                             # temps restant en annees
    if T <= 0:
        return np.nan                                     # echeance deja passee
    f = vol_implicite_deribit if r.type == "C" else vol_implicite_deribit_put
    try:
        return f(r.mark_price, r.index_price, F, r.K, T)  # prix de marquage -> vol
    except ValueError:
        return np.nan                                     # prix hors bornes : on ignore ce trade


def ajoute_vols(d, echeance):
    """Ajoute a d la colonne 'vol' (decimal) : la vol de marquage de chaque trade."""
    d["vol"] = [vol_du_trade(r, echeance) for r in d.itertuples()]  # itertupes parcourt chaque tuples de d
    return d.dropna(subset=["vol"])                       # on retire les trades sans vol

def points(d, t):
    """Retourne (x, s, w, F) a partir des trades avec vol (sortie de ajoute_vols) :
    x = ln(K/F) par strike, s = vol moyenne ponderee par strike (en %), w = poids total du strike,
    F = dernier index connu avant t. Un trade vieux de DEMI_VIE_MIN minutes compte moitie moins."""
    d = d.copy()
    d["w"] = 0.5 ** ((t - d.t).dt.total_seconds() / 60 / DEMI_VIE_MIN)   # poids de recence (1 = a l'instant t)
    d["wv"] = d.w * d.vol                                                # poids x vol, pour la moyenne
    F = d.sort_values("t").index_price.iloc[-1]                          # F de reference : dernier index avant t
    g = d.groupby("K").agg(w=("w", "sum"), wv=("wv", "sum"))             # une ligne par strike
    s = g.wv / g.w * 100                                                 # moyenne ponderee, en %
    x = np.log(g.index.values / F)                                       # position du strike : ln(K/F)
    return x, s.values, g.w.values, F


def courbe(x, s, w):
    """Retourne (a, b, c) de la parabole sigma = a + b*x + c*x**2 (moindres carres ponderes)."""
    c, b, a = np.polyfit(x, s, 2, w=np.sqrt(w))          # polyfit renvoie [c, b, a]
    return a, b, c

def sigma_par_strike(echeance, t):
    """Retourne {K: (sigma, n)} : sigma (decimal, 0.45 = 45 %) lue sur la parabole, tous les 500 $,
    entre le plus petit et le plus grand strike observe (pas d'extrapolation), limite a +-6 % de F ; n = nb de trades utilises.
    Renvoie {} si moins de 5 strikes ont des trades recents."""
    d = ajoute_vols(trades_avant_t(echeance, t), echeance)     # trades normaux avant t, avec leur vol
    if d.empty:
        return {}
    x, s, w, F = points(d, t)                                  # un point par strike
    K = np.round(F * np.exp(x)).astype(int)                    # strikes correspondants (x = ln(K/F))
    garde = w >= POIDS_MIN                                     # on retire les strikes sans trade recent
    if garde.sum() < NB_MIN:
        return {}
    a, b, c = courbe(x[garde], s[garde], w[garde])             # parabole en %
    bas = max(K[garde].min(), F * math.exp(-LARGEUR_MAX))       # borne basse : strike observe ou -6 %
    haut = min(K[garde].max(), F * math.exp(LARGEUR_MAX))       # borne haute : strike observe ou +6 %
    debut = math.ceil(bas / PAS_GRILLE) * PAS_GRILLE            # premier multiple de 500 dans la zone
    resultat = {}
    for k in range(debut, int(haut) + 1, PAS_GRILLE):
        xk = math.log(k / F)                                   # position du strike k
        resultat[k] = ((a + b * xk + c * xk**2) / 100, len(d)) # % -> decimal
    return resultat