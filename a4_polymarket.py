import os, re
import numpy as np
from datetime import datetime, timedelta, timezone
import pandas as pd

DOSSIER = os.environ.get("BTC_DONNEES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees"))


def marches_du_jour(jour):
    """Retourne ({K: token_oui}, fin) pour un jour donné.
    jour : date au format "2026-11-06" ;
    K : strike (68000...) ; token_oui : identifiant du jeton OUI (a9 s'en sert pour séparer les trades OUI et NON) ;
    fin : heure de règlement en UTC (17:00 le 06/11).
    Ex : ({68000: "94374810…", ..., 88000: "12318837…"}, datetime(2026, 11, 6, 17, 0, tzinfo=utc))."""
    s = pd.read_csv(os.path.join(DOSSIER, "series_45.csv"), dtype=str)
    s["fin"] = pd.to_datetime(s["fin_utc"], utc=True)
    # marchés "Bitcoin above" dont la fin tombe ce jour-là : 11 strikes le plus souvent (jusqu'à 15)
    j = s[(s["titre"].str.startswith("Bitcoin above")) & (s["fin"].dt.strftime("%Y-%m-%d") == jour)]
    marches = {}
    for _, m in j.iterrows():
        k = int(re.search(r"above \$?([\d,]+)", m["question"]).group(1).replace(",", ""))  # "above $76,000" -> 76000
        marches[k] = m["token_oui"]                      # jeton OUI (utilisé par a9)
    return marches, j["fin"].iloc[0].to_pydatetime()



def prix_polymarket(k, t):
    """Retourne (prix, age_min) : dernier prix OUI échangé avant t pour le strike k, ou None.
    k : strike ; t : instant d'observation (datetime UTC, la veille à 15:30).
    Lit poly_trades_J.csv (fait par a9). Un trade sur le NON (oui = 0) compte pour 1 - prix.
    Plusieurs trades dans la même seconde : moyenne de leurs prix pondérée par la taille.
    Ex : (0.255, 0.4) = 25,5 % de chances, dernier trade il y a 24 secondes."""
    jour = (t + timedelta(days=1)).strftime("%Y-%m-%d")                 # J = lendemain de t
    d = pd.read_csv(os.path.join(DOSSIER, f"poly_trades_{jour}.csv"))
    d = d[(d["K"] == k) & (d["timestamp"] <= t.timestamp())]            # ce strike, que le passé
    if d.empty:
        return None                                                     # aucun trade dans les 24 h
    d = d.assign(p=np.where(d["oui"] == 1, d["price"], 1 - d["price"]))  # prix du OUI (un trade NON vaut 1 - prix)
    dernier = d[d["timestamp"] == d["timestamp"].max()]                 # tous les trades de la dernière seconde avant t
    p = np.average(dernier["p"], weights=dernier["size"]) if dernier["size"].sum() > 0 else dernier["p"].mean()   # moyenne pondérée par la taille
    return p, (t.timestamp() - d["timestamp"].max()) / 60



if __name__ == "__main__":
    marches, fin = marches_du_jour("2026-11-06")
    t = datetime(2026, 11, 5, 15, 30, tzinfo=timezone.utc)     # la veille à 15:30 UTC
    for k, token in sorted(marches.items()):
        print(k, prix_polymarket(k, t))