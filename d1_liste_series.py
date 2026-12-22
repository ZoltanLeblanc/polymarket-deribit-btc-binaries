"""
d1_liste_series.py - liste des evenements des series 45 (« above ») et 10041 (tranches)
via /events/keyset. Ecrit donnees/series_<id>.csv (une ligne par marche).
"""
import csv
import json
import os
import time
from collections import Counter
from datetime import datetime, timedelta

import requests

GAMMA = "https://gamma-api.polymarket.com" # API « catalogue » : quels paris existent (événements, marchés, dates, résultats, jetons)
SERIES = {45: "above (11 seuils)", 10041: "tranches (neg-risk)"}
DOSSIER = os.environ.get("BTC_DONNEES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))   # variable d'environnement, sinon ./donnees
PAUSE = 0.2


def evenements_serie(serie_id):
    """Parcourt /events/keyset page par page (100 max) et renvoie tous les evenements de la serie."""
    tous, vus, curseur = [], set(), None
    for page in range(200):
        params = {"series_id": serie_id, "limit": 100, "closed": "any"}   # evenements ouverts et fermes
        if curseur:
            params["after_cursor"] = curseur
        r = requests.get(f"{GAMMA}/events/keyset", params=params, timeout=30)
        r.raise_for_status()
        rep = r.json()
        if page == 0:
            print(f"   forme de la reponse : {list(rep.keys()) if isinstance(rep, dict) else 'liste'}")
        evs = rep if isinstance(rep, list) else rep.get("events", rep.get("data"))
        if evs is None:                                                  # reponse 200 sans la liste attendue : on ne l'ecrit pas
            raise ValueError(f"reponse sans cle events : {list(rep.keys())}")
        curseur = None if isinstance(rep, list) else rep.get("next_cursor")
        nouveaux = [e for e in evs if e["id"] not in vus]
        vus.update(e["id"] for e in nouveaux)
        tous += nouveaux
        print(f"   page {page + 1}: {len(nouveaux)} evenements (total {len(tous)})")
        if not curseur:                                                  # derniere page
            break
        if not nouveaux:                                                 # page deja vue alors qu'il reste un curseur
            raise ValueError("page deja vue avec un curseur encore present : liste incomplete")
        time.sleep(PAUSE)
    else:                                                               # boucle finie sans break : il reste des pages
        raise ValueError("limite de 200 pages atteinte : liste incomplete")
    return tous


def liste(x):
    """L'API donne certaines valeurs comme un TEXTE contenant du JSON, par exemple '["1", "0"]'.
    Cette fonction renvoie une vraie liste Python dans les deux cas."""
    return json.loads(x) if isinstance(x, str) else (x or [])


def resultat(m):
    """Resultat d'un marche : 'OUI', 'NON', '?' (cas flou) ou 'en cours'."""
    prix = [float(p) for p in liste(m.get("outcomePrices"))]
    if not m.get("closed") or not prix:
        return "en cours"
    return "OUI" if prix[0] >= 0.99 else "NON" if prix[0] <= 0.01 else "?"


def utc(s):
    """Transforme '2026-01-15T17:00:00Z' (Z = heure UTC) en objet date Python, sans fuseau."""
    return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None) if s else None


def ecrire_csv(serie_id, evs):
    """Ecrit donnees/series_<id>.csv : une ligne par MARCHE (l'evenement est repete sur ses lignes)."""
    chemin = os.path.join(DOSSIER, f"series_{serie_id}.csv")
    os.makedirs(DOSSIER, exist_ok=True)
    with open(chemin + ".tmp", "w", newline="", encoding="utf-8") as f:   # d'abord un .tmp, renomme a la fin
        w = csv.writer(f)
        w.writerow(["event_id", "slug", "titre", "fin_utc", "market_id", "question", "closed", "resultat", "token_oui"])
        for e in evs:
            for m in e.get("markets", []):
                jetons = liste(m.get("clobTokenIds"))
                w.writerow([e["id"], e.get("slug"), e.get("title"), e.get("endDate"), m.get("id"),
                            m.get("question"), m.get("closed"), resultat(m), jetons[0] if jetons else ""])
    os.replace(chemin + ".tmp", chemin)
    return chemin


def bilan(serie_id, evs):
    """Affiche un compte rendu : combien d'evenements, quelles dates, quels trous. Renvoie l'ensemble des dates."""
    fins = sorted(utc(e.get("endDate")) for e in evs if e.get("endDate"))
    dates = sorted({d.strftime("%Y-%m-%d") for d in fins})
    print(f"   {len(evs)} evenements, {len(dates)} dates, du {dates[0]} au {dates[-1]}")
    print("   heure de fin (UTC) :", dict(Counter(d.strftime("%H:%M") for d in fins)))
    print("   marches par evenement :", dict(sorted(Counter(len(e.get('markets', [])) for e in evs).items())))
    ouverts = sum(1 for e in evs if not e.get("closed"))
    print(f"   evenements non fermes : {ouverts}")
    toutes = []
    d, fin = datetime.fromisoformat(dates[0]), datetime.fromisoformat(dates[-1])
    while d <= fin:
        toutes.append(d.strftime("%Y-%m-%d")); d += timedelta(days=1)
    manq = sorted(set(toutes) - set(dates))
    print(f"   jours sans evenement entre les deux : {len(manq)}   {manq[:25]}")
    for nom, e in (("PLUS ANCIEN", min(evs, key=lambda x: x["endDate"])), ("PLUS RECENT", max(evs, key=lambda x: x["endDate"]))):
        print(f"   --- {nom} : {e.get('title')} | {e.get('slug')} | fin {e.get('endDate')}")
        for m in e.get("markets", [])[:4]:
            print(f"       {m.get('question')}   resultat={resultat(m)}")
    return set(dates)


def main():
    dates = {}
    for sid, nom in SERIES.items():
        print(f"\n=== Serie {sid} : {nom} ===")
        evs = evenements_serie(sid)
        if not evs:
            print("   Aucun evenement renvoye : verifier la reponse de l'API.")
            continue
        dates[sid] = bilan(sid, evs)
        print("   ecrit :", ecrire_csv(sid, evs))
    if len(dates) == 2:
        a, b = dates[45], dates[10041]
        print(f"\nDates communes aux deux series : {len(a & b)} ; seulement serie 45 : {len(a - b)} ; seulement serie 10041 : {len(b - a)}")


if __name__ == "__main__":
    main()