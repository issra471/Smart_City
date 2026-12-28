"""Clients qui risquent de partir : petit réseau de neurones entraîné ici (scikit-learn, modèle local).

Entrée : l'activité du client semaine par semaine sur 12 semaines (connexions et actions), et son ancienneté.
Sortie : la probabilité qu'il ne fasse plus rien du tout (ni connexion, ni action) pendant les 4 semaines suivantes.

Apprentissage sur des clients simulés : la base n'a pas assez d'historique. Le futur de chaque client est lui aussi
simulé, et c'est lui qui donne la bonne réponse : un client « en baisse » peut revenir, un client fidèle peut s'arrêter.
"""
from datetime import datetime, time, timedelta

import numpy as np
from django.contrib.auth import get_user_model
from django.utils import timezone

from . import stockage
from .segmentation import VARIABLES, sources

FICHIER = "departs.joblib"
SEMAINES = 12  # observées
FUTUR = 4  # semaines à prédire
ANCIENNETE_MIN = 4  # semaines : avant, on ne connaît pas assez le client
COUCHES = (32, 16)
SEUILS = {"eleve": 0.60, "moyen": 0.35}  # probabilité de départ


def niveau(p):
    return "eleve" if p >= SEUILS["eleve"] else "moyen" if p >= SEUILS["moyen"] else "faible"


def simuler(n=30000, graine=0):
    """(connexions, actions, ancienneté, parti). Tableaux clients × semaines, la dernière colonne = la semaine passée."""
    rng = np.random.default_rng(graine)
    total = SEMAINES + FUTUR
    t = np.arange(total)
    rythme = rng.gamma(1.5, 1.2, size=(n, 1)) + 0.15  # connexions par semaine
    comportement = rng.choice(4, size=n, p=[0.50, 0.20, 0.15, 0.15])
    debut = rng.uniform(1, total, size=(n, 1))  # moment du changement, parfois dans le futur : alors imprévisible
    facteur = np.ones((n, total))
    baisse = rng.uniform(0.35, 0.85, size=(n, 1)) ** np.clip(t - debut, 0, None)
    arret = np.where(t >= debut, rng.choice([0, 0.1], size=(n, 1)), 1)
    irregulier = np.repeat(rng.gamma(0.6, 1 / 0.6, size=(n, total // 2)), 2, axis=1)  # par périodes de 2 semaines
    for i, f in ((1, baisse), (2, arret), (3, irregulier)):
        facteur[comportement == i] = f[comportement == i]
    facteur = facteur * rng.gamma(6, 1 / 6, size=(n, total))  # toutes les semaines ne se ressemblent pas
    connexions = rng.poisson(rythme * facteur)
    actions = rng.poisson(rythme * rng.gamma(1.2, 0.5, size=(n, 1)) * facteur)
    anciennete = np.where(rng.random(n) < 0.25, rng.integers(ANCIENNETE_MIN, SEMAINES + 1, size=n), SEMAINES)
    pas_encore_inscrit = t < (SEMAINES - anciennete)[:, None]
    connexions[pas_encore_inscrit] = actions[pas_encore_inscrit] = 0
    parti = (connexions[:, SEMAINES:] + actions[:, SEMAINES:]).sum(axis=1) == 0
    C, A = connexions[:, :SEMAINES], actions[:, :SEMAINES]
    gardes = (C + A).sum(axis=1) > 0  # sans aucune activité, le client est déjà parti : rien à prédire
    return C[gardes], A[gardes], anciennete[gardes], parti[gardes]


def _entree(C, A, anciennete):
    return np.column_stack([np.log1p(C), np.log1p(A), np.asarray(anciennete) / SEMAINES])


def _absence(C, A):
    """Nombre de semaines sans rien, jusqu'à aujourd'hui."""
    actif = (np.asarray(C) + np.asarray(A)) > 0
    return np.where(actif.any(axis=1), np.argmax(actif[:, ::-1], axis=1), SEMAINES)


def entrainer(graine=0):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    C, A, anc, y = simuler(graine=graine)
    Ct, At, anct, yt = simuler(6000, graine=graine + 1000)  # clients jamais vus
    reseau = make_pipeline(StandardScaler(), MLPClassifier(COUCHES, alpha=1.0, batch_size=256, early_stopping=True, max_iter=100, random_state=graine))
    reseau.fit(_entree(C, A, anc), y)
    logistique = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(_entree(C, A, anc), y)
    Xt = _entree(Ct, At, anct)
    p = reseau.predict_proba(Xt)[:, 1]

    def mesures(alerte):
        return {"precision": float(precision_score(yt, alerte)), "rappel": float(recall_score(yt, alerte)), "f1": float(f1_score(yt, alerte))}

    # Règle simple à battre : le meilleur nombre de semaines d'absence, choisi sur les données d'apprentissage.
    absences = _absence(C, A)
    regle = max(range(1, SEMAINES), key=lambda s: f1_score(y, absences >= s))
    tranches = [(p >= a) & (p < b) for a, b in ((0, 0.1), (0.1, 0.35), (0.35, 0.6), (0.6, 0.8), (0.8, 1.01))]
    metriques = {
        "clients": len(y),
        "test": len(yt),
        "partis": float(yt.mean()),
        "auc": float(roc_auc_score(yt, p)),
        "auc_logistique": float(roc_auc_score(yt, logistique.predict_proba(Xt)[:, 1])),
        "auc_regle": float(roc_auc_score(yt, _absence(Ct, At))),
        "eleve": mesures(p >= SEUILS["eleve"]),
        "moyen_ou_plus": mesures(p >= SEUILS["moyen"]),
        "regle_semaines": regle,
        "regle": mesures(_absence(Ct, At) >= regle),
        "calibration": [(float(p[m].mean()), float(yt[m].mean()), int(m.sum())) for m in tranches if m.any()],
    }
    stockage.enregistrer(FICHIER, {"reseau": reseau, "metriques": metriques, "entraine_le": timezone.now()})
    return metriques


def historique():
    """Activité réelle : (clients, tableau clients × VARIABLES × semaines, jours depuis la dernière activité ou None)."""
    maintenant = timezone.now()
    users = list(get_user_model().objects.filter(is_staff=False, is_active=True).order_by("pk"))
    ligne = {u.pk: i for i, u in enumerate(users)}
    H = np.zeros((len(users), len(VARIABLES), SEMAINES))
    dernier = [None] * len(users)
    for variable, qs, champ, date in sources(maintenant - timedelta(weeks=SEMAINES), maintenant):
        for pk, quand in qs.order_by().values_list(champ, date):
            if pk not in ligne:
                continue
            if not isinstance(quand, datetime):
                quand = timezone.make_aware(datetime.combine(quand, time()))
            age = maintenant - quand
            semaine = age // timedelta(weeks=1)
            if 0 <= semaine < SEMAINES:  # un événement à venir ne compte pas encore
                i = ligne[pk]
                H[i, VARIABLES.index(variable), SEMAINES - 1 - semaine] += 1
                dernier[i] = age.days if dernier[i] is None else min(dernier[i], age.days)
    return users, H, dernier


def predire():
    """(paquet du modèle, clients évalués, nombre déjà partis, nombre trop récents)."""
    paquet = stockage.charger(FICHIER, entrainer)
    users, H, dernier = historique()
    maintenant = timezone.now()
    anciennete = np.array([(maintenant - u.date_joined) // timedelta(weeks=1) for u in users], dtype=int)
    recents = anciennete < ANCIENNETE_MIN
    partis = ~recents & np.array([d is None for d in dernier], dtype=bool)
    gardes = np.flatnonzero(~recents & ~partis)
    if not len(gardes):
        return paquet, [], int(partis.sum()), int(recents.sum())
    C, A = H[gardes, 0], H[gardes, 1:].sum(axis=1)
    p = paquet["reseau"].predict_proba(_entree(C, A, anciennete[gardes].clip(max=SEMAINES)))[:, 1]
    clients = []
    for i, c, a, risque in zip(gardes, C, A, p):
        services = H[i, 1:].sum(axis=1)
        semaines = c + a
        clients.append({
            "user": users[i],
            "risque": float(risque),
            "niveau": niveau(risque),
            "avant": int(semaines[-8:-4].sum()),
            "maintenant": int(semaines[-4:].sum()),
            "absence": dernier[i],
            "service": VARIABLES[1 + int(services.argmax())] if services.any() else None,
        })
    clients.sort(key=lambda c: -c["risque"])
    return paquet, clients, int(partis.sum()), int(recents.sum())
