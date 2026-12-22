from datetime import timedelta
import pandas as pd

from a2_sigma import sigma_par_strike               # fonction 2 : σ par strike (Deribit)
from a3_pricing import binaires                     # fonction 4 : prix A et B de la binaire
from a4_polymarket import marches_du_jour, prix_polymarket
from d4_deribit_test import spot_binance


def compare_jour(jour, heure_obs=(15, 30)):
    """Retourne un tableau : pour chaque strike K du jour, le prix Polymarket et les 2 prix Deribit.
    jour : "2026-11-06" ; heure_obs : heure UTC d'observation, la veille (15:30).
    Colonnes : K, poly (prix OUI), A (N(d2)), B (call spread), A_moins_poly, B_moins_poly,
    sigma (σ interpolé à l'heure de règlement), age_min (ancienneté du prix Polymarket)."""
    marches, fin = marches_du_jour(jour)
    e1 = fin.replace(hour=8, minute=0, second=0, microsecond=0)    # échéance Deribit du jour J, 08:00 UTC
    e2 = e1 + timedelta(days=1)                                    # échéance suivante, J+1 08:00 UTC
    t = (e1 - timedelta(days=1)).replace(hour=heure_obs[0], minute=heure_obs[1])   # la veille à 15:30 UTC
    F = spot_binance(t - timedelta(minutes=1))                     # spot à 15:29:59 (bougie ouverte à 15:29), jamais après t
    sig1 = sigma_par_strike(e1, t)                    # {K: (σ, n)} pour l'échéance J
    sig2 = sigma_par_strike(e2, t)                    # {K: (σ, n)} pour l'échéance J+1
    
    lignes = []
    for k in sorted(marches):
        pm = prix_polymarket(k, t)
        if pm is None:
            continue                                               # pas de prix Polymarket : on saute
        poly, age = pm
        try:
            A, B, sigma = binaires(k, t, fin, e1, sig1, e2, sig2, F)
        except ValueError:
            continue                                               # K hors de la zone couverte par Deribit
        lignes.append({"K": k, "poly": poly, "A": A, "B": B,
                       "A_moins_poly": A - poly, "B_moins_poly": B - poly,
                       "sigma": sigma, "age_min": age})
    return pd.DataFrame(lignes)


if __name__ == "__main__":
    tab = compare_jour("2026-11-06")
    print(tab.round(3).to_string(index=False))