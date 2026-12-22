"""
a1_reglement.py - FONCTION 1 : prix Binance qui regle un marche Polymarket.
Entree : fin (datetime UTC = fin de l'evenement, 16:00 ou 17:00 UTC)
Sortie : close de la bougie 1 min Binance BTCUSDT retenue
"""
from datetime import datetime, timedelta, timezone

import requests

# Hotes Binance : le 2e sert de secours si le 1er est bloque
HOTES = ["https://api.binance.com", "https://data-api.binance.vision"]

# Date a partir de laquelle on prend la bougie ouverte a 11:59 (cloture a 12:00:00) (règle polymarket, avant cette date, polymarket se référait à la bougie ouverte à 12:00:00)
CHANGEMENT = datetime(2026, 10, 7, tzinfo=timezone.utc)


def close_bougie(ouverture):
    """close de la bougie 1 min ouverte a `ouverture` (datetime UTC)."""
    ms = int(ouverture.timestamp() * 1000)              # Binance veut des millisecondes
    for hote in HOTES:
        try:
            r = requests.get(f"{hote}/api/v3/klines", timeout=30,               # /api/v3/klines désigne la fonction « bougies » de Binance : version 3 de l'API, puis les bougies (« klines » est le nom Binance des bougies).
                             params={"symbol": "BTCUSDT", "interval": "1m",
                                     "startTime": ms, "limit": 1})
            r.raise_for_status()
            k = r.json()                                # liste de bougies : [open_time, open, high, low, close, ...]
            # Exemple de reponse Binance (limit=1) : une liste contenant 1 bougie
            # [[1793984400000,   <- k[0][0] : heure d'ouverture (ms) = 17:00 UTC le 06/11/2026
            #   "...", "...", "...",   <- k[0][1:4] : open, high, low
            #   "75996.01",      <- k[0][4] : close  (celui qu'on garde)
            #   "12.3", ...]]    <- volume et autres champs (inutiles pour nous)
            if k and k[0][0] == ms:                     # on verifie que c'est bien la bougie demandee
                return float(k[0][4])                   # k[4] = close (texte -> nombre)
        except requests.RequestException:
            continue                                    # on essaie l'hote suivant
    raise ValueError(f"pas de bougie Binance pour {ouverture}")


def prix_reglement(fin):
    """Prix qui regle un marche dont l'evenement se termine a `fin` (UTC)."""
    ouverture = fin if fin < CHANGEMENT else fin - timedelta(minutes=1)
    return close_bougie(ouverture)


def gagne(prix, K):
    """Regle Polymarket : OUI si le prix est STRICTEMENT superieur a K."""
    return prix > K


if __name__ == "__main__":
    # Test sur un cas connu : 2026-11-06, K = 76000 -> close attendu 76 014.00 -> OUI
    # (la bougie 17:00 UTC vaut 75 996.01, ce qui donnerait NON : c'est la mauvaise bougie)
    fin = datetime(2026, 11, 6, 17, 0, tzinfo=timezone.utc)   # hiver : 12:00 ET = 17:00 UTC
    p = prix_reglement(fin)
    print(f"prix de reglement : {p:,.2f} ; K=76000 -> {'OUI' if gagne(p, 76000) else 'NON'}")