"""Niveau d'activité des citoyens par K-Means : Actifs, Peu actifs, Non actifs.

Deux mesures sur 90 jours, donc un résultat que l'on peut dessiner : les connexions et les actions
(trajets, signalements, vie locale, marché). Le nombre de groupes est fixé à 3 : c'est le choix de l'administration.
"""
import numpy as np
from django.utils import timezone

from . import segmentation, stockage

FICHIER = "niveaux.joblib"
NIVEAUX = ["Non actifs", "Peu actifs", "Actifs"]  # du centre le plus bas au plus haut


def _mesures(X):
    """citoyens × (connexions, total des actions)."""
    return np.column_stack([X[:, 0], X[:, 1:].sum(axis=1)])


def entrainer(source="auto", graine=0):
    from sklearn.cluster import KMeans
    from sklearn.metrics import adjusted_rand_score, silhouette_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    X, profils, source = segmentation.donnees(source, graine)
    M = _mesures(X)
    preparation = make_pipeline(FunctionTransformer(np.log1p), StandardScaler())
    Z = preparation.fit_transform(M)
    km = KMeans(n_clusters=3, n_init=10, random_state=graine).fit(Z)
    rang = np.argsort(np.argsort(km.cluster_centers_.sum(axis=1)))  # n° du groupe K-Means -> 0, 1, 2 par activité
    niveaux = rang[km.labels_]
    metriques = {
        "source": source,
        "citoyens": len(M),
        "silhouette": round(float(silhouette_score(Z, km.labels_)), 3),
        # Profils simulés 0 (inactif), 1 (occasionnel) et 2+ (tous les profils actifs).
        "rand_ajuste": round(float(adjusted_rand_score(np.minimum(profils, 2), niveaux)), 3) if profils is not None else None,
        "moyennes": {NIVEAUX[n]: M[niveaux == n].mean(axis=0).round(1).tolist() for n in range(3)},
    }
    stockage.enregistrer(FICHIER, {"preparation": preparation, "kmeans": km, "rang": rang, "metriques": metriques, "entraine_le": timezone.now()})
    return metriques


def classer():
    """(paquet du modèle, [(utilisateur, connexions, actions, niveau 0 à 2)])."""
    paquet = stockage.charger(FICHIER, entrainer)
    users, X = segmentation.activite()
    if not users:
        return paquet, []
    M = _mesures(X)
    niveaux = paquet["rang"][paquet["kmeans"].predict(paquet["preparation"].transform(M))]
    return paquet, [(u, int(c), int(a), int(n)) for u, (c, a), n in zip(users, M, niveaux)]
