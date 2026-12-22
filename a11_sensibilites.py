"""a11_sensibilites.py : refait A et B avec des variantes pour voir si l'ecart de a10 resiste.
Variantes : base ; sigma +3 pts ; sigma -3 pts ; forward = index Deribit au lieu du spot Binance.
Ecrit sensibilites.csv (relancable), affiche le resume, puis explique les jours sans ligne."""
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from a2_sigma import sigma_par_strike, trades_avant_t
from a3_pricing import binaires
from a4_polymarket import marches_du_jour, prix_polymarket
from a10_stats import newey_west
from d4_deribit_test import spot_binance

DOSSIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees"))
FICHIER = DOSSIER / "sensibilites.csv"
DEBUT, FIN = date(2025, 10, 1), date(2026, 12, 6)
CHOC = 0.03                       # choc de sigma : 3 points de vol (0.45 -> 0.48)
PAUSE_S = 2


def contexte(jour):
    """Retourne (marches, fin, e1, e2, t) du jour J, comme dans compare_jour.
    Ex : "2026-11-06" -> e1 = 06/11 08:00 UTC, e2 = 07/11 08:00 UTC, t = 05/11 15:30 UTC."""
    marches, fin = marches_du_jour(jour)
    e1 = fin.replace(hour=8, minute=0, second=0, microsecond=0)      # echeance Deribit du jour J
    e2 = e1 + timedelta(days=1)                                      # echeance suivante
    t = (e1 - timedelta(days=1)).replace(hour=15, minute=30)         # la veille a 15:30 UTC
    return marches, fin, e1, e2, t


def decale(sig, dv):
    """Retourne une copie de {K: (sigma, n)} ou chaque sigma est augmente de dv (0.03 = +3 pts)."""
    return {k: (s + dv, n) for k, (s, n) in sig.items()}


def forward_deribit(e1, t):
    """Retourne le dernier index Deribit connu avant t (un seul F pour cette variante ; a2 utilise l'index de chaque trade)."""
    return trades_avant_t(e1, t).sort_values("t").index_price.iloc[-1]


def jour_variantes(jour):
    """Retourne un DataFrame : une ligne par strike, avec poly et A/B pour chaque variante.
    Colonnes A_base, B_base, A_sp, B_sp (sigma +3), A_sm, B_sm (sigma -3), A_der, B_der (forward Deribit)."""
    marches, fin, e1, e2, t = contexte(jour)
    F_bin, F_der = spot_binance(t - timedelta(minutes=1)), forward_deribit(e1, t)   # les 2 forwards (spot a 15:29:59)
    sig1, sig2 = sigma_par_strike(e1, t), sigma_par_strike(e2, t)    # sigma de base, calcule une fois
    variantes = {"base": (F_bin, 0.0), "sp": (F_bin, CHOC), "sm": (F_bin, -CHOC), "der": (F_der, 0.0)}
    sigmas = {v: (decale(sig1, dv), decale(sig2, dv)) for v, (F, dv) in variantes.items()}
    lignes = []
    for k in sorted(marches):
        pm = prix_polymarket(k, t)
        if pm is None:
            continue                                                 # pas de prix Polymarket
        ligne = {"jour": jour, "K": k, "poly": pm[0], "age_min": pm[1], "F_bin": F_bin, "F_der": F_der}
        try:
            for v, (F, dv) in variantes.items():
                s1, s2 = sigmas[v]
                A, B, _ = binaires(k, t, fin, e1, s1, e2, s2, F)
                ligne["A_" + v], ligne["B_" + v] = A, B
        except ValueError:
            continue                                                 # K hors de la zone couverte
        lignes.append(ligne)
    return pd.DataFrame(lignes)


def boucle():
    """Pour chaque jour de DEBUT a FIN : calcule les variantes et ajoute au CSV. Relancable (saute les jours faits)."""
    faits = set(pd.read_csv(FICHIER)["jour"]) if FICHIER.exists() else set()
    for i in range((FIN - DEBUT).days + 1):
        jour = (DEBUT + timedelta(days=i)).isoformat()
        if jour in faits:
            continue
        try:
            tab = jour_variantes(jour)
        except Exception as e:                                       # reseau, marche absent, etc.
            print(jour, "ERREUR", repr(e)[:100])
            continue
        if tab.empty:
            continue
        tab.to_csv(FICHIER, mode="a", header=not FICHIER.exists(), index=False)
        print(jour, len(tab), "lignes")
        time.sleep(PAUSE_S)


def resume():
    """Affiche, pour chaque variante, l'ecart moyen A/B - poly (moyenne par jour, Newey-West) en points."""
    d = pd.read_csv(FICHIER)
    print(f"{len(d)} lignes, {d['jour'].nunique()} jours")
    print("ecart forward Deribit - Binance : moyenne %.1f $ (%.3f %%)" % (
        (d.F_der - d.F_bin).mean(), 100 * ((d.F_der - d.F_bin) / d.F_bin).mean()))
    for v, nom in (("base", "base"), ("sp", "sigma +3 pts"), ("sm", "sigma -3 pts"), ("der", "forward Deribit")):
        txt = f"{nom:<16}"
        for m in ("A", "B"):
            par_jour = (d[f"{m}_{v}"] - d["poly"]).groupby(d["jour"]).mean().sort_index()   # un point par jour
            moy, se = newey_west(par_jour.values)
            txt += f" | {m} {100*moy:+.2f} pt (se {100*se:.2f})"
        print(txt)


def diagnostic(jour):
    """Retourne la raison pour laquelle un jour n'a aucune ligne dans resultats_smile.csv."""
    try:
        marches, fin, e1, e2, t = contexte(jour)
    except Exception as e:
        return "pas de marche : " + repr(e)[:60]
    if not (DOSSIER / f"poly_trades_{jour}.csv").exists():
        return "pas de fichier poly_trades"
    if not sigma_par_strike(e1, t):
        return "sigma vide pour e1 (J 08:00 UTC)"
    if not sigma_par_strike(e2, t):
        return "sigma vide pour e2 (J+1 08:00 UTC)"
    if not [k for k in marches if prix_polymarket(k, t) is not None]:
        return "aucun trade Polymarket avant t"
    return "aucun strike dans la zone Deribit (+-6 % de F)"


def main():
    """Lance la boucle, le resume, puis le diagnostic des jours sans ligne."""
    boucle()
    resume()
    faits = set(pd.read_csv(DOSSIER / "resultats_smile.csv")["jour"])
    print("\nJours sans ligne dans resultats_smile.csv :")
    for i in range((FIN - DEBUT).days + 1):
        jour = (DEBUT + timedelta(days=i)).isoformat()
        if jour not in faits:
            print(jour, "->", diagnostic(jour))


if __name__ == "__main__":
    main()