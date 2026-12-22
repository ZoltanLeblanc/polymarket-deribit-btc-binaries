"""
a8_telecharge.py - telecharge TOUS les trades d'options BTC Deribit des 6 heures qui precedent
15:30 UTC la veille de chaque jour de marche, et les range dans donnees/trades_AAAA-MM-JJ.csv.
Lecture seule, sans cle API. Relancable : un jour deja telecharge est saute.
Ensuite, on analyse ces CSV hors ligne (sans rappeler Deribit).
"""
import csv
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import os
import requests

from d4_deribit_test import HISTORIQUE                 # adresse de l'historique Deribit (history.deribit.com)

DEBUT, FIN = date(2025, 10, 1), date(2026, 12, 6)       # jours de marche (comme a6_boucle)
HEURE = (15, 30)                                       # heure d'observation UTC, la veille du jour de marche
FENETRE_H = 6                                          # on garde les trades de [t - 6 h, t]
PAUSE = 0.3                                            # secondes entre deux requetes
PAGES_MAX = 30                                         # garde-fou : 30 pages de 1000 trades
DOSSIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees"))
CHAMPS = ["trade_id", "timestamp", "instrument_name", "iv", "price", "mark_price", "index_price",
          "direction", "amount", "block_trade_id", "combo_id", "liquidation"]


def trades_fenetre(debut, fin):
    """Tous les trades d'options BTC (toutes echeances) entre debut et fin, toutes pages.
    Sans doublon (par trade_id). Renvoie la liste de dicts bruts Deribit."""
    out, vus = [], set()
    d, f = int(debut.timestamp() * 1000), int(fin.timestamp() * 1000)    # millisecondes
    for _ in range(PAGES_MAX):
        r = requests.get(f"{HISTORIQUE}/public/get_last_trades_by_currency_and_time", timeout=60,
                         params={"currency": "BTC", "kind": "option", "start_timestamp": d,
                                 "end_timestamp": f, "count": 1000, "sorting": "asc"})
        r.raise_for_status()                                             # erreur HTTP -> exception
        res = r.json().get("result")
        if res is None:                                                  # reponse 200 mais sans resultat : on ne l'ecrit pas
            raise ValueError(f"reponse Deribit sans result : {r.text[:100]}")
        page = res.get("trades", [])
        nouveaux = [x for x in page if x["trade_id"] not in vus]         # on retire les doublons de page
        vus.update(x["trade_id"] for x in nouveaux)
        out += nouveaux
        time.sleep(PAUSE)
        if not res.get("has_more"):                                      # derniere page
            break
        if not nouveaux:                                                 # page deja vue alors qu'il en reste : on ne peut pas avancer
            raise ValueError("page sans trade nouveau alors que has_more : fenetre incomplete")
        d = page[-1]["timestamp"]                                        # page suivante : depuis le dernier ts
    else:                                                                # boucle finie sans break : la limite de pages est atteinte
        raise ValueError(f"limite de {PAGES_MAX} pages atteinte : fenetre incomplete")
    return out


def telecharger_jour(jour):
    """Telecharge un jour de marche et ecrit son CSV. Renvoie le nombre de trades ecrits.
    t = la veille a 15:30 UTC ; fenetre = [t - FENETRE_H, t] (rien apres t : pas de look-ahead)."""
    j0 = datetime.fromisoformat(jour).replace(tzinfo=timezone.utc)
    t = (j0 - timedelta(days=1)).replace(hour=HEURE[0], minute=HEURE[1])
    trades = trades_fenetre(t - timedelta(hours=FENETRE_H), t)
    cible = DOSSIER / f"trades_{jour}.csv"
    tmp = cible.with_suffix(".tmp")                                      # on ecrit d'abord un .tmp : pas de CSV a moitie fini
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CHAMPS, extrasaction="ignore")  # champs inconnus ignores
        w.writeheader()
        w.writerows(trades)                                              # champ absent -> case vide
    tmp.replace(cible)                                                   # renommage une fois le fichier complet
    return len(trades)


def main():
    """Pour chaque jour de DEBUT a FIN : saute si le CSV existe, sinon telecharge ; une erreur
    sur un jour est affichee, puis on passe au suivant."""
    DOSSIER.mkdir(exist_ok=True)
    for i in range((FIN - DEBUT).days + 1):
        jour = (DEBUT + timedelta(days=i)).isoformat()
        if (DOSSIER / f"trades_{jour}.csv").exists():
            print(jour, "deja fait")
            continue
        try:
            print(jour, telecharger_jour(jour), "trades")
        except (requests.RequestException, ValueError) as e:
            print(jour, "ERREUR", repr(e))


if __name__ == "__main__":
    main()