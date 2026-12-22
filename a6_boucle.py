"""
a6_boucle.py - lance compare_jour sur une plage de jours et ajoute chaque resultat au CSV.
Relancable : les jours deja presents sont sautes.
Sortie : resultats_smile.csv dans le dossier de donnees (une ligne par strike et par jour).
"""
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from a5_compare import compare_jour

FICHIER = Path(os.environ.get("BTC_DONNEES", Path(__file__).parent / "donnees")) / "resultats_smile.csv"
DEBUT, FIN = date(2025, 10, 1), date(2026, 12, 6)    # plage a tester
PAUSE_S = 2                                           # pause entre 2 appels (politesse API)


def deja_faits():
    """Retourne l'ensemble des jours deja ecrits dans le CSV (vide si pas de fichier)."""
    if not FICHIER.exists():
        return set()
    return set(pd.read_csv(FICHIER)["jour"])


def boucle(debut, fin):
    """Pour chaque jour : compare_jour, ajoute la colonne jour, ecrit a la suite du CSV.
    Un jour qui plante est affiche puis saute ; un jour vide n'est pas ecrit."""
    faits = deja_faits()
    for i in range((fin - debut).days + 1):
        jour = (debut + timedelta(days=i)).isoformat()   # "2026-11-06"
        if jour in faits:
            continue                                     # deja calcule
        try:
            tab = compare_jour(jour)
        except Exception as e:                           # reseau, marche absent, etc.
            print(jour, "ERREUR", repr(e))
            continue
        if tab.empty:
            print(jour, "aucune ligne")
            continue
        tab.insert(0, "jour", jour)                      # jour en 1re colonne
        tab.to_csv(FICHIER, mode="a", header=not FICHIER.exists(), index=False)
        print(jour, len(tab), "lignes")
        time.sleep(PAUSE_S)


if __name__ == "__main__":
    boucle(DEBUT, FIN)