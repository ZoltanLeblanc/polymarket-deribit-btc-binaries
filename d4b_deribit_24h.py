"""
d4b_deribit_24h.py - meme test que d4, mais sur 24 h (J-1 08:00 -> J 08:00 UTC), decoupe en blocs de 3 h.
Pendant tout ce temps, les echeances J 08:00 et J+1 08:00 existent encore et encadrent le reglement (J 16/17:00 UTC).
"""
import time
from datetime import datetime, timedelta, timezone

from d4_deribit_test import nom, spot_binance, existe, trades

JOURS = ["2026-01-15", "2026-07-15", "2026-11-02"]
PAUSE = 0.15

# On reutilise les fonctions de d4_deribit_test.py 

def main():
    for jour in JOURS:
        j0 = datetime.fromisoformat(jour).replace(tzinfo=timezone.utc)
        debut, fin = j0 - timedelta(hours=16), j0 + timedelta(hours=8)          # J-1 08:00 -> J 08:00
        spot = spot_binance(j0 - timedelta(hours=8))                           # J-1 16:00 : spot de reference (la fenetre va de J-1 08:00 a J 08:00)
        centre = round(spot / 1000) * 1000
        print(f"\n=== {jour} : spot Binance J-1 16:00 UTC = {spot:,.0f} ; fenetre {debut:%d/%m %H:%M} -> {fin:%d/%m %H:%M} UTC")
        for echeance in (j0 + timedelta(hours=8), j0 + timedelta(days=1, hours=8)):
            t_ms = []
            for k in range(centre - 5000, centre + 6000, 1000):                 # 11 strikes, hors de la monnaie
                nm = nom(echeance, k, "P" if k < spot else "C")
                if existe(nm):
                    t_ms += [x["timestamp"] for x in trades(nm, debut, fin)]
                time.sleep(PAUSE)
            print(f"  -- echeance {echeance:%Y-%m-%d %H:%M} UTC : {len(t_ms)} trades sur 24 h (11 strikes)")
            print("     bloc UTC (3 h)            trades   tranches_5min_non_vides")
            for b in range(8):
                a, z = debut + timedelta(hours=3 * b), debut + timedelta(hours=3 * b + 3)
                dans = [t for t in t_ms if a.timestamp() * 1000 <= t < z.timestamp() * 1000]
                tr5 = {int((t - a.timestamp() * 1000) // 300000) for t in dans}
                print(f"     {a:%d/%m %H:%M}-{z:%H:%M}        {len(dans):>6}    {len(tr5):>3}/36")


if __name__ == "__main__":
    main()