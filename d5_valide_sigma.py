"""
d5_valide_sigma.py - controle indicatif (ce n'est pas le sigma du projet) : la mediane des iv des TRADES est-elle proche de la vol de MARCHE de Deribit (mark_iv) ?
En direct : pour les 2 prochaines echeances, 11 strikes hors de la monnaie.
 - vol des trades = mediane de l'iv des trades des 90 dernieres minutes
 - reference     = mark_iv du ticker maintenant (vol de marche calculee par Deribit)
"""
import statistics
import time
from datetime import datetime, timedelta, timezone

import requests

from d4_deribit_test import nom

DERIBIT = "https://www.deribit.com/api/v2"
PAUSE = 0.15
FENETRE_MIN = 90


def get(chemin, **params):
    for essai in range(6):
        r = requests.get(f"{DERIBIT}/{chemin}", params=params, timeout=30)
        if r.status_code == 429:
            time.sleep(2 * (essai + 1))
            continue
        r.raise_for_status()
        return r.json()["result"]
    raise requests.RequestException("429 persistant")


def trades_recents(instrument, debut, fin):
    res = get("public/get_last_trades_by_instrument_and_time", instrument_name=instrument,
              start_timestamp=int(debut.timestamp() * 1000), end_timestamp=int(fin.timestamp() * 1000), count=1000, sorting="asc")
    return res.get("trades", [])


def main():
    maintenant = datetime.now(timezone.utc)
    spot = get("public/get_index_price", index_name="btc_usd")["index_price"]
    centre = round(spot / 1000) * 1000
    e1 = maintenant.replace(hour=8, minute=0, second=0, microsecond=0)
    if e1 <= maintenant:
        e1 += timedelta(days=1)
    print(f"maintenant {maintenant:%Y-%m-%d %H:%M} UTC ; spot {spot:,.0f} ; fenetre trades : {FENETRE_MIN} dernieres minutes")
    ecarts = []
    for ech in (e1, e1 + timedelta(days=1)):
        print(f"\n-- echeance {ech:%Y-%m-%d %H:%M} UTC")
        print("   instrument                 mark_iv  bid_iv  ask_iv | trades  iv_mediane  ecart (trades - mark)")
        for k in range(centre - 5000, centre + 6000, 1000):
            nm = nom(ech, k, "P" if k < spot else "C")
            try:
                t = get("public/ticker", instrument_name=nm)
                tr = trades_recents(nm, maintenant - timedelta(minutes=FENETRE_MIN), maintenant)
            except requests.RequestException as e:
                print(f"   {nm:<26} erreur : {e}"); continue
            ivs = [x["iv"] for x in tr if x.get("iv")]
            med = statistics.median(ivs) if ivs else None
            mark = t.get("mark_iv")
            ec = (med - mark) if (med is not None and mark) else None
            if ec is not None:
                ecarts.append(ec)
            f = lambda v: f"{v:6.1f}" if v is not None else "   -  "
            print(f"   {nm:<26} {f(mark)}  {f(t.get('bid_iv'))}  {f(t.get('ask_iv'))} | {len(ivs):>6}  {f(med)}      {f(ec)}")
            time.sleep(PAUSE)
    if ecarts:
        print(f"\nBilan : {len(ecarts)} strikes compares ; ecart moyen {statistics.mean(ecarts):+.2f} points de vol ; "
              f"ecart absolu moyen {statistics.mean(abs(e) for e in ecarts):.2f} ; pire {max(ecarts, key=abs):+.2f}")


if __name__ == "__main__":
    main()