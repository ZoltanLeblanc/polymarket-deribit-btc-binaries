"""
d3_binance.py - prix de reglement Binance BTCUSDT (bougies 1 min) et controle contre les resultats Polymarket.
Ecrit donnees/binance_reglement.csv
"""
import os
import re
import time
from datetime import timedelta

import pandas as pd
import requests

HOTES = ["https://api.binance.com", "https://data-api.binance.vision"] #  API Binance : bougies d'une minute du bitcoin (règle de règlement des paris) ; la 2e adresse est un miroir de secours
DOSSIER = os.environ.get("BTC_DONNEES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))   # variable d'environnement, sinon ./donnees
PAUSE = 0.1
CHANGEMENT = pd.Timestamp("2026-10-07", tz="UTC")     # le texte des regles change a partir de cet evenement


def bougies(debut, fin):
    """Bougies 1 min dont l'ouverture est dans [debut, fin] ; renvoie {heure_ouverture: cloture}."""
    params = {"symbol": "BTCUSDT", "interval": "1m", "startTime": int(debut.timestamp() * 1000),
              "endTime": int(fin.timestamp() * 1000), "limit": 10}
    for hote in HOTES:
        try:
            r = requests.get(f"{hote}/api/v3/klines", params=params, timeout=30)
            if r.status_code == 200:
                return {pd.to_datetime(k[0], unit="ms", utc=True): float(k[4]) for k in r.json()}
        except requests.RequestException:
            pass
    raise RuntimeError("Binance injoignable : on n'ecrase pas binance_reglement.csv")


def main():
    # --- 1. Preparer la liste des marches a controler
    s = pd.read_csv(os.path.join(DOSSIER, "series_45.csv"), dtype=str)
    s["fin"] = pd.to_datetime(s["fin_utc"], utc=True)
    s = s[s["titre"].str.startswith("Bitcoin above") & (s["closed"] == "True") & (s["resultat"].isin(["OUI", "NON"]))]
    n = s.groupby("event_id")["market_id"].transform("count")
    s = s[(n >= 8) & (s["fin"] >= "2025-09-12")].copy()
    s["K"] = s["question"].map(lambda q: float(re.search(r"above \$?([\d,]+)", q).group(1).replace(",", "")))

    # --- 2. Pour chaque jour, recuperer les deux bougies candidates chez Binance
    lignes = []
    jours = sorted(s["fin"].unique())
    print(f"{len(jours)} jours a controler (du {pd.Timestamp(jours[0]):%Y-%m-%d} au {pd.Timestamp(jours[-1]):%Y-%m-%d})")
    for fin in jours:
        fin = pd.Timestamp(fin)
        b = bougies(fin - timedelta(minutes=2), fin + timedelta(minutes=1))
        time.sleep(PAUSE)
        if not b:                                                    # aucune bougie : probablement un probleme de reponse, on s'arrete
            raise RuntimeError(f"aucune bougie renvoyee pour {fin}")
        lignes.append({"fin": fin, "close_ouverte_a_fin": b.get(fin),
                       "close_ouverte_a_fin_moins_1min": b.get(fin - timedelta(minutes=1))})
    prix = pd.DataFrame(lignes)
    cible = os.path.join(DOSSIER, "binance_reglement.csv")
    prix.to_csv(cible + ".tmp", index=False)                    # d'abord un .tmp : un plantage ne laisse pas un fichier a moitie fini
    os.replace(cible + ".tmp", cible)
    print(f"bougies manquantes : {prix['close_ouverte_a_fin'].isna().sum()} (12:00), "
          f"{prix['close_ouverte_a_fin_moins_1min'].isna().sum()} (11:59)")

    s = s.merge(prix, on="fin", how="left")
    for nom, col in (("bougie ouverte a 12:00 (fin)", "close_ouverte_a_fin"), ("bougie ouverte a 11:59", "close_ouverte_a_fin_moins_1min")):
        ok = s[col].notna()
        predit = (s.loc[ok, col] > s.loc[ok, "K"]).map({True: "OUI", False: "NON"})
        faux = s.loc[ok][predit != s.loc[ok, "resultat"]]
        avant, apres = faux["fin"] < CHANGEMENT, faux["fin"] >= CHANGEMENT
        print(f"\n--- Regle : cloture de la {nom}")
        print(f"   marches compares : {ok.sum()} ; desaccords : {len(faux)} (avant 07/10/2026 : {avant.sum()}, depuis : {apres.sum()})")
        for _, f in faux.head(8).iterrows():
            print(f"   {f['fin']:%Y-%m-%d %H:%M}  K={f['K']:.0f}  Polymarket={f['resultat']}  Binance={f[col]:.2f}")


if __name__ == "__main__":
    main()