"""Qui reçoit quelle notification. Appelé par les modules (signalements…) et par les annonces de la ville.

Règles :
- on n'est jamais notifié de sa propre action ; l'administration ne reçoit pas ces notifications ;
- préférences du citoyen : catégories suivies, « urgences seulement » ;
- plusieurs nouveaux signalements dans le même quartier en moins d'une heure : une seule notification qui compte ;
- nuit calme (22 h – 7 h) : la notification arrive sans bulle à l'écran, sauf urgence.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from .inertia_utils import iso
from .models import Habitant, Notification

REGROUPEMENT = timedelta(hours=1)


def est_la_nuit(now=None):
    h = timezone.localtime(now or timezone.now()).hour
    return h >= 22 or h < 7


def _silencieuse(habitant, urgent):
    return bool(habitant and habitant.nuit_calme and est_la_nuit() and not urgent)


def notification_payload(n):
    return {
        "id": n.pk,
        "type": n.type,
        "title": n.titre,
        "message": n.message,
        "url": n.url,
        "icon": n.icone,
        "count": n.nombre,
        "silent": n.silencieuse,
        "read": n.lu,
        "date": iso(n.created_at),
        "read_url": reverse("notification_lue", args=[n.pk]),
    }


def nouveau_signalement(s):
    """Prévient les habitants du quartier d'un nouveau signalement. Renvoie le nombre de citoyens prévenus."""
    q = s.quartier
    if not q:
        return 0
    urgent = s.priorite == "urgente"
    now = timezone.now()
    url = reverse("infrastructures:detail", args=[s.pk])
    groupe = f"quartier:{q.pk}"
    prevenus = 0
    habitants = Habitant.objects.filter(quartiers=q, user__is_active=True, user__is_staff=False).exclude(user_id=s.user_id).select_related("user")
    for h in habitants:
        if h.urgences_seulement and not urgent:
            continue
        if h.categories and s.categorie not in h.categories:
            continue
        recente = None
        if not urgent:
            recente = Notification.objects.filter(user=h.user, type="signalement", groupe=groupe, lu=False, created_at__gte=now - REGROUPEMENT).first()
        if recente:
            recente.nombre += 1
            recente.titre = f"{recente.nombre} nouveaux signalements à {q.nom}"
            recente.message = f"Dernier : {s.titre}"
            recente.url = reverse("infrastructures:list")
            recente.icone = "plusieurs"
            recente.created_at = now
            recente.silencieuse = _silencieuse(h, urgent)
            recente.save()
        else:
            Notification.objects.create(
                user=h.user,
                type="signalement",
                titre=(f"Urgent à {q.nom} : {s.titre}" if urgent else f"Nouveau à {q.nom} : {s.titre}")[:160],
                message=(f"{s.get_categorie_display()} · {s.adresse}" if s.adresse else s.get_categorie_display())[:300],
                url=url,
                icone=s.categorie,
                groupe="" if urgent else groupe,
                silencieuse=_silencieuse(h, urgent),
            )
        prevenus += 1
    return prevenus


def suivi_signalement(s, statut_avant, acteur, commentaire=""):
    """Prévient l'auteur quand son signalement avance, et ceux qui l'ont soutenu quand il est résolu."""
    url = reverse("infrastructures:detail", args=[s.pk])
    change = s.statut != statut_avant
    notifs = []
    if (change or commentaire) and s.user_id != acteur.pk:
        if change and s.statut == "resolu":
            titre, message = f"Réparé : {s.titre}", commentaire or "Merci pour votre signalement !"
        elif change and s.statut == "en_cours":
            titre, message = f"Pris en charge : {s.titre}", commentaire or (f"{s.equipe.nom} s'en occupe." if s.equipe else "Une équipe s'en occupe.")
        elif change:
            titre, message = f"{s.get_statut_display()} : {s.titre}", commentaire
        else:
            titre, message = f"Nouveau message sur : {s.titre}", commentaire
        h = Habitant.objects.filter(user_id=s.user_id).first()
        notifs.append(Notification(user_id=s.user_id, type="statut", titre=titre[:160], message=message[:300], url=url, icone=s.categorie, silencieuse=_silencieuse(h, False)))
    if change and s.statut == "resolu":
        prefs = {h.user_id: h for h in Habitant.objects.filter(user__in=s.soutiens.all())}
        for u in s.soutiens.exclude(pk__in=[s.user_id, acteur.pk]):
            notifs.append(
                Notification(user=u, type="soutien", titre=f"Réparé : {s.titre}"[:160], message="Le problème que vous avez soutenu est résolu. Merci !", url=url, icone=s.categorie, silencieuse=_silencieuse(prefs.get(u.pk), False))
            )
    Notification.objects.bulk_create(notifs)
    return len(notifs)


def envoyer_annonce(annonce):
    """Message de la ville : aux habitants du quartier, ou à tous les citoyens si aucun quartier."""
    if annonce.quartier:
        habitants = Habitant.objects.filter(quartiers=annonce.quartier, user__is_active=True, user__is_staff=False)
        destinataires = [(h.user_id, h) for h in habitants]
    else:
        prefs = {h.user_id: h for h in Habitant.objects.all()}
        destinataires = [(uid, prefs.get(uid)) for uid in get_user_model().objects.filter(is_active=True, is_staff=False).values_list("pk", flat=True)]
    titre = f"{annonce.quartier.nom} · {annonce.titre}" if annonce.quartier else annonce.titre
    Notification.objects.bulk_create(
        Notification(user_id=uid, type="annonce", titre=titre[:160], message=annonce.message[:300], url=reverse("notifications"), icone="annonce", silencieuse=_silencieuse(h, False)) for uid, h in destinataires
    )
    annonce.destinataires = len(destinataires)
    annonce.save(update_fields=["destinataires"])
    return annonce.destinataires
