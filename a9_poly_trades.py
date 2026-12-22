"""
a9_poly_trades.py - telecharge les trades Polymarket des marches "Bitcoin above" des 24 h qui precedent
15:30 UTC la veille de chaque jour de marche, et les range dans poly_trades_AAAA-MM-JJ.csv.
Source : data-api.polymarket.com/v2/trades (lecture seule, sans cle). Relancable : un jour deja fait est saute.
"""
import csv
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

TRADES = "https://data-api.polymarket.com/v2/trades"
DEBUT, FIN = date(2025, 10, 1), date(2026, 12, 6)       # jours de marche
HEURE = (15, 30)                                       # heure d'observation UTC, la veille du jour de marche
FENETRE_H = 24                                         # on garde les trades de [t - 24 h, t]
PAUSE = 0.2                                            # secondes entre deux requetes
PAGES_MAX = 100                                        # garde-fou : 100 pages de 1000 trades
DOSSIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees"))
CHAMPS = ["timestamp", "K", "oui", "price", "size", "side"]


def charge_series():
    """Retourne le DataFrame des marches "Bitcoin above" de series_45.csv, avec la colonne jour (date de fin UTC)."""
    s = pd.read_csv(DOSSIER / "series_45.csv", dtype=str)
    s = s[s["titre"].str.startswith("Bitcoin above")].copy()
    s["jour"] = pd.to_datetime(s["fin_utc"], utc=True).dt.strftime("%Y-%m-%d")
    return s


def get_avec_reprises(params, essais=5):
    """GET sur l'API de trades ; en cas de coupure reseau, reessaie apres 5, 10, 20, 40 s avant d'abandonner."""
    for i in range(essais):
        try:
            return requests.get(TRADES, params=params, timeout=60)
        except (requests.ConnectionError, requests.Timeout):
            if i == essais - 1:
                raise                                          # derniere tentative : on laisse remonter l'erreur
            time.sleep(5 * 2 ** i)


def trades_evenement(event_id):
    """Retourne tous les trades d'un evenement (= 1 jour, ~11 marches), toutes pages (liste de dicts bruts).
    Leve RuntimeError si PAGES_MAX est atteint (liste incomplete : on n'ecrit rien)."""
    base = {"event_id": event_id, "limit": 1000, "filter_amount": 0}    # filter_amount=0 : on garde les petits trades
    out, params = [], dict(base)
    for _ in range(PAGES_MAX):
        r = get_avec_reprises(params)
        if r.status_code in (429, 503):                                 # trop de requetes : on attend puis on reessaie
            time.sleep(int(r.headers.get("Retry-After", 2)))
            continue
        r.raise_for_status()
        j = r.json()
        out += j["data"]
        if not j["pagination"]["has_more"]:
            return out
        params = {**base, "cursor": j["pagination"]["next_cursor"]}     # memes filtres + curseur
        time.sleep(PAUSE)
    raise RuntimeError("evenement incomplet apres PAGES_MAX pages")


def telecharger_jour(jour, s):
    """Telecharge un jour de marche et ecrit son CSV. Renvoie le nombre de trades ecrits.
    t = la veille a 15:30 UTC ; on garde [t - FENETRE_H, t] (rien apres t : pas de look-ahead).
    Colonnes : timestamp (s), K (strike), oui (1 = trade sur le token OUI, 0 = sur le NON), price, size, side."""
    m = s[s["jour"] == jour]
    if m.empty:
        raise ValueError("aucun marche ce jour dans series_45.csv")
    j0 = datetime.fromisoformat(jour).replace(tzinfo=timezone.utc)
    t = (j0 - timedelta(days=1)).replace(hour=HEURE[0], minute=HEURE[1])
    t0, t1 = (t - timedelta(hours=FENETRE_H)).timestamp(), t.timestamp()
    oui = set(m["token_oui"])                                           # tokens OUI de ce jour
    lignes = []
    for ev in m["event_id"].unique():
        for x in trades_evenement(ev):
            if not (t0 <= x["timestamp"] <= t1):
                continue
            k = re.search(r"above \$?([\d,]+)", x["title"])             # "...above $68,000 on November 6?" -> 68000
            if k is None:
                continue
            lignes.append({"timestamp": x["timestamp"], "K": int(k.group(1).replace(",", "")),
                           "oui": int(x["token_id"] in oui), "price": x["price"],
                           "size": x["size"], "side": x["side"]})
    lignes.sort(key=lambda x: x["timestamp"])
    tmp = DOSSIER / f"poly_trades_{jour}.csv.tmp"                      # on ecrit d'abord un fichier temporaire
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CHAMPS)
        w.writeheader()
        w.writerows(lignes)
    os.replace(tmp, DOSSIER / f"poly_trades_{jour}.csv")               # puis on renomme : jamais de fichier a moitie ecrit
    return len(lignes)


def main():
    """Pour chaque jour de DEBUT a FIN : saute si le CSV existe, sinon telecharge ; une erreur
    sur un jour est affichee, puis on passe au suivant."""
    DOSSIER.mkdir(exist_ok=True)
    s = charge_series()
    coupures = 0                                                        # jours de suite en erreur reseau
    for i in range((FIN - DEBUT).days + 1):
        jour = (DEBUT + timedelta(days=i)).isoformat()
        if (DOSSIER / f"poly_trades_{jour}.csv").exists():
            print(jour, "deja fait")
            continue
        try:
            print(jour, telecharger_jour(jour, s), "trades")
            coupures = 0
        except (requests.ConnectionError, requests.Timeout) as e:
            print(jour, "ERREUR reseau", repr(e)[:90])
            coupures += 1
            if coupures >= 3:                                           # reseau coupe : inutile d'enchainer les erreurs
                print("Reseau coupe : arret. Relance le script plus tard, il reprendra ici.")
                break
        except (requests.RequestException, ValueError, RuntimeError, KeyError) as e:
            print(jour, "ERREUR", repr(e))


if __name__ == "__main__":
    main()
