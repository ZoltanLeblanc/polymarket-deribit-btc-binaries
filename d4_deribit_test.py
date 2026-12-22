"""
d4_deribit_test.py - fonctions communes et controle : les options Deribit autour du prix existent-elles, et y a-t-il assez de trades ?
"""
import time
from datetime import datetime, timedelta, timezone

import requests

DERIBIT = "https://www.deribit.com/api/v2"  # API en direct de Deribit : instruments, tickers (aujourd'hui)
HISTORIQUE = "https://history.deribit.com/api/v2" # meme API mais pour l'HISTORIQUE des trades (passe)
BINANCE = ["https://api.binance.com", "https://data-api.binance.vision"] # pour connaitre le prix du bitcoin (spot)
JOURS = ["2026-01-15", "2026-07-15", "2026-11-02"] # hiver, ete, juste apres le changement d'heure US
MOIS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"] # mois comme Deribit les ecrit
PAUSE = 0.15


def nom(echeance, strike, type_):
    """Construit le nom Deribit d'une option, par exemple BTC-15JAN26-96000-C.
    Jour SANS zero devant (5JAN26, pas 05JAN26), mois en 3 lettres, annee sur 2 chiffres, strike, puis C (call) ou P (put)."""
    return f"BTC-{echeance.day}{MOIS[echeance.month - 1]}{echeance:%y}-{int(strike)}-{type_}"


def spot_binance(t):
    """Prix du bitcoin (cloture de la bougie 1 minute ouverte a l'heure t) sur Binance."""
    ms = int(t.timestamp() * 1000)
    p = {"symbol": "BTCUSDT", "interval": "1m", "startTime": ms, "limit": 1}
    for h in BINANCE:
        try:
            r = requests.get(f"{h}/api/v3/klines", params=p, timeout=30)
            k = r.json() if r.status_code == 200 else []
            if k and k[0][0] == ms:                      # bonne bougie, pas une plus tardive
                return float(k[0][4])
        except requests.RequestException:
            pass
    raise RuntimeError("Binance injoignable ou bougie absente")


def existe(instrument):
    """Vrai si Deribit connait cette option (meme expiree). Faux si le nom n'existe pas."""
    r = requests.get(f"{DERIBIT}/public/get_instrument", params={"instrument_name": instrument}, timeout=30)
    return r.status_code == 200 and "result" in r.json()


def trades(instrument, debut, fin):
    """Tous les trades d'une option entre debut et fin (1 000 maximum par appel, donc on pagine)."""
    out, d = [], int(debut.timestamp() * 1000)
    f = int(fin.timestamp() * 1000)
    for _ in range(50):
        r = requests.get(f"{HISTORIQUE}/public/get_last_trades_by_instrument_and_time", timeout=60,
                         params={"instrument_name": instrument, "start_timestamp": d, "end_timestamp": f,
                                 "count": 1000, "sorting": "asc"})
        r.raise_for_status()
        res = r.json().get("result", {})
        t = res.get("trades", [])
        out += t
        if not res.get("has_more") or not t:
            break
        d = t[-1]["timestamp"] + 1
        time.sleep(PAUSE)
    return out


def main():
    for jour in JOURS:
        j0 = datetime.fromisoformat(jour).replace(tzinfo=timezone.utc)  # J a 00:00 UTC
        debut, fin = j0, j0 + timedelta(hours=8)                        # fenetre d'observation : J 00:00 -> 08:00 UTC
        spot = spot_binance(j0 + timedelta(hours=7))                    # prix du bitcoin a 07:00 UTC
        centre = round(spot / 1000) * 1000                              # le strike rond le plus proche (ex. 96 256 -> 96 000)
        print(f"\n=== {jour} : spot Binance 07:00 UTC = {spot:,.0f} ; fenetre {debut:%H:%M}-{fin:%H:%M} UTC (96 tranches de 5 min)")
        for echeance in (j0 + timedelta(hours=8), j0 + timedelta(days=1, hours=8)):
            print(f"  -- echeance {echeance:%Y-%m-%d %H:%M} UTC")
            print("     instrument                   existe  trades  avec_iv  tranches_5min_non_vides")
            tranches_union, total = set(), 0
            for k in range(centre - 4000, centre + 5000, 1000):
                nm = nom(echeance, k, "P" if k < spot else "C")
                ex = existe(nm); time.sleep(PAUSE)
                tr = trades(nm, debut, fin) if ex else []
                time.sleep(PAUSE)
                tr = [x for x in tr if debut.timestamp() * 1000 <= x["timestamp"] <= fin.timestamp() * 1000]
                tranches = {int((x["timestamp"] - debut.timestamp() * 1000) // 300000) for x in tr}
                tranches_union |= tranches
                total += len(tr)
                print(f"     {nm:<28} {'oui' if ex else 'NON':<6} {len(tr):>6}  {sum(1 for x in tr if x.get('iv')):>7}  {len(tranches):>3}/96")
            print(f"     TOTAL 9 strikes : {total} trades ; tranches de 5 min avec au moins un trade : {len(tranches_union)}/96")


if __name__ == "__main__":
    main()