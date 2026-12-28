"""Citoyens similaires par KNN (k plus proches voisins, modèle local).

Chaque citoyen est un point défini par son activité des 90 derniers jours (mêmes mesures que la segmentation).
KNN n'apprend pas de règle : il cherche, dans la base, les points les plus proches. Aucun fichier de modèle à entraîner.
"""
import numpy as np

from .segmentation import VARIABLES, activite, simuler

K = 5
CONTEXTE = 10  # citoyens suivants, montrés en gris pour situer les voisins
LIBELLES = {"connexions": "Connexions", "trajets": "Mobilité", "signalements": "Signalements", "vie_locale": "Vie locale", "marche": "Marché"}


def _preparer(X):
    """Logarithme puis centrage-réduction : sans cela, les connexions (grands nombres) décideraient seules de la distance."""
    from sklearn.preprocessing import StandardScaler

    return StandardScaler().fit_transform(np.log1p(X))


def comparer(user_id=None):
    """(citoyens, résultat). Sans identifiant, on prend le citoyen qui a le plus d'actions."""
    from sklearn.neighbors import NearestNeighbors

    users, X = activite()
    if not users:
        return [], None
    ligne = {u.pk: i for i, u in enumerate(users)}
    i = ligne.get(user_id, int(np.argmax(X[:, 1:].sum(axis=1))))
    resultat = {"user": users[i], "activite": X[i], "voisins": [], "suivants": [], "moyenne": None, "suggestions": []}
    # Sans aucune action (les connexions ne suffisent pas), tous les comptes vides seraient « identiques » :
    # la comparaison n'aurait pas de sens.
    if len(users) <= K or not X[i, 1:].any():
        return users, resultat

    Z = _preparer(X)
    knn = NearestNeighbors(n_neighbors=min(len(users), K + CONTEXTE + 1)).fit(Z)
    distances, indices = knn.kneighbors(Z[i : i + 1])
    proches = [(users[j], float(d), X[j]) for d, j in zip(distances[0], indices[0]) if j != i][: K + CONTEXTE]
    voisins = np.array([x for _, _, x in proches[:K]])
    resultat.update(
        voisins=proches[:K],
        suivants=proches[K:],
        moyenne=voisins.mean(axis=0),
        # Service jamais utilisé par ce citoyen, mais utilisé par la majorité de ses voisins.
        suggestions=[(v, int((voisins[:, c] > 0).sum())) for c, v in enumerate(VARIABLES) if c and X[i, c] == 0 and (voisins[:, c] > 0).sum() > K / 2],
    )
    return users, resultat


def evaluer(graine=0):
    """Sur la population simulée, où le vrai profil est connu : les voisins retrouvent-ils ce profil ? (validation croisée)"""
    from sklearn.model_selection import cross_val_score
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    X, profils = simuler(graine=graine)
    scores = {
        k: float(cross_val_score(make_pipeline(FunctionTransformer(np.log1p), StandardScaler(), KNeighborsClassifier(k)), X, profils, cv=5).mean())
        for k in (1, 3, 5, 9, 15, 25)
    }
    return {"citoyens": len(X), "exactitude": scores, "hasard": float(np.bincount(profils).max() / len(profils))}


# --- Groupes de citoyens proches selon deux critères (page Statistiques) ---
K_RESEAU = 8  # voisins reliés à chaque comportement pour former les groupes
GROUPES_MAX = 5  # au-delà, le graphique devient illisible
POINTS_MIN = 12  # comportements différents
POINTS_MAX = 500  # au-delà, les points restants rejoignent le groupe de leur plus proche voisin


def _modularite(W, groupes):
    """Qualité d'un découpage : beaucoup de liens dans les groupes, peu entre eux (0 = comme au hasard)."""
    degres, H = W.sum(axis=1), np.eye(groupes.max() + 1)[groupes]
    total = degres.sum()
    return float(np.trace(H.T @ W @ H) / total - ((H.T @ degres) ** 2).sum() / total**2)


def former_groupes(P):
    """Groupes de points proches : (n° de groupe de chaque point, indices de ses voisins). P : points tous différents.

    1. KNN relie chaque point à ses K_RESEAU plus proches voisins : on obtient un réseau.
    2. Le réseau est découpé là où il y a le moins de liens (clustering spectral), de 2 à GROUPES_MAX groupes.
    3. On garde le nombre de groupes qui a la meilleure modularité.
    """
    import warnings

    from sklearn.cluster import SpectralClustering
    from sklearn.neighbors import NearestNeighbors

    Z = _preparer(P)
    voisins = NearestNeighbors(n_neighbors=K_RESEAU).fit(Z).kneighbors(return_distance=False)
    base = np.arange(len(Z)) if len(Z) <= POINTS_MAX else np.random.default_rng(0).permutation(len(Z))[:POINTS_MAX]
    proches = NearestNeighbors(n_neighbors=K_RESEAU).fit(Z[base])
    A = proches.kneighbors_graph().toarray()
    W = (A + A.T) / 2
    essais = []
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Graph is not fully connected")  # normal : des groupes bien séparés
        for k in range(2, GROUPES_MAX + 1):
            g = SpectralClustering(k, affinity="precomputed", assign_labels="cluster_qr", random_state=0).fit_predict(W)
            essais.append((_modularite(W, g), g))
    groupes = max(essais, key=lambda e: e[0])[1]
    return groupes[proches.kneighbors(Z, n_neighbors=1, return_distance=False)[:, 0]], voisins


def grouper(x="trajets", y="signalements"):
    """(points, groupes) selon deux critères. Les citoyens aux mêmes valeurs forment un seul point : ils restent ensemble."""
    users, X = activite()
    if not users:
        return [], []
    P, position = np.unique(X[:, [VARIABLES.index(x), VARIABLES.index(y)]], axis=0, return_inverse=True)
    if len(P) < POINTS_MIN:
        return [], []
    numeros, voisins = former_groupes(P)
    membres = [[] for _ in P]
    for u, i in zip(users, position.ravel()):
        membres[i].append(u)
    tailles = np.array([len(m) for m in membres])

    haut = np.log1p(P).max(axis=0)
    groupes = []
    for n in np.unique(numeros):
        ici = numeros == n
        moyenne = np.average(P[ici], axis=0, weights=tailles[ici])
        # Place du groupe sur chaque axe (même échelle que le graphique) : 0 = peu, 1 = moyen, 2 = beaucoup.
        part = np.average(np.log1p(P[ici]), axis=0, weights=tailles[ici]) / np.where(haut > 0, haut, 1)
        groupes.append({"n": n, "moyenne": moyenne, "niveaux": np.digitize(part, [1 / 3, 2 / 3]), "citoyens": int(tailles[ici].sum())})
    groupes.sort(key=lambda g: -g["citoyens"])
    rang = {g["n"]: r for r, g in enumerate(groupes)}
    points = [{"x": int(a), "y": int(b), "groupe": rang[n], "voisins": v.tolist(), "users": m} for (a, b), n, v, m in zip(P, numeros, voisins, membres)]
    return points, groupes
