# Polymarket « Bitcoin au-dessus de K » contre options binaires Deribit

Projet étudiant de **mesure en lecture seule** : les prix des marchés quotidiens Polymarket « Bitcoin above K on date »
sont-ils cohérents avec le prix de la binaire correspondante déduit des options Deribit ?
Aucune clé d'API, aucun compte, aucune action avec de l'argent réel. Un résultat nul est un résultat.
Ce n'est ni un conseil en investissement, ni un robot de trading.

## En bref

- Sur 407 jours (01/10/2025 → 05/12/2026) et 1 419 couples (jour, strike), la binaire calculée par **N(d2)** est en moyenne
  **≈ 1 point sous** Polymarket ; la binaire calculée par **call spread** (qui tient compte de la pente du smile) est **proche de zéro** en moyenne (à environ 0,5 point près selon le choix du forward), avec des écarts plus grands d'un mois à l'autre.
- Le modèle ne prédit pas significativement mieux ni moins bien que le marché (scores de Brier quasi identiques).
- Ces écarts sont mesurés **sans frais, sans spread, sans profondeur de carnet** : rien ne dit qu'ils seraient exploitables.

## Question et règle de résolution

Chaque jour J, Polymarket liste une dizaine de marchés « BTC > K ». Le marché se règle sur la clôture de la
bougie 1 minute BTC/USDT de Binance à 12:00 heure de New York (16:00 UTC en été, 17:00 UTC en hiver),
strictement au-dessus de K. Avant le 07/10/2026 c'est la bougie ouverte à 12:00:00 qui sert ; depuis, la bougie ouverte
à 11:59 (clôturée à 12:00:00). La date du 07/10/2026 vient du texte des règles de Polymarket (non revérifié ici). Les résultats publiés
la confirment, mais faiblement : sur 5 069 marchés clos (12/09/2025 → 21/12/2026, soit plus que la période étudiée), seuls 4 donnent un résultat
différent selon la bougie (18/12/2025, 24/04/2026 et 23/09/2026 avant ; 06/11/2026, K = 76 000, après). La règle retenue est d'accord avec ces 4 marchés
(0 désaccord sur 4 233 marchés avant et 0 sur 836 depuis, contre 3 et 1 avec l'autre bougie) ; les données placent donc le changement entre le 23/09 et le 06/11/2026.

On se place la veille de J à **15:30 UTC** (instant t) et on compare, pour chaque strike K :
- le dernier prix OUI échangé sur Polymarket avant t (un trade sur le NON compte pour 1 − prix ; si plusieurs trades tombent dans la même seconde, moyenne de leurs prix pondérée par la taille) ;
- deux prix de la binaire calculés avec Black-76, r = 0, à partir des trades Deribit d'avant t.

## Méthode

1. **Vol de chaque trade.** On prend les trades d'options Deribit normaux (ni bloc, ni combo, ni liquidation) des **6 h avant t**
   (09:30–15:30 UTC le jour J−1). Pour chacun on inverse Black-76 sur le prix de marquage (converti de BTC en dollars avec l'index Deribit du trade, qui sert aussi de forward F pour ce trade).
2. **Un smile par échéance.** Deux échéances Deribit encadrent le règlement : e1 = J 08:00 UTC et e2 = J+1 08:00 UTC.
   Pour chacune, on moyenne les vols **par strike** (moyenne pondérée, poids de récence 0,5^(âge en min / 45), divisée par la somme des poids),
   puis on ajuste une parabole σ(x) = a + b·x + c·x², x = ln(K/F), par moindres carrés pondérés (F = index Deribit des trades, donc la zone ±6 % est centrée sur lui). Un strike est gardé si son poids total atteint 0,5, avec au moins 5 strikes.
   On lit la parabole tous les 500 $, entre les strikes observés et à moins de ±6 % de F (au-delà elle diverge).
   Une ligne n'est gardée que si K − 500 et K + 500 sont dans la zone lue : les strikes proches du bord sont exclus, pour A comme pour B (même échantillon).
3. **Vol à l'heure du règlement.** On interpole **linéairement la variance totale** w = σ²T entre e1 et e2 à l'heure de règlement
   (et non à t), puis σ = √(w / T).
4. **Méthode A** : prix = N(d2) avec σ(K).
5. **Méthode B** : call spread K ± 500 $, chaque jambe avec son propre σ. La binaire vaut −∂C/∂K ≈ (C(K−500) − C(K+500)) / 1000,
   donc B tient compte de la pente du smile (B = N(d2) − vega · ∂σ/∂K).
6. **Forward du prix final** : spot Binance BTCUSDT à 15:29:59 UTC (bougie ouverte à 15:29, jamais après t), r = 0. Les deux forwards (index Deribit pour σ, spot Binance pour le prix) diffèrent en moyenne de 0,044 % ; la variante « forward = index Deribit » ci-dessous utilise l'index partout.

### Exemple chiffré (calculé avec les scripts du dépôt)

Marché « Bitcoin above 76 000 », J = 06/11/2026, observation le 05/11 à 15:30 UTC, règlement le 06/11 à 17:00 UTC.
F = 76 430,88 $ ; e1 à 16,5 h, règlement à 25,5 h (T = 0,002911 an), e2 à 40,5 h.

| Strike | σ e1 | σ e2 | σ au règlement | Call (Black-76) |
|---|---|---|---|---|
| 75 500 | 49,0 % | 45,3 % | 46,9 % | 1 319,82 $ |
| 76 000 | 47,5 % | 44,4 % | 45,7 % | 984,40 $ |
| 76 500 | 46,4 % | 43,5 % | 44,7 % | 701,85 $ |

- A = N(d2) à K = 76 000 : **0,586**
- B = (1 319,82 − 701,85) / 1 000 : **0,618**
- Polymarket (dernier trade, 0,03 min avant t) : **0,596**

## Résultats (écart modèle − Polymarket, en points de probabilité)

Échantillon : 1 419 lignes (un strike un jour donné), 407 jours, du 01/10/2025 au 05/12/2026.
Moyenne par jour d'abord, puis erreur standard de Newey-West (5 retards). Scripts `a10_stats.py` et `a11_sensibilites.py`.
Les erreurs standard dépendent du nombre de retards : pour B sur tout l'échantillon, 0,09 avec 5 retards, 0,11 avec 10 et 0,15 avec 30 (contrôle externe, hors scripts du dépôt). À prendre comme un ordre de grandeur.

| Échantillon | A − Polymarket | B − Polymarket |
|---|---|---|
| Tout | −1,02 (se 0,09) | +0,04 (se 0,09) |
| Prix Polymarket de moins de 5 min | −1,13 (se 0,11) | +0,02 (se 0,10) |
| σ entre 30 % et 90 % | −1,01 (se 0,10) | +0,07 (se 0,09) |
| Avant le changement de frais (J < 22/11/2026) | −1,01 (se 0,10) | +0,00 (se 0,09) |
| Après (J ≥ 22/11/2026, 14 jours) | −1,32 (se 0,19) | +0,95 (se 0,13) |

Sensibilités (`a11_sensibilites.py`) :

| Variante | A − Polymarket | B − Polymarket |
|---|---|---|
| Base | −1,02 (se 0,09) | +0,04 (se 0,09) |
| σ + 3 points de vol | −1,07 (se 0,10) | +0,04 (se 0,10) |
| σ − 3 points de vol | −0,96 (se 0,10) | +0,03 (se 0,10) |
| Forward = index Deribit (en moyenne par ligne 31,4 $, soit 0,044 %, sous le spot Binance) | −1,60 (se 0,14) | −0,51 (se 0,12) |

Score de Brier (plus bas = mieux), moyenne par ligne : Polymarket 0,1283 ; A 0,1272 ; B 0,1277. Différence B − Polymarket, moyenne par jour : −0,0004 (se 0,0005).
Calibration de Polymarket : dans chaque tranche de prix, la fréquence réelle est inférieure au prix (de 1 à 6 points). Par jour, l'écart moyen est de −2,2 points (se 1,3, soit t ≈ −1,7) : à prendre comme un signe, pas comme un résultat établi (contrôle externe, hors scripts du dépôt).

**Lecture prudente.**
- A est environ 1 point sous Polymarket sur tout l'échantillon : c'est le sens attendu, N(d2) ignore la pente du smile.
- Avec le forward Binance, B est indiscernable de zéro en moyenne sur 14 mois. Avec l'index Deribit il vaut −0,51 (se 0,12), donc le choix du forward pèse plusieurs erreurs standard. Cela ne couvre pas les écarts mensuels, plus grands.
- Le modèle n'est pas significativement plus précis que le marché (Brier : l'écart est inférieur à une erreur standard).
- L'écart de B varie d'un mois à l'autre (de −0,9 à +1,0 point sur les mois complets ; les t mensuels de `a10_stats.py` vont de −4,3 à +6,6 sur les mois complets, +7,4 en décembre 2026 sur 5 jours) : sa moyenne proche de zéro compense des mois positifs et négatifs. Ces t supposent des erreurs standard fiables, ce qui n'est qu'approximatif. Le +0,95 après le changement de frais repose sur 14 jours seulement et son erreur standard est imprécise (0,13 avec 5 retards, 0,24 sans retard : ce dernier chiffre est hors scripts du dépôt).
- Ce sont des écarts de prix mesurés **sans frais, sans spread ni profondeur du carnet** : rien ne dit qu'ils seraient exploitables.

## Limites

- **Biais de survie et de sélection** : on ne voit que les marchés listés et les strikes qui ont un trade Polymarket dans les 24 h avant t.
  Du 01/10/2025 au 06/12/2026, 4 695 marchés sont listés, 4 591 ont un trade avant t (comptes hors scripts du dépôt) et 1 419 sont retenus (30 %, soit 3,5 strikes par jour) : les autres sont hors de la zone ±6 % de Deribit ou sans σ. La conclusion ne vaut que pour les strikes proches du prix.
  25 jours sur 432 n'ont aucune ligne : 8 sans marché dans la liste des séries (non vérifié sur Polymarket), 1 sans trade avant t,
  12 sans σ exploitable pour une des deux échéances (tous des jours J dimanche ou lundi), 4 sans strike dans la zone ±6 %.
- **Look-ahead** : σ n'utilise que des trades d'avant t ; le spot est lu à 15:29:59. Le résultat d'un jour ne sert qu'au calcul du Brier et de la calibration.
- **Échantillons chevauchants** : les strikes d'un même jour partagent le même Close ; les statistiques sont donc faites sur la moyenne par jour.
  Les jours consécutifs se ressemblent aussi, d'où Newey-West (qui traite ici les jours comme consécutifs malgré les 25 jours sans ligne). Avec 25 à 31 jours par mois, les erreurs standard mensuelles sont peu fiables,
  et faire 15 mois × 2 méthodes de tests produit des « significatifs » par hasard.
- **Dernier trade, pas le mid** : le prix Polymarket est le dernier trade avant t (âge médian 2,5 min, 90e centile 15 min, calculés hors scripts du dépôt), pas un milieu de carnet.
- **Coûts** : ni frais Polymarket, ni spread, ni slippage. Le régime de frais change, selon une date non vérifiée (hypothèse : 20/11/2026 à 23:59 UTC) : l'échantillon est scindé à J ≥ 22/11/2026.
- **Probabilité risque-neutre**, pas réelle ; la calibration dépend d'un seul chemin de Bitcoin sur 14 mois.
- **Smile** : parabole ajustée sur peu de strikes, lue seulement à ±6 % de F, sans contrainte d'absence d'arbitrage (une ligne a une binaire B négative : 03/10/2026, K = 90 000) ; largeur du call spread fixée à ± 500 $ (à volatilité constante, ce pas écarte B de N(d2) de 1,5 point au plus sur une ligne, d'environ 0,01 point en moyenne).
  Fenêtre de 6 h, demi-vie de 45 min et instant t = 15:30 UTC sont des choix non testés contre d'autres valeurs.
- **Indices différents** : Deribit travaille sur un index en dollars, le règlement sur BTCUSDT Binance. L'écart moyen de 0,044 % explique l'essentiel de la sensibilité au forward ; l'origine de cet écart n'est pas vérifiée.
- **Variance** : échéance Deribit à 08:00 UTC contre règlement à 16:00 ou 17:00 UTC (interpolation en variance, pas mesure).

## Données

Les données ne sont pas dans le dépôt (prix et dérivés). Elles sont lues dans le dossier désigné par la variable d'environnement
`BTC_DONNEES` (sinon un dossier `donnees/` à côté des scripts). Sources publiques, sans clé :
- Deribit, historique des trades : `history.deribit.com` ;
- Polymarket, trades par événement : `data-api.polymarket.com/v2/trades`, liste des marchés par l'API Gamma ;
- Binance, bougies 1 minute BTCUSDT.

## Reproduire

Python 3.10 ou plus (testé avec 3.10 et 3.13) ; `pip install -r requirements.txt`. Lancer les scripts depuis ce dossier.
**Après tout changement de code, supprimer (ou renommer) `resultats_smile.csv` et `sensibilites.csv`** : `a6` et `a11` sautent les jours déjà présents, donc rien ne serait recalculé. Si un lancement de `a6` ou `a11` est interrompu pendant une écriture, vérifier la dernière ligne du CSV avant de relancer.

1. `d1_liste_series.py` : liste des marchés → `series_45.csv`
2. `d3_binance.py` : prix de règlement → `binance_reglement.csv` (`a1_reglement.py` donne le prix pour un seul marché)
3. `a8_telecharge.py` : trades Deribit par jour → `trades_AAAA-MM-JJ.csv` (J = jour du marché ; les trades sont ceux des 6 h avant J−1 15:30 UTC)
4. `a9_poly_trades.py` : trades Polymarket par jour → `poly_trades_AAAA-MM-JJ.csv` (relançable, reprend où il s'est arrêté)
5. `a6_boucle.py` : appelle `a5_compare.py` (qui utilise `a2_sigma.py`, `a3_pricing.py`, `a4_polymarket.py`) → `resultats_smile.csv`
6. `a10_stats.py` : écarts, Newey-West, Brier, calibration
7. `a11_sensibilites.py` : σ ± 3 points, forward Deribit, diagnostic des jours sans ligne → `sensibilites.csv`

| Fichier | Rôle |
|---|---|
| `a1_reglement.py` | prix de règlement Binance (règle de la bougie) et test strictement > K |
| `a2_sigma.py` | vol par trade, moyenne pondérée par strike, parabole σ(K) |
| `a3_pricing.py` | Black-76 : d1, d2, call, put, binaire, inversion de vol, interpolation de variance, binaires A et B (contient aussi des fonctions pédagogiques non utilisées par la chaîne : grecques, Monte-Carlo, etc.) |
| `a4_polymarket.py` | marchés d'un jour et dernier prix OUI avant t |
| `a5_compare.py`, `a6_boucle.py` | comparaison d'un jour, puis boucle sur tout l'historique |
| `a8_…`, `a9_…` | téléchargements Deribit et Polymarket |
| `a10_stats.py`, `a11_sensibilites.py` | statistiques et sensibilités |

`d4_deribit_test.py` contient les fonctions Deribit/Binance communes ; `d4b`, `d4c` et `d5` sont des scripts exploratoires de contrôle, moins robustes que la chaîne principale (limites de pages silencieuses, erreur 429 prise pour une option inexistante).

## Licence

MIT (voir `LICENSE`). Cette licence couvre le code et les textes de ce dépôt. Elle ne couvre pas les données de tiers (Deribit, Polymarket, Binance), qui restent soumises à leurs propres conditions.
