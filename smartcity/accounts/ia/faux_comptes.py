"""Détection de faux comptes à l'inscription (Random Forest, modèle local).

Le modèle donne une probabilité et ses raisons à l'administrateur. Il ne bloque ni ne bannit jamais personne.
Le mot de passe et l'empreinte du visage ne sont pas analysés (seulement : Face ID configuré ou non).
"""
import re
import unicodedata
from datetime import timedelta
from difflib import SequenceMatcher

import numpy as np
from django.contrib.auth import get_user_model
from django.utils import timezone

from . import stockage

FICHIER = "faux_comptes.joblib"
# Niveaux : probabilité de faux compte à partir de laquelle on prévient l'administrateur.
SEUILS = {"eleve": 0.70, "moyen": 0.40}

# Variable -> raison affichée à l'administrateur quand elle fait monter le score.
RAISONS = {
    "nom_voyelles": "Nom inhabituel (proportion de voyelles)",
    "nom_consonnes": "Nom inhabituel (longue suite de consonnes)",
    "nom_identique": "Prénom et nom identiques",
    "email_ressemblance": "E-mail sans rapport avec le nom",
    "email_chiffres": "Beaucoup de chiffres dans l'e-mail",
    "email_alias": "Même boîte Gmail qu'un compte existant",
    "champs_remplis": "Profil peu rempli",
    "telephone_suspect": "Numéro de téléphone factice",
    "duree": "Formulaire rempli très vite",
    "inscriptions_ip": "Plusieurs inscriptions récentes depuis la même adresse IP",
    "visage": "Face ID non configuré",
}
VARIABLES = list(RAISONS)
# Une raison n'est affichée que si elle est vraie pour ce compte (47 s de remplissage n'est pas « très vite »).
VRAIE_SI = {
    "nom_voyelles": lambda v: v < 0.25 or v > 0.75,
    "nom_consonnes": lambda v: v >= 4,
    "nom_identique": lambda v: v == 1,
    "email_ressemblance": lambda v: v < 0.5,
    "email_chiffres": lambda v: v >= 0.3,
    "email_alias": lambda v: v >= 1,
    "champs_remplis": lambda v: v <= 1,
    "telephone_suspect": lambda v: v == 1,
    "duree": lambda v: v < 15,
    "inscriptions_ip": lambda v: v >= 2,
    "visage": lambda v: v == 0,
}
# Une absence de Face ID ou un profil court ne prouvent rien seuls : on ne les affiche pas comme premières raisons.
RAISONS_FAIBLES = {"visage", "champs_remplis"}


def _lettres(texte):
    texte = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", texte)


def normaliser_gmail(email):
    """a.b+promo@gmail.com et ab@gmail.com arrivent dans la même boîte."""
    local, _, domaine = (email or "").lower().partition("@")
    return f"{local.split('+')[0].replace('.', '')}@{domaine}"


def caracteristiques(i):
    prenom, nom = _lettres(i["first_name"]), _lettres(i["last_name"])
    complet = prenom + nom
    local = i["email"].split("@")[0]
    tel = i.get("phone_number") or ""
    valeurs = {
        # Nom écrit dans un autre alphabet : aucune lettre latine, donc valeur inconnue plutôt que suspecte.
        "nom_voyelles": sum(c in "aeiouy" for c in complet) / len(complet) if complet else np.nan,
        "nom_consonnes": max((len(s) for mot in (prenom, nom) for s in re.findall(r"[^aeiouy]+", mot)), default=0) if complet else np.nan,
        "nom_identique": float(bool(prenom) and prenom == nom),
        "email_ressemblance": max(SequenceMatcher(None, _lettres(local), x, autojunk=False).ratio() for x in (prenom + nom, nom + prenom, prenom, nom)) if complet else np.nan,
        "email_chiffres": sum(c.isdigit() for c in local) / max(1, len(local)),
        "email_alias": i["alias"],
        "champs_remplis": sum(bool(i.get(c)) for c in ("phone_number", "date_of_birth", "address", "city")),
        "telephone_suspect": float(bool(tel) and (len(set(tel)) <= 2 or tel in "01234567890" or tel in "09876543210")),
        "duree": np.nan if i["duree"] is None else min(i["duree"], 600),
        "inscriptions_ip": i["inscriptions_ip"],
        "visage": float(i["visage"]),
    }
    return [valeurs[v] for v in VARIABLES]


def _regles(X):
    """Référence sans apprentissage : au moins deux indices évidents."""
    c = {v: X[:, k] for k, v in enumerate(VARIABLES)}
    indices = [c["duree"] < 8, c["inscriptions_ip"] >= 3, c["email_alias"] >= 1, c["telephone_suspect"] == 1, c["nom_consonnes"] >= 5, c["nom_identique"] == 1]
    return (np.sum(indices, axis=0) >= 2).astype(int)


def _foret(graine):
    from sklearn.ensemble import RandomForestClassifier

    return RandomForestClassifier(n_estimators=200, min_samples_leaf=8, max_features="sqrt", random_state=graine)


def entrainer(n=8000, graine=0):
    """Entraîne la forêt, la compare aux règles simples sur des inscriptions jamais vues, et renvoie les mesures."""
    from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
    from sklearn.model_selection import train_test_split

    from .inscriptions_simulees import simuler

    inscriptions, y, types = simuler(n, graine=graine)
    X = np.array([caracteristiques(i) for i in inscriptions], dtype=float)
    Xa, Xt, ya, yt, _, tt = train_test_split(X, y, types, test_size=0.25, stratify=types, random_state=graine)

    foret = _foret(graine).fit(Xa, ya)
    p = foret.predict_proba(Xt)[:, 1]

    def mesures(pred):
        return {"precision": round(float(precision_score(yt, pred)), 3), "rappel": round(float(recall_score(yt, pred)), 3), "f1": round(float(f1_score(yt, pred)), 3)}

    eleve = p >= SEUILS["eleve"]
    metriques = {
        "inscriptions": n,
        "test": len(yt),
        "eleve": mesures(eleve),
        "moyen_ou_plus": mesures(p >= SEUILS["moyen"]),
        "regles": mesures(_regles(Xt)),
        "auc": round(float(roc_auc_score(yt, p)), 3),
        "precision_moyenne": round(float(average_precision_score(yt, p)), 3),
        "alertes_par_type": {t: round(float(eleve[tt == t].mean()), 3) for t in ("citoyen", "robot", "serie", "soigneux")},
        "citoyens_signales": round(float((p >= SEUILS["moyen"])[tt == "citoyen"].mean()), 3),
        # Calibration : parmi les scores proches de x, quelle part est vraiment fausse ?
        "calibration": [(round(float(p[z].mean()), 2), round(float(yt[z].mean()), 2), int(z.sum())) for a in np.arange(0, 1, 0.2) for z in [(p >= a) & (p < a + 0.2 + 1e-9 * (a > 0.7))] if z.any()],
        "importances": dict(sorted(zip(VARIABLES, foret.feature_importances_.round(3).tolist()), key=lambda c: -c[1])),
    }
    # Citoyen ordinaire : sert à expliquer un score en remplaçant une variable à la fois.
    stockage.enregistrer(FICHIER, {"foret": foret, "ordinaire": np.nanmedian(Xa[ya == 0], axis=0), "metriques": metriques, "entraine_le": timezone.now()})
    return metriques


def analyser(inscription):
    """{score, niveau, raisons} pour une inscription."""
    paquet = stockage.charger(FICHIER, entrainer)
    x = np.array(caracteristiques(inscription), dtype=float)
    # Une ligne par variable, remise à la valeur d'un citoyen ordinaire : la baisse du score mesure son effet.
    variantes = np.tile(x, (len(x) + 1, 1))
    for k in range(len(x)):
        variantes[k + 1, k] = paquet["ordinaire"][k]
    p = paquet["foret"].predict_proba(variantes)[:, 1]
    score = float(p[0])
    niveau = "eleve" if score >= SEUILS["eleve"] else "moyen" if score >= SEUILS["moyen"] else "faible"
    raisons = []
    if niveau != "faible":
        effets = sorted(((float(p[0] - p[k + 1]), v) for k, v in enumerate(VARIABLES)), key=lambda e: (e[1] in RAISONS_FAIBLES, -e[0]))
        raisons = [RAISONS[v] for effet, v in effets if effet >= 0.03 and VRAIE_SI[v](x[VARIABLES.index(v)])][:4] or ["Combinaison de plusieurs indices faibles"]
    return {"score": round(score, 3), "niveau": niveau, "raisons": raisons}


def evaluer_inscription(user, donnees, ip, duree):
    """Analyse un compte qui vient d'être créé et enregistre le résultat pour l'administration."""
    from accounts.models import EvaluationInscription, UserProfile

    boite = normaliser_gmail(user.email)
    autres = get_user_model().objects.exclude(pk=user.pk).exclude(email="").values_list("email", flat=True)
    depuis = timezone.now() - timedelta(hours=24)
    inscription = {
        **{c: donnees.get(c) for c in ("first_name", "last_name", "email", "phone_number", "date_of_birth", "address", "city")},
        "alias": sum(normaliser_gmail(e) == boite for e in autres),
        "duree": duree,
        "inscriptions_ip": EvaluationInscription.objects.filter(ip=ip, created_at__gte=depuis).count() if ip else 0,
        "visage": UserProfile.objects.filter(user=user, face_id_enabled=True).exists(),
    }
    return EvaluationInscription.objects.create(user=user, ip=ip, duree_remplissage=duree, **analyser(inscription))
