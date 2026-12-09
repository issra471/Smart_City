"""Logique métier du module Animaux (stepper de progression, volontaires, etc.)."""
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from core.inertia_utils import display_name, iso
from core.models import Habitant, Notification
from core.notifications import _silencieuse
from .geo import bounding_box, haversine
from .models import CommentaireAnimal, EngagementVolontaire, NotePartenaire


MAX_VOLONTAIRES_ACTIFS = 3
MAX_COMMENTAIRE_LEN = 500
MAX_COMMENTAIRES_PAR_MINUTE = 5
FENETRE_REGROUPEMENT_COMMENTAIRE = timedelta(minutes=10)


ETAPES_PROGRESSION = [
    {"key": "signale", "label": "Signalé"},
    {"key": "pris_en_charge", "label": "Pris en charge"},
    {"key": "en_soins", "label": "En soins"},
    {"key": "resolu", "label": "Résolu"},
]

_STATUT_VERS_ETAPE = {
    "ouvert": "signale",
    "sans_partenaire": "signale",
    "en_cours": "pris_en_charge",
    "en_soins": "en_soins",
    "resolu": "resolu",
}

_ETAPE_INDEX = {e["key"]: idx for idx, e in enumerate(ETAPES_PROGRESSION)}

STATUTS_ACTIFS = ("ouvert", "en_cours", "en_soins", "sans_partenaire")


def format_duree(delta):
    """Formate un timedelta en durée lisible en français (ex. '2 h 15 min')."""
    if delta is None:
        return None
    total_seconds = max(0, int(delta.total_seconds()))
    if total_seconds < 60:
        return "< 1 min"
    total_minutes = total_seconds // 60
    jours, reste_min = divmod(total_minutes, 1440)
    heures, minutes = divmod(reste_min, 60)
    if jours > 0:
        return f"{jours} j {heures} h" if heures else f"{jours} j"
    if heures > 0:
        return f"{heures} h {minutes:02d} min" if minutes else f"{heures} h"
    return f"{minutes} min"


def libelle_statut(observation):
    """Retourne le libellé lisible du statut, y compris pour d'éventuels statuts hérités."""
    if observation.statut == "sans_partenaire":
        return "Signalé"
    return observation.get_statut_display()


def etape_courante(signalement):
    """Mappe le statut réel du signalement vers une des 4 étapes ou un état spécial."""
    if not signalement.urgence:
        return {"key": "observation", "index": 0, "label": "Observation"}
    if signalement.statut == "rejete":
        return {"key": "rejete", "index": -1, "label": "Rejeté"}
    etape_key = _STATUT_VERS_ETAPE.get(signalement.statut, "signale")
    return {
        "key": etape_key,
        "index": _ETAPE_INDEX[etape_key],
        "label": ETAPES_PROGRESSION[_ETAPE_INDEX[etape_key]]["label"],
    }


def _dates_entree_etapes(signalement):
    """Extrait la première date d'entrée pour chaque étape depuis l'historique."""
    historiques = list(signalement.historiques_statut.all())
    historiques.sort(key=lambda h: (h.date, h.pk or 0))
    entrees = {}
    rejet_date = None
    dernier_index_valide = 0

    for h in historiques:
        if h.nouveau_statut == "rejete":
            if rejet_date is None:
                rejet_date = h.date
            continue
        etape_key = _STATUT_VERS_ETAPE.get(h.nouveau_statut)
        if etape_key:
            entrees.setdefault(etape_key, h.date)
            dernier_index_valide = max(dernier_index_valide, _ETAPE_INDEX[etape_key])

    # Garantit que l'étape initiale a toujours la date de création si l'historique est vide.
    if "signale" not in entrees and signalement.created_at:
        entrees["signale"] = signalement.created_at

    return entrees, rejet_date, dernier_index_valide


def construire_stepper(signalement, now=None):
    """Construit les données du composant <ProgressStepper /> avec dates et durées."""
    now = now or timezone.now()
    courant = etape_courante(signalement)

    if not signalement.urgence:
        return {
            "kind": "observation",
            "current_key": "observation",
            "current_index": 0,
            "status_label": "Observation partagée",
            "date": iso(signalement.created_at),
            "steps": [
                {
                    "key": "observation",
                    "label": "Observation partagée",
                    "status": "done",
                    "date": iso(signalement.created_at),
                    "duration": None,
                }
            ],
        }

    entrees, rejet_date, dernier_index_valide = _dates_entree_etapes(signalement)
    est_rejete = signalement.statut == "rejete"
    est_resolu = signalement.statut == "resolu"
    index_actif = dernier_index_valide if est_rejete else courant["index"]

    if est_rejete:
        kind = "rejete"
    elif signalement.statut == "sans_partenaire" or (signalement.statut == "ouvert" and not signalement.partenaire_id):
        kind = "sans_partenaire"
    else:
        kind = "normal"

    steps = []
    for i, etape in enumerate(ETAPES_PROGRESSION):
        key = etape["key"]
        date_entree = entrees.get(key)

        if est_rejete:
            step_status = "done" if i <= index_actif else "pending"
        elif est_resolu:
            step_status = "done"
        elif i < index_actif:
            step_status = "done"
        elif i == index_actif:
            step_status = "current"
        else:
            step_status = "pending"

        duree = None
        if step_status == "done" and date_entree is not None:
            # Cherche la date d'entrée de l'étape suivante réellement atteinte (ou date de rejet).
            date_suivante = None
            for j in range(i + 1, len(ETAPES_PROGRESSION)):
                if ETAPES_PROGRESSION[j]["key"] in entrees:
                    date_suivante = entrees[ETAPES_PROGRESSION[j]["key"]]
                    break
            if date_suivante is None and est_rejete:
                date_suivante = rejet_date
            if date_suivante is not None:
                duree = format_duree(date_suivante - date_entree)
        elif step_status == "current" and date_entree is not None:
            duree = format_duree(now - date_entree)

        steps.append(
            {
                "key": key,
                "label": etape["label"],
                "status": step_status,
                "date": iso(date_entree) if step_status != "pending" else None,
                "duration": duree,
            }
        )

    return {
        "kind": kind,
        "current_key": courant["key"],
        "current_index": index_actif,
        "status_label": libelle_statut(signalement),
        "rejected_at": iso(rejet_date) if est_rejete else None,
        "steps": steps,
    }


def enregistrer_observation(observation, auteur=None, update_fields=None):
    """Point d'entrée unique côté vues pour sauvegarder en traçant l'auteur du changement de statut."""
    observation._statut_auteur = auteur
    observation.save(update_fields=update_fields)
    return observation


def notifier_engagement_volontaire(signalement, volontaire):
    """Prévient l'auteur du signalement dans sa cloche (sans doublon pour un même volontaire/cas)."""
    if not signalement.user_id or signalement.user_id == volontaire.pk:
        return None
    if getattr(signalement.user, "is_staff", False):
        return None
    groupe = f"animaux:vol:{signalement.pk}:{volontaire.pk}"
    if Notification.objects.filter(user_id=signalement.user_id, groupe=groupe).exists():
        return None
    habitant = Habitant.objects.filter(user_id=signalement.user_id).first()
    nom = display_name(volontaire)
    return Notification.objects.create(
        user_id=signalement.user_id,
        type="statut",
        titre=f"{nom} s'occupe de votre signalement"[:160],
        message=f"{signalement.titre} · Un voisin est en route pour aider."[:300],
        url=reverse("animaux:detail", args=[signalement.pk]),
        icone="autre",
        groupe=groupe,
        silencieuse=_silencieuse(habitant, False),
    )


def engager_volontaire(signalement, citoyen, message=""):
    """Enregistre l'engagement actif d'un citoyen volontaire sur un signalement ouvert."""
    if not citoyen or not citoyen.is_authenticated or citoyen.is_staff:
        raise PermissionDenied("Seul un citoyen connecté peut s'engager comme volontaire.")
    if not signalement.urgence or signalement.termine:
        raise ValidationError("Ce signalement n'est plus ouvert aux engagements volontaires.")

    msg = (message or "").strip()
    if len(msg) > 200:
        raise ValidationError("Le message ne doit pas dépasser 200 caractères.")

    with transaction.atomic():
        existant = EngagementVolontaire.objects.filter(
            signalement=signalement,
            citoyen=citoyen,
            statut="en_route",
        ).first()
        if existant:
            return existant, False

        nb_actifs = EngagementVolontaire.objects.filter(
            signalement=signalement,
            statut="en_route",
        ).count()
        if nb_actifs >= MAX_VOLONTAIRES_ACTIFS:
            raise ValidationError(
                f"Ce cas compte déjà {MAX_VOLONTAIRES_ACTIFS} volontaires actifs en route."
            )

        try:
            engagement = EngagementVolontaire.objects.create(
                signalement=signalement,
                citoyen=citoyen,
                statut="en_route",
                message=msg,
            )
        except IntegrityError as exc:
            raise ValidationError("Vous êtes déjà engagé sur ce signalement.") from exc

    notifier_engagement_volontaire(signalement, citoyen)
    return engagement, True


def terminer_engagement(engagement, acteur):
    """Clôture un engagement volontaire (par son auteur ou par un administrateur)."""
    if not acteur or not acteur.is_authenticated:
        raise PermissionDenied
    if not acteur.is_staff and engagement.citoyen_id != acteur.pk:
        raise PermissionDenied("Vous ne pouvez terminer que votre propre engagement.")
    if engagement.statut != "termine":
        engagement.statut = "termine"
        engagement.date_fin = timezone.now()
        engagement.save(update_fields=["statut", "date_fin"])
    return engagement


def cloturer_engagements_actifs(signalement, now=None):
    """Termine automatiquement tous les engagements actifs lorsque le cas est clôturé."""
    return EngagementVolontaire.objects.filter(
        signalement=signalement,
        statut="en_route",
    ).update(statut="termine", date_fin=now or timezone.now())


def appliquer_bbox_proximite(queryset, lat, lng, rayon=None):
    """Pré-filtre SQL par rectangle englobant lorsqu'un rayon est demandé."""
    if lat is None or lng is None:
        return queryset
    if rayon is not None:
        lat_min, lat_max, lng_min, lng_max = bounding_box(lat, lng, rayon)
        return queryset.filter(
            latitude__isnull=False,
            longitude__isnull=False,
            latitude__range=(lat_min, lat_max),
            longitude__range=(lng_min, lng_max),
        )
    return queryset


def trier_et_filtrer_proximite(observations, lat, lng, rayon=None):
    """Calcule la distance Haversine exacte, filtre par rayon et trie par distance croissante."""
    if lat is None or lng is None:
        return [(o, None) for o in observations]

    resultats = []
    for o in observations:
        if o.latitude is None or o.longitude is None:
            if rayon is None:
                resultats.append((o, None))
            continue
        distance = round(haversine(lat, lng, o.latitude, o.longitude))
        if rayon is not None and distance > rayon:
            continue
        resultats.append((o, distance))

    resultats.sort(
        key=lambda item: (
            item[1] is None,
            item[1] if item[1] is not None else 0,
            -item[0].created_at.timestamp(),
        )
    )
    return resultats


def role_commentaire(signalement, auteur):
    """Détermine le badge de rôle d'un participant dans le fil de discussion."""
    if not auteur:
        return None, None
    if getattr(auteur, "is_staff", False):
        return "admin", "Admin"
    partenaire = getattr(signalement, "partenaire", None)
    if partenaire is not None and getattr(partenaire, "utilisateur_id", None) == auteur.pk:
        return "partenaire", "Partenaire"
    if signalement.user_id == auteur.pk:
        return "auteur", "Auteur du signalement"
    return None, None


def notifier_commentaire(signalement, auteur, contenu):
    """Notifie l'auteur du signalement (regroupement si même auteur en moins de 10 minutes)."""
    if not signalement.user_id or signalement.user_id == auteur.pk:
        return None
    if getattr(signalement.user, "is_staff", False):
        return None

    now = timezone.now()
    groupe = f"animaux:com:{signalement.pk}:{auteur.pk}"
    habitant = Habitant.objects.filter(user_id=signalement.user_id).first()
    nom = display_name(auteur)
    url = reverse("animaux:detail", args=[signalement.pk])

    recente = Notification.objects.filter(
        user_id=signalement.user_id,
        type="statut",
        groupe=groupe,
        lu=False,
        created_at__gte=now - FENETRE_REGROUPEMENT_COMMENTAIRE,
    ).first()

    if recente:
        recente.nombre += 1
        recente.titre = f"{nom} a publié {recente.nombre} commentaires sur votre signalement"[:160]
        recente.message = contenu[:300]
        recente.url = url
        recente.created_at = now
        recente.silencieuse = _silencieuse(habitant, False)
        recente.save()
        return recente

    return Notification.objects.create(
        user_id=signalement.user_id,
        type="statut",
        titre=f"{nom} a commenté votre signalement"[:160],
        message=contenu[:300],
        url=url,
        icone="autre",
        groupe=groupe,
        silencieuse=_silencieuse(habitant, False),
    )


def ajouter_commentaire(signalement, auteur, contenu_brut):
    """Valide et crée un commentaire dans la discussion d'un signalement (avec anti-spam)."""
    if not auteur or not auteur.is_authenticated:
        raise PermissionDenied("Vous devez être connecté pour commenter.")
    if signalement.statut == "rejete":
        raise ValidationError("Les commentaires sont désactivés sur un signalement rejeté.")

    contenu = (contenu_brut or "").strip()
    if not contenu:
        raise ValidationError("Le commentaire ne peut pas être vide.")
    if len(contenu) > MAX_COMMENTAIRE_LEN:
        raise ValidationError(f"Le commentaire ne doit pas dépasser {MAX_COMMENTAIRE_LEN} caractères.")

    une_minute = timezone.now() - timedelta(minutes=1)
    nb_recents = CommentaireAnimal.objects.filter(
        auteur=auteur,
        date_creation__gte=une_minute,
    ).count()
    if nb_recents >= MAX_COMMENTAIRES_PAR_MINUTE:
        raise ValidationError(
            f"Limite atteinte : maximum {MAX_COMMENTAIRES_PAR_MINUTE} commentaires par minute."
        )

    commentaire = CommentaireAnimal.objects.create(
        signalement=signalement,
        auteur=auteur,
        contenu=contenu,
    )
    notifier_commentaire(signalement, auteur, contenu)
    return commentaire


def supprimer_commentaire(commentaire, acteur):
    """Suppression douce d'un commentaire (par son auteur ou par un administrateur)."""
    if not acteur or not acteur.is_authenticated:
        raise PermissionDenied
    if not acteur.is_staff and commentaire.auteur_id != acteur.pk:
        raise PermissionDenied("Vous ne pouvez supprimer que vos propres commentaires.")
    if not commentaire.supprime:
        commentaire.supprime = True
        commentaire.supprime_par = acteur
        commentaire.save(update_fields=["supprime", "supprime_par"])
    return commentaire


def enregistrer_note_partenaire(signalement, citoyen, note_brute, commentaire_brut=""):
    """Enregistre ou modifie la note (1 à 5) du citoyen auteur pour l'intervention du partenaire."""
    if not citoyen or not citoyen.is_authenticated or citoyen.is_staff:
        raise PermissionDenied("Seul un citoyen peut noter l'intervention.")
    if signalement.user_id != citoyen.pk:
        raise PermissionDenied("Seul l'auteur du signalement peut noter cette intervention.")
    if signalement.statut != "resolu" or not signalement.partenaire_id:
        raise ValidationError(
            "La notation n'est possible que lorsque le signalement est résolu et confié à un partenaire."
        )

    try:
        note_str = str(note_brute).strip()
        if not note_str.isdigit():
            raise ValueError
        note = int(note_str)
    except (TypeError, ValueError) as exc:
        raise ValidationError("La note doit être un entier compris entre 1 et 5.") from exc

    if not 1 <= note <= 5:
        raise ValidationError("La note doit être comprise entre 1 et 5.")

    commentaire = (commentaire_brut or "").strip()
    if len(commentaire) > 300:
        raise ValidationError("Le commentaire ne doit pas dépasser 300 caractères.")

    note_obj, created = NotePartenaire.objects.update_or_create(
        signalement=signalement,
        defaults={
            "partenaire": signalement.partenaire,
            "citoyen": citoyen,
            "note": note,
            "commentaire": commentaire,
        },
    )
    return note_obj, created


def supprimer_note_partenaire(note_obj, acteur):
    """Suppression d'une note partenaire (administration uniquement)."""
    if not acteur or not acteur.is_authenticated or not acteur.is_staff:
        raise PermissionDenied("Seule l'administration peut supprimer une note.")
    note_obj.delete()

