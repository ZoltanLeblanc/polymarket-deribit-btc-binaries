"""a10_stats.py : statistiques descriptives sur resultats_smile.csv (aucun appel reseau).
Ecart modele - Polymarket, par jour, avec erreur standard Newey-West ; calibration et Brier."""
import os
from pathlib import Path
import numpy as np
import pandas as pd

DOSSIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees"))
RETARDS = 5                       # retards Newey-West (jours)
CHANGEMENT_REGLE = "2026-10-07"   # a partir de ce jour J, le marche se regle sur la bougie ouverte a 11:59 (voir a1_reglement.py)
CHANGEMENT_FRAIS = "2026-11-22"   # 1er jour J observe apres le changement de frais (hypothese : 20/11 23:59 UTC, date non verifiee)


def charge():
    """Retourne le DataFrame des resultats avec une colonne y (1 si close Binance > K, 0 sinon, vide si reglement inconnu).
    Ex : jour 2026-11-01, K 78000, close 77500 -> y = 0.
    La bougie de reglement change le 07/10/2026 (meme regle que a1_reglement.py)."""
    d = pd.read_csv(DOSSIER / "resultats_smile.csv")
    r = pd.read_csv(DOSSIER / "binance_reglement.csv")
    r["jour"] = pd.to_datetime(r["fin"]).dt.strftime("%Y-%m-%d")      # jour de reglement J
    d = d.merge(r[["jour", "close_ouverte_a_fin", "close_ouverte_a_fin_moins_1min"]], on="jour", how="left")
    d["close_reglement"] = np.where(d["jour"] < CHANGEMENT_REGLE,
                                    d["close_ouverte_a_fin"],               # avant : bougie ouverte a l'heure de fin
                                    d["close_ouverte_a_fin_moins_1min"])    # depuis : bougie ouverte une minute avant
    d["y"] = np.where(d["close_reglement"].isna(), np.nan,
                      (d["close_reglement"] > d["K"]).astype(float))  # 1 si Close > K, vide si reglement inconnu
    return d


def newey_west(x, retards=RETARDS):
    """Retourne (moyenne, erreur standard Newey-West) d'une serie x (un point par jour)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    e = x - x.mean()
    v = e @ e / n                                                     # variance (retard 0)
    for l in range(1, retards + 1):
        v += 2 * (1 - l / (retards + 1)) * (e[l:] @ e[:-l]) / n       # covariances ponderees (Bartlett)
    return x.mean(), np.sqrt(v / n)


def ligne(d, nom):
    """Affiche une ligne : nb de lignes, nb de jours, ecart moyen de A et de B en points (par jour, puis NW)."""
    txt = f"{nom:<22} lignes {len(d):>5} jours {d['jour'].nunique():>4}"
    for c, lab in (("A_moins_poly", "A"), ("B_moins_poly", "B")):
        par_jour = d.groupby("jour")[c].mean().sort_index()           # un point par jour : les strikes d'un jour se ressemblent
        m, se = newey_west(par_jour.values)
        txt += f" | {lab} {100*m:+.2f} pt (se {100*se:.2f}, t {m/se:+.1f})"
    print(txt)


def brier(d):
    """Affiche le score de Brier (plus bas = mieux) de Polymarket, A et B, et la difference B - poly."""
    d = d.dropna(subset=["y"])                                        # le Brier a besoin du resultat
    for c in ("poly", "A", "B"):
        print(f"Brier {c:<5} {np.mean((d[c] - d['y'])**2):.4f}")
    diff = ((d["B"] - d["y"])**2 - (d["poly"] - d["y"])**2)           # <0 : B plus precis que Polymarket
    m, se = newey_west(diff.groupby(d["jour"]).mean().sort_index().values)
    print(f"Brier B - poly {m:+.4f} (se {se:.4f}, t {m/se:+.1f})")


def calibration(d):
    """Affiche, par tranche de prix Polymarket, la frequence reelle de y (calibre si ~ prix moyen)."""
    d = d.dropna(subset=["y"])                                        # idem : resultat requis
    tranche = pd.cut(d["poly"], [0, .1, .3, .5, .7, .9, 1.0], include_lowest=True)
    t = d.groupby(tranche, observed=True).agg(n=("y", "size"), prix=("poly", "mean"), reel=("y", "mean"))
    print(t.round(3).to_string())


def main():
    """Enchaine tous les tableaux."""
    d = charge()
    print("Ecarts modele - Polymarket (moyenne par jour, Newey-West)")
    ligne(d, "tout")
    ligne(d[d["age_min"] <= 5], "prix <= 5 min")
    ligne(d[d["sigma"].between(0.3, 0.9)], "sigma 30-90 %")
    ligne(d[d["jour"] < CHANGEMENT_FRAIS], "avant changement frais")
    ligne(d[d["jour"] >= CHANGEMENT_FRAIS], "apres changement frais")
    print("\nPar mois")
    for m, g in d.groupby(d["jour"].str[:7]):
        ligne(g, m)
    print("\nScore de Brier"); brier(d)
    print("\nCalibration de Polymarket"); calibration(d)


if __name__ == "__main__":
    main()