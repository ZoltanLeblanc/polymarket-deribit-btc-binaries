"""
d4c_echantillon.py - densite des trades Deribit sur 30 jours tires au hasard.
Fenetre : J-1 14:00 -> 17:00 UTC. 11 strikes autour du spot, echeances J et J+1 (08:00 UTC).
Ecrit donnees/deribit_echantillon.csv
"""
import os
import random
import time
from datetime import timedelta

import pandas as pd

from d4_deribit_test import nom, spot_binance, existe, trades

DOSSIER = os.environ.get("BTC_DONNEES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))   # variable d'environnement, sinon ./donnees
PAUSE = 0.15
JOURS_SEMAINE = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
SEUIL_TRADES, SEUIL_TRANCHES = 40, 20       # critere provisoire « exploitable » par echeance : >= 40 trades et >= 20 tranches de 5 min sur 36


def main():
    s = pd.read_csv(os.path.join(DOSSIER, "series_45.csv"), dtype=str)
    s["fin"] = pd.to_datetime(s["fin_utc"], utc=True)
    s = s[s["titre"].str.startswith("Bitcoin above") & (s["closed"] == "True")]
    s = s[s.groupby("event_id")["market_id"].transform("count") >= 8]
    jours = sorted({f.normalize() for f in s["fin"] if f >= pd.Timestamp("2025-09-15", tz="UTC")})
    semaine = [j for j in jours if (j - timedelta(days=1)).weekday() < 5]
    weekend = [j for j in jours if (j - timedelta(days=1)).weekday() >= 5]
    random.seed(1)
    tirage = sorted(random.sample(semaine, 20) + random.sample(weekend, 10))
    print(f"{len(jours)} jours possibles ({len(semaine)} dont la veille est en semaine, {len(weekend)} dont la veille est un week-end) ; tirage : 30")
    lignes = []
    print("J            veille  spot     | echeance J : trades tranches | echeance J+1 : trades tranches | exploitable (J, J+1)")
    for j in tirage:
        debut, fin = j - timedelta(hours=10), j - timedelta(hours=7)          # J-1 14:00 -> 17:00
        spot = spot_binance(j - timedelta(hours=8.5))
        centre = round(spot / 1000) * 1000
        res = {}
        for nomc, ech in (("J", j + timedelta(hours=8)), ("J1", j + timedelta(days=1, hours=8))):
            ts = []
            for k in range(centre - 5000, centre + 6000, 1000):
                nm = nom(ech, k, "P" if k < spot else "C")
                if existe(nm):
                    ts += [x["timestamp"] for x in trades(nm, debut, fin)]
                time.sleep(PAUSE)
            tr5 = {int((t - debut.timestamp() * 1000) // 300000) for t in ts}
            res[nomc] = (len(ts), len(tr5))
        ok = {c: res[c][0] >= SEUIL_TRADES and res[c][1] >= SEUIL_TRANCHES for c in res}
        veille = JOURS_SEMAINE[(j - timedelta(days=1)).weekday()]
        print(f"{j:%Y-%m-%d}   {veille}   {spot:>7,.0f} | {res['J'][0]:>14} {res['J'][1]:>5}/36 | {res['J1'][0]:>16} {res['J1'][1]:>5}/36 | {ok['J']!s:>5} {ok['J1']!s:>5}")
        lignes.append({"jour": f"{j:%Y-%m-%d}", "veille": veille, "spot": spot, "trades_J": res["J"][0], "tranches_J": res["J"][1],
                       "trades_J1": res["J1"][0], "tranches_J1": res["J1"][1], "ok_J": ok["J"], "ok_J1": ok["J1"]})
    d = pd.DataFrame(lignes)
    d.to_csv(os.path.join(DOSSIER, "deribit_echantillon.csv"), index=False)
    d["semaine"] = d["veille"].isin(JOURS_SEMAINE[:5])
    d["les_deux_ok"] = d["ok_J"] & d["ok_J1"]
    print("\nPart de jours ou les DEUX echeances sont exploitables :")
    print(d.groupby("semaine")["les_deux_ok"].agg(["sum", "count", "mean"]).rename(index={True: "veille en semaine", False: "veille en week-end"}).round(2).to_string())


if __name__ == "__main__":
    main()