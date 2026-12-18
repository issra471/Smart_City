"""Gamification du module Animaux : badges, niveaux et classement de quartier calculés à la volée."""
from collections import Counter

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Count, Q

from core.models import Habitant, Quartier


# Constantes centralisées : seuils (Bronze, Argent, Or) et pondération des points.
BADGES_DEFINITIONS = [
    {
        "key": "sentinelle",
        "description": "Signalez un animal errant, blessé ou perdu dans la ville.",
        "nom": "Sentinelle",
        "icone": "shield",
        "compteur": "signalements",
        "unite_singulier": "signalement",
        "unite_pluriel": "signalements",
        "seuils": (3, 10, 25),
    },
    {
        "key": "sauveur",
        "description": "Un de vos signalements est marqué « Résolu » par l'équipe municipale.",
        "nom": "Sauveur",
        "icone": "heart_pulse",
        "compteur": "resolus",
        "unite_singulier": "cas résolu",
        "unite_pluriel": "cas résolus",
        "seuils": (1, 5, 15),
    },
    {
        "key": "voisin_vigilant",
        "description": "Cliquez « Je l'ai vu aussi » sur le signalement urgent d'un autre citoyen.",
        "nom": "Voisin vigilant",
        "icone": "eye",
        "compteur": "confirmations",
        "unite_singulier": "confirmation",
        "unite_pluriel": "confirmations",
        "seuils": (5, 15, 40),
    },
    {
        "key": "bon_voisin",
        "description": "Engagez-vous comme volontaire sur un cas urgent, puis terminez votre intervention.",
        "nom": "Bon voisin",
        "icone": "hand_heart",
        "compteur": "engagements",
        "unite_singulier": "engagement terminé",
        "unite_pluriel": "engagements terminés",
        "seuils": (1, 5, 10),
    },
    {
        "key": "bavard_utile",
        "description": "Ajoutez un commentaire utile sur un signalement (les commentaires supprimés ne comptent pas).",
        "nom": "Bavard utile",
        "icone": "message",
        "compteur": "commentaires",
        "unite_singulier": "commentaire",
        "unite_pluriel": "commentaires",
        "seuils": (5, 20, 50),
    },
]

NIVEAUX_LABELS = {0: "aucun", 1: "bronze", 2: "argent", 3: "or"}
NIVEAUX_TITRES = {0: "Verrouillé", 1: "Bronze", 2: "Argent", 3: "Or"}

POINTS_PAR_ACTION = {
    "signalements": 10,
    "resolus": 25,
    "confirmations": 3,
    "engagements": 15,
    "commentaires": 2,
}


def _annoter_compteurs(queryset):
    """Agrège en une seule requête SQL les 5 compteurs d'activité animale par utilisateur."""
    return queryset.annotate(
        nb_signalements=Count("observations", distinct=True),
        nb_resolus=Count("observations", filter=Q(observations__statut="resolu"), distinct=True),
        nb_confirmations=Count("animaux_vus_aussi", distinct=True),
        nb_commentaires=Count("commentaires_animaux", filter=Q(commentaires_animaux__supprime=False), distinct=True),
        nb_engagements=Count("engagements_animaux", filter=Q(engagements_animaux__statut="termine"), distinct=True),
    )


def _extraire_compteurs(u):
    compteurs = {
        "signalements": getattr(u, "nb_signalements", 0) or 0,
        "resolus": getattr(u, "nb_resolus", 0) or 0,
        "confirmations": getattr(u, "nb_confirmations", 0) or 0,
        "engagements": getattr(u, "nb_engagements", 0) or 0,
        "commentaires": getattr(u, "nb_commentaires", 0) or 0,
    }
    compteurs["points"] = sum(compteurs[k] * poids for k, poids in POINTS_PAR_ACTION.items())
    return compteurs


def compteurs_citoyen(user):
    """Retourne les compteurs d'activité d'un citoyen via une agrégation ORM unique."""
    if not user or not user.is_authenticated:
        return {"signalements": 0, "resolus": 0, "confirmations": 0, "engagements": 0, "commentaires": 0, "points": 0}
    User = get_user_model()
    u = _annoter_compteurs(User.objects.filter(pk=user.pk)).first()
    if not u:
        return {"signalements": 0, "resolus": 0, "confirmations": 0, "engagements": 0, "commentaires": 0, "points": 0}
    return _extraire_compteurs(u)


def calculer_badges(compteurs):
    """Calcule la liste complète des badges, niveaux et progression vers le niveau suivant."""
    badges = []
    for defn in BADGES_DEFINITIONS:
        val = compteurs.get(defn["compteur"], 0)
        s1, s2, s3 = defn["seuils"]
        if val >= s3:
            niveau_num = 3
            precedent, prochain = s3, None
        elif val >= s2:
            niveau_num = 2
            precedent, prochain = s2, s3
        elif val >= s1:
            niveau_num = 1
            precedent, prochain = s1, s2
        else:
            niveau_num = 0
            precedent, prochain = 0, s1

        if prochain is None:
            restant = 0
            pct = 100
            prog_txt = "Niveau maximum atteint !"
        else:
            restant = max(0, prochain - val)
            span = max(1, prochain - precedent)
            pct = min(100, max(0, round(((val - precedent) / span) * 100)))
            unite = defn["unite_singulier"] if restant == 1 else defn["unite_pluriel"]
            prog_txt = f"encore {restant} {unite} pour le prochain niveau"

        badges.append(
            {
                "key": defn["key"],
                "name": defn["nom"],
                "description": defn["description"],
                "points_per_action": POINTS_PAR_ACTION[defn["compteur"]],
                "icon": defn["icone"],
                "count": val,
                "level_num": niveau_num,
                "level": NIVEAUX_LABELS[niveau_num],
                "level_label": NIVEAUX_TITRES[niveau_num],
                "unlocked": niveau_num > 0,
                "thresholds": list(defn["seuils"]),
                "next_threshold": prochain,
                "remaining": restant,
                "progress_pct": pct,
                "progress_text": prog_txt,
            }
        )
    return badges


def badge_principal(badges):
    """Retourne le badge le plus élevé débloqué par le citoyen (ou None)."""
    debloques = [b for b in badges if b["unlocked"]]
    if not debloques:
        return None
    return max(debloques, key=lambda b: (b["level_num"], b["count"]))


def niveaux_badges_utilisateur(user):
    """Retourne un dictionnaire {key: niveau_num} pour comparer avant/après une action."""
    if not user or not user.is_authenticated or user.is_staff:
        return {}
    badges = calculer_badges(compteurs_citoyen(user))
    return {b["key"]: b["level_num"] for b in badges}


def verifier_nouveaux_badges(request, user, niveaux_avant):
    """Compare les niveaux avant/après et envoie un toast flash Inertia si un palier est franchi."""
    if not user or not user.is_authenticated or user.is_staff or not niveaux_avant:
        return []
    badges_apres = calculer_badges(compteurs_citoyen(user))
    nouveaux = []
    for b in badges_apres:
        ancien = niveaux_avant.get(b["key"], 0)
        if b["level_num"] > ancien:
            messages.success(request, f"Nouveau badge : {b['name']} niveau {b['level_num']}")
            nouveaux.append(b)
    return nouveaux


def nom_anonyme(user):
    """Prénom et initiale du nom uniquement (aucune donnée personnelle sensible)."""
    prenom = (user.first_name or "").strip()
    nom = (user.last_name or "").strip()
    if prenom and nom:
        return f"{prenom} {nom[0].upper()}."
    if prenom:
        return prenom
    username = (user.get_username() or "Citoyen").strip()
    if nom:
        return f"{username} {nom[0].upper()}."
    return f"{username[:3]}…" if len(username) > 4 else username


def determiner_quartier_citoyen(user):
    """Détermine le quartier du citoyen : profil Habitant, sinon quartier le plus fréquent de ses signalements."""
    if not user or not user.is_authenticated:
        return None, "global"

    habitant = Habitant.objects.filter(user=user).prefetch_related("quartiers").first()
    if habitant:
        q = habitant.quartiers.order_by("nom").first()
        if q:
            return q, "profil"

    coords = list(
        user.observations.exclude(latitude=None)
        .exclude(longitude=None)
        .values_list("latitude", "longitude")
    )
    if coords:
        compteur_q = Counter()
        for lat, lng in coords:
            q = Quartier.pour_position(lat, lng)
            if q:
                compteur_q[q] += 1
        if compteur_q:
            return compteur_q.most_common(1)[0][0], "signalements"

    return None, "global"


def classement_citoyens(user=None, limite=5):
    """Top 5 du quartier du citoyen (ou classement global si aucun quartier fiable n'est déterminé)."""
    quartier, source = determiner_quartier_citoyen(user) if (user and user.is_authenticated and not user.is_staff) else (None, "global")
    User = get_user_model()
    citoyens_qs = User.objects.filter(is_active=True, is_staff=False)

    if quartier is not None:
        from .models import Observation

        # Inclut les citoyens abonnés à ce quartier ET ceux dont un signalement est dans ce quartier.
        ids_obs = set()
        for uid, lat, lng in Observation.objects.exclude(latitude=None).exclude(longitude=None).values_list("user_id", "latitude", "longitude"):
            q = Quartier.pour_position(lat, lng)
            if q and q.pk == quartier.pk:
                ids_obs.add(uid)
        citoyens_qs = citoyens_qs.filter(Q(habitant__quartiers=quartier) | Q(pk__in=ids_obs)).distinct()

    citoyens_annotes = list(_annoter_compteurs(citoyens_qs))
    lignes = []
    for u in citoyens_annotes:
        c = _extraire_compteurs(u)
        lignes.append(
            {
                "id": u.pk,
                "name": nom_anonyme(u),
                "points": c["points"],
                "resolved": c["resolus"],
                "reports": c["signalements"],
                "is_me": bool(user and user.is_authenticated and u.pk == user.pk),
            }
        )

    lignes.sort(key=lambda r: (-r["points"], -r["resolved"], -r["reports"], r["id"]))

    ma_ligne = None
    for idx, r in enumerate(lignes, start=1):
        r["rank"] = idx
        if r["is_me"]:
            ma_ligne = r

    return {
        "scope": "quartier" if quartier else "global",
        "district_name": quartier.nom if quartier else "Toute la ville",
        "source": source,
        "top": lignes[:limite],
        "me": ma_ligne,
        "total_citizens": len(lignes),
    }


def bilan_citoyen_animaux(user):
    """Assemble compteurs, badges et classement pour l'espace citoyen."""
    compteurs = compteurs_citoyen(user)
    badges = calculer_badges(compteurs)
    return {
        "counters": compteurs,
        "points": compteurs["points"],
        "badges": badges,
        "main_badge": badge_principal(badges),
        "leaderboard": classement_citoyens(user),
    }
