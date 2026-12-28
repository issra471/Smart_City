"""Segmentation des citoyens par K-Means (apprentissage non supervisé, modèle local).

Chaque citoyen est décrit par son activité des 90 derniers jours. Les comptages sont passés au logarithme
(quelques comptes très actifs écraseraient les autres) puis centrés-réduits, car K-Means compare des distances.
Le nombre de groupes est choisi par le score de silhouette. Les noms des groupes viennent de leurs centres.

Données d'apprentissage : la base si elle contient assez de citoyens, sinon une population simulée.
"""
from datetime import timedelta

import numpy as np
from django.contrib.auth import get_user_model
from django.db.models import Count
from django.utils import timezone

from . import stockage

FICHIER = "segmentation.joblib"
JOURS = 90
CITOYENS_MIN = 50  # en dessous, les groupes appris sur la base ne seraient pas fiables
VARIABLES = ["connexions", "trajets", "signalements", "vie_locale", "marche"]

# Moyennes sur 90 jours des profils simulés, dans l'ordre de VARIABLES, et leur part dans la population.
PROFILS_SIMULES = {
    "inactif": (0.26, (0.6, 0.1, 0.05, 0.1, 0.05)),
    "occasionnel": (0.24, (7, 1.2, 0.5, 0.8, 0.5)),
    "mobilite": (0.18, (22, 18, 0.6, 1, 0.5)),
    "signaleur": (0.12, (18, 1.5, 9, 2.5, 0.4)),
    "vie_locale": (0.11, (25, 1.5, 1, 14, 0.8)),
    "marche": (0.09, (24, 1, 0.4, 1.5, 11)),
}
NOMS = {
    "trajets": ("Usagers de la mobilité", "Réservent surtout des vélos, trottinettes et autres transports."),
    "signalements": ("Sentinelles du quartier", "Signalent des problèmes de voirie et des animaux."),
    "vie_locale": ("Acteurs de la vie locale", "Participent aux événements et aux salons de quartier."),
    "marche": ("Habitués du marché local", "Vendent et achètent sur le marché."),
}


def simuler(n=1500, graine=0):
    """Population simulée : (activité, vrai profil). La loi gamma-Poisson donne des citoyens différents dans un même profil."""
    rng = np.random.default_rng(graine)
    noms = list(PROFILS_SIMULES)
    profils = rng.choice(len(noms), size=n, p=[PROFILS_SIMULES[p][0] for p in noms])
    moyennes = np.array([PROFILS_SIMULES[p][1] for p in noms], dtype=float)[profils]
    return rng.poisson(moyennes * rng.gamma(3, 1 / 3, size=moyennes.shape)), profils


def sources(depuis, maintenant):
    """Ce qui compte comme activité : (variable, requête, champ du citoyen, champ de la date)."""
    from animaux.models import Observation
    from core.models import Message
    from evenements.models import Evenement
    from infrastructures.models import Signalement
    from marketplace.models import Commande, Produit
    from mobilite.models import Reservation

    from accounts.models import ConnectionLog

    evenements = Evenement.objects.filter(date__gte=depuis)
    return [
        ("connexions", ConnectionLog.objects.filter(logged_in_at__gte=depuis), "user", "logged_in_at"),
        ("trajets", Reservation.objects.exclude(statut="annulee").filter(date_depart__range=(depuis, maintenant)), "user", "date_depart"),
        ("signalements", Signalement.objects.filter(created_at__gte=depuis), "user", "created_at"),
        ("signalements", Observation.objects.filter(created_at__gte=depuis), "user", "created_at"),
        ("vie_locale", Message.objects.filter(created_at__gte=depuis, type="texte", supprime=False), "auteur", "created_at"),
        ("vie_locale", evenements, "participants", "date"),
        ("vie_locale", evenements, "organisateur", "date"),
        ("marche", Produit.objects.filter(created_at__gte=depuis), "vendeur", "created_at"),
        ("marche", Commande.objects.filter(created_at__gte=depuis), "acheteur", "created_at"),
    ]


def activite():
    """Activité réelle des citoyens actifs (hors administration) : (utilisateurs, tableau citoyens × VARIABLES)."""
    maintenant = timezone.now()
    users = list(get_user_model().objects.filter(is_staff=False, is_active=True).order_by("pk"))
    X = np.zeros((len(users), len(VARIABLES)))
    ligne = {u.pk: i for i, u in enumerate(users)}
    for variable, qs, champ, _ in sources(maintenant - timedelta(days=JOURS), maintenant):
        # order_by() : un tri par défaut du modèle fausserait le regroupement.
        for pk, n in qs.order_by().values_list(champ).annotate(n=Count("pk")):
            if pk in ligne:
                X[ligne[pk], VARIABLES.index(variable)] += n
    return users, X


def _nommer(centres):
    """Un nom unique par groupe, d'après son centre (moyennes d'activité sur 90 jours)."""
    centres = np.asarray(centres)
    usages = centres[:, 1:]
    reference = usages.max(axis=0).clip(min=1e-9)
    groupes = [None] * len(centres)
    sans_dominante = []
    pris = set()
    for i in np.argsort(-(usages / reference).max(axis=1)):
        j = int(np.argmax(usages[i] / reference))
        variable = VARIABLES[1:][j]
        # Dominante : ce groupe est celui qui utilise le plus ce service, et il l'utilise vraiment.
        if usages[i, j] >= 0.6 * reference[j] and usages[i, j] >= 2 and variable not in pris:
            pris.add(variable)
            groupes[i] = NOMS[variable]
        else:
            sans_dominante.append(i)
    sans_dominante.sort(key=lambda i: centres[i].sum())
    for rang, i in enumerate(sans_dominante):
        # Pas « peu actifs » : ce mot désigne un niveau d'activité (voir niveaux.py).
        nom, texte = "Sans préférence nette", "N'utilisent pas un service plus que les autres."
        deja = sum(1 for g in groupes if g and g[0].startswith(nom))
        groupes[i] = (f"{nom} {deja + 1}" if deja else nom, texte)
    return [{"nom": n, "description": d} for n, d in groupes]


def donnees(source, graine=0):
    """(activité, vrais profils ou None, source utilisée). « auto » : la base si elle est assez remplie."""
    if source in ("auto", "base"):
        X = activite()[1]
        if len(X) >= CITOYENS_MIN and len(np.unique(X, axis=0)) >= 10:
            return X, None, "base"
        if source == "base":
            raise ValueError(f"Pas assez de citoyens différents dans la base ({len(X)} ; {CITOYENS_MIN} au minimum).")
    X, profils = simuler(graine=graine)
    return X, profils, "simulation"


def entrainer(source="auto", graine=0):
    """Entraîne K-Means, l'enregistre et renvoie ses mesures."""
    from sklearn.cluster import KMeans
    from sklearn.metrics import adjusted_rand_score, silhouette_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    X, profils, source = donnees(source, graine)
    preparation = make_pipeline(FunctionTransformer(np.log1p), StandardScaler())
    Z = preparation.fit_transform(X)
    essais = {}
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=10, random_state=graine).fit(Z)
        essais[k] = (silhouette_score(Z, km.labels_), km)
    k = max(essais, key=lambda n: essais[n][0])
    silhouette, km = essais[k]
    centres = np.array([X[km.labels_ == g].mean(axis=0) for g in range(k)])
    metriques = {
        "source": source,
        "citoyens": len(X),
        "k": k,
        "silhouette": round(float(silhouette), 3),
        "silhouettes": {n: round(float(s), 3) for n, (s, _) in essais.items()},
        # Seulement en simulation, où le vrai profil est connu : 1 = groupes retrouvés à l'identique, 0 = hasard.
        "rand_ajuste": round(float(adjusted_rand_score(profils, km.labels_)), 3) if profils is not None else None,
    }
    groupes = _nommer(centres)
    for g, centre in zip(groupes, centres):
        g["moyennes"] = dict(zip(VARIABLES, centre.round(1).tolist()))
    # FunctionTransformer(np.log1p) et les autres étapes sont des objets scikit-learn : le tout s'enregistre tel quel.
    stockage.enregistrer(FICHIER, {"preparation": preparation, "kmeans": km, "groupes": groupes, "metriques": metriques, "entraine_le": timezone.now()})
    return metriques, groupes


def segmenter():
    """Groupe de chaque citoyen : (paquet du modèle, [(utilisateur, n° du groupe)])."""
    paquet = stockage.charger(FICHIER, entrainer)
    users, X = activite()
    if not users:
        return paquet, []
    return paquet, list(zip(users, paquet["kmeans"].predict(paquet["preparation"].transform(X)).tolist()))
