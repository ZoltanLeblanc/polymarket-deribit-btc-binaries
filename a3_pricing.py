from math import exp, log, sqrt
from scipy.stats import norm
import numpy as np

SECONDES_AN = 365 * 24 * 3600          # annee Deribit : 365 jours


def d1_d2(S, K, sigma, r, T):
    """Retourne (d1, d2).
    S : prix actuel, K : strike, sigma : vol annuelle (0.46 = 46 %),
    r : taux annuel (0.04 = 4 %), T : durée en années."""
    largeur = sigma * sqrt(T)                      # σ√T : largeur de la cloche
    d2 = (log(S / K) + (r - sigma**2 / 2) * T) / largeur
    d1 = d2 + largeur                              # d1 = d2 + σ√T
    return d1, d2


def binaire(S, K, sigma, r, T):
    """Prix d'un pari qui paie 1 si S_T > K : e^(-rT) · N(d2)."""
    _, d2 = d1_d2(S, K, sigma, r, T)
    return exp(-r * T) * norm.cdf(d2)

def call(S, K, sigma, r, T):
    """Call européen : e^(-rT) · [F·N(d1) − K·N(d2)], avec F = S·e^(rT)."""
    d1, d2 = d1_d2(S, K, sigma, r, T)
    F = S * exp(r * T)                              # forward
    return exp(-r * T) * (F * norm.cdf(d1) - K * norm.cdf(d2))


def put(S, K, sigma, r, T):
    """Put européen : e^(-rT) · [K·N(−d2) − F·N(−d1)]."""
    d1, d2 = d1_d2(S, K, sigma, r, T)
    F = S * exp(r * T)
    return exp(-r * T) * (K * norm.cdf(-d2) - F * norm.cdf(-d1))

def delta_call(S, K, sigma, r, T):
    """Delta du call : N(d1). Variation du prix du call si S augmente de 1."""
    d1, _ = d1_d2(S, K, sigma, r, T)
    return norm.cdf(d1)


def gamma(S, K, sigma, r, T):
    """Gamma : φ(d1) / (S·σ·√T). Variation du delta si S augmente de 1.
    Identique pour le call et le put."""
    d1, _ = d1_d2(S, K, sigma, r, T)
    return norm.pdf(d1) / (S * sigma * sqrt(T))


def vega(S, K, sigma, r, T):
    """Vega par point de vol : S·φ(d1)·√T / 100.
    Variation du prix si σ augmente de 1 point (ex. 20 % -> 21 %).
    Identique pour le call et le put."""
    d1, _ = d1_d2(S, K, sigma, r, T)
    return S * norm.pdf(d1) * sqrt(T) / 100

def rho(S, K, sigma, r, T):
    """Rho du call par point de taux : K·T·e^(-rT)·N(d2) / 100.
    Variation du prix si r augmente de 1 point (ex. 4 % -> 5 %)."""
    _, d2 = d1_d2(S, K, sigma, r, T)
    return K * T * exp(-r * T) * norm.cdf(d2) / 100


def theta(S, K, sigma, r, T):
    """Theta du call par JOUR : −[S·φ(d1)·σ/(2√T) + r·K·e^(-rT)·N(d2)] / 365.
    Variation du prix quand un jour passe (négatif : le temps fait fondre l'option).
    La formule donne un theta annuel, qu'on divise par 365."""
    d1, d2 = d1_d2(S, K, sigma, r, T)
    annuel = -(S * norm.pdf(d1) * sigma / (2 * sqrt(T))
               + r * K * exp(-r * T) * norm.cdf(d2))
    return annuel / 365

def monte_carlo(S, K, sigma, r, T, n=1_000_000, seed=0):
    """Simule n prix à l'échéance et renvoie (binaire, call) actualisés."""
    Z = np.random.default_rng(seed).standard_normal(n)             # n tirages N(0,1)
    ST = S * np.exp((r - sigma**2 / 2) * T + sigma * np.sqrt(T) * Z)  # prix à l'arrivée (log-normal)
    actu = np.exp(-r * T)
    prix_binaire = actu * np.mean(ST > K)                  # moyenne du payoff 1 si S_T > K
    prix_call = actu * np.mean(np.maximum(ST - K, 0))      # moyenne de max(S_T − K, 0)
    return prix_binaire, prix_call

def vol_implicite(prix, S, K, r, T, bas=1e-4, haut=5.0, tol=1e-10):
    """Trouve σ tel que call(S, K, σ, r, T) = prix, par bissection.
    bas, haut : bornes de recherche pour σ (0,01 % à 500 %)."""
    plancher = max(S - K * exp(-r * T), 0)          # valeur minimale possible d'un call
    if not (plancher < prix < S):
        raise ValueError("prix hors des bornes : aucune volatilité ne peut le produire")
    while haut - bas > tol:
        milieu = (bas + haut) / 2
        if call(S, K, milieu, r, T) > prix:         # modèle trop cher : σ trop haut
            haut = milieu
        else:                                       # modèle trop bas : σ trop bas
            bas = milieu
    return (bas + haut) / 2

def vol_implicite_newton(prix, S, K, r, T, sigma0=0.5, tol=1e-10, max_iter=50):
    """Trouve σ par la méthode de Newton ; bissection en secours.
    sigma0 : point de départ (50 %)."""
    plancher = max(S - K * exp(-r * T), 0)
    if not (plancher < prix < S):
        raise ValueError("prix hors des bornes : aucune volatilité ne peut le produire")
    if prix < 1e-8:
        raise ValueError("prix trop petit : σ non identifiable")

    sigma = sigma0
    for _ in range(max_iter):
        ecart = call(S, K, sigma, r, T) - prix           # prix du modèle − prix observé
        if abs(ecart) < tol:
            return sigma
        pente = vega(S, K, sigma, r, T) * 100            # vega par UNITÉ de σ (le nôtre est par point)
        if pente < 1e-12:                                # option insensible à σ : Newton impraticable
            break
        sigma = sigma - ecart / pente                    # le saut de Newton
        if sigma <= 0:                                   # sorti du domaine
            break
    return vol_implicite(prix, S, K, r, T)               # secours : la bissection

def vol_implicite_deribit(prix_btc, indice, F, K, T):
    """σ implicite d'un call Deribit.
    prix_btc : prime cotée en BTC ; indice : prix spot en $ (Deribit index) ;
    F : forward (a2 passe l'index Deribit du trade) ; K : strike ; T : durée en années.
    Black-76 : on prend S = F et r = 0."""
    prix_usd = prix_btc * indice               # la prime est en BTC : on la passe en dollars
    return vol_implicite_newton(prix_usd, F, K, 0.0, T)

def vol_implicite_deribit_put(prix_btc, indice, F, K, T):
    """σ implicite d'un put Deribit, via la parité put-call (r = 0, S = F) :
    call = put + F − K, puis on inverse comme pour un call."""
    prix_put_usd = prix_btc * indice
    prix_call_usd = prix_put_usd + F - K           # parité : Call − Put = F − K
    return vol_implicite_newton(prix_call_usd, F, K, 0.0, T)

def sigma_interpole(T_cible, T1, sigma1, T2, sigma2):
    """σ à l'horizon T_cible, entre deux échéances T1 <= T_cible <= T2 (en années).
    On interpole linéairement la variance totale w = σ²·T, puis on repasse à σ."""
    if not (T1 <= T_cible <= T2):
        raise ValueError("T_cible doit être compris entre T1 et T2")
    w1 = sigma1**2 * T1
    w2 = sigma2**2 * T2
    w = w1 + (w2 - w1) * (T_cible - T1) / (T2 - T1)     # variance totale à T_cible
    return sqrt(w / T_cible)

def binaire_call_spread(prix_btc_1, prix_btc_2, indice, K1, K2):
    """Binaire P(S_T > K) lue sur deux calls Deribit voisins (K1 < K2).
    prix_btc_i : prix du call de strike Ki, en BTC (tel que coté sur Deribit).
    Renvoie la probabilité implicite, avec r = 0 (actualisation négligée)."""
    if not K1 < K2:
        raise ValueError("il faut K1 < K2")
    call1_usd = prix_btc_1 * indice
    call2_usd = prix_btc_2 * indice
    return (call1_usd - call2_usd) / (K2 - K1)

def call_equivalent_btc(type_option, prix_btc, indice, F, K):
    """Prix en BTC du call de strike K, à partir de l'option hors de la monnaie cotée.
    Un put est converti par la parité : call = put + F - K (en $), puis /indice."""
    if type_option == "call":
        return prix_btc
    if type_option == "put":
        return prix_btc + (F - K) / indice
    raise ValueError("type_option doit être 'call' ou 'put'")


def binaire_marche(K, chaine, indice, F):
    """Binaire de strike K lue sur une chaîne Deribit.
    chaine : dict {strike: (type_option, prix_btc)}, par exemple
             {62500: ("call", 0.0061), 63500: ("call", 0.0021)}
    On prend les deux strikes qui encadrent K et on fait le call spread."""
    strikes = sorted(chaine)
    bas = [k for k in strikes if k <= K]
    haut = [k for k in strikes if k > K]
    if not bas or not haut:
        raise ValueError("K est hors de la chaîne : pas de strike de chaque côté")
    K1, K2 = bas[-1], haut[0]
    c1 = call_equivalent_btc(*chaine[K1], indice, F, K1)
    c2 = call_equivalent_btc(*chaine[K2], indice, F, K2)
    return binaire_call_spread(c1, c2, indice, K1, K2)

def vol_implicite_strike(type_option, prix_btc, indice, F, K, T):
    """σ implicite d'un strike de la chaîne (put converti en call si besoin)."""
    call_btc = call_equivalent_btc(type_option, prix_btc, indice, F, K)
    return vol_implicite_deribit(call_btc, indice, F, K, T)


def binaire_bs_marche(K, chaine, indice, F, T):
    """Binaire de strike K par la formule e^(-rT)·N(d2), avec r = 0 et un σ
    lu sur le marché : interpolation linéaire en K entre les deux strikes encadrants."""
    strikes = sorted(chaine)
    bas = [k for k in strikes if k < K]
    haut = [k for k in strikes if k > K]
    if not bas or not haut:
        raise ValueError("K est hors de la chaîne : pas de strike de chaque côté")
    K1, K2 = bas[-1], haut[0]
    s1 = vol_implicite_strike(*chaine[K1], indice, F, K1, T)
    s2 = vol_implicite_strike(*chaine[K2], indice, F, K2, T)
    sigma = s1 + (s2 - s1) * (K - K1) / (K2 - K1)
    return binaire(F, K, sigma, 0.0, T)

def duree_annees(t_debut, t_fin):
    """Durée en années (base 365 jours) entre deux datetimes, de préférence en UTC."""
    secondes = (t_fin - t_debut).total_seconds()
    if secondes <= 0:
        raise ValueError("t_fin doit être strictement après t_debut")
    return secondes / (365 * 24 * 3600)

def sigma_en_K(K, sigmas):
    """σ au strike K, par interpolation lineaire entre les deux strikes voisins.
    sigmas : dict {strike: (sigma, n_trades)} renvoye par sigma_par_strike.
    Si K est dans le dict, on renvoie son sigma tel quel.
    Si K est hors de la zone couverte, erreur (pas d'extrapolation)."""
    if K in sigmas:
        return sigmas[K][0]
    strikes = sorted(sigmas)
    bas = [k for k in strikes if k < K]              # strikes sous K
    haut = [k for k in strikes if k > K]             # strikes au-dessus de K
    if not bas or not haut:
        raise ValueError("K hors de la zone couverte : pas de strike de chaque cote")
    K1, K2 = bas[-1], haut[0]                        # voisins les plus proches
    s1, s2 = sigmas[K1][0], sigmas[K2][0]
    return s1 + (s2 - s1) * (K - K1) / (K2 - K1)     # droite entre (K1, s1) et (K2, s2)

def annees(d1, d2):
    """Duree entre deux datetimes UTC, en annees (T des formules)."""
    return (d2 - d1).total_seconds() / SECONDES_AN


def sigma_cible(K, t, fin, e1, sig_e1, e2, sig_e2):
    """σ au strike K pour l'horizon du reglement.
    t : instant d'observation ; fin : reglement Polymarket ;
    e1, e2 : les 2 echeances Deribit (08:00 J et 08:00 J+1) ;
    sig_e1, sig_e2 : dicts {strike: (sigma, n)} de sigma_par_strike pour e1 et e2."""
    s1 = sigma_en_K(K, sig_e1)                       # σ a l'echeance J, au strike K
    s2 = sigma_en_K(K, sig_e2)                       # σ a l'echeance J+1
    return sigma_interpole(annees(t, fin), annees(t, e1), s1, annees(t, e2), s2)


def binaires(K, t, fin, e1, sig_e1, e2, sig_e2, F, demi=500):
    """Renvoie (A, B, sigma) : prix de la binaire « S_fin > K » par les 2 methodes.
    F : forward (on prend le spot, avec r = 0).
    A : N(d2) avec σ(K).
    B : call spread entre K-demi et K+demi, chacun avec son propre σ."""
    T = annees(t, fin)
    sigma = sigma_cible(K, t, fin, e1, sig_e1, e2, sig_e2)
    A = binaire(F, K, sigma, 0.0, T)
    K1, K2 = K - demi, K + demi
    c1 = call(F, K1, sigma_cible(K1, t, fin, e1, sig_e1, e2, sig_e2), 0.0, T)
    c2 = call(F, K2, sigma_cible(K2, t, fin, e1, sig_e1, e2, sig_e2), 0.0, T)
    B = (c1 - c2) / (K2 - K1)                        # binaire = -dC/dK
    return A, B, sigma