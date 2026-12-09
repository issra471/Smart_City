"""Notifications email (Gmail SMTP configuré dans config/settings.py) et internes pour les événements."""
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.urls import reverse
from django.utils import timezone

from core.models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()


def _event_url(evenement, request=None):
    path = reverse("evenements:detail", args=[evenement.pk])
    return request.build_absolute_uri(path) if request else path


def _fmt_dt(dt):
    if not dt:
        return ""
    if timezone.is_aware(dt):
        dt = timezone.localtime(dt)
    return dt.strftime("%d/%m/%Y à %H:%M")


def _safe_send(subject, body, recipients):
    """Envoie un email via la configuration Django existante sans jamais bloquer l'action métier."""
    clean = [e.strip() for e in recipients if e and "@" in e]
    if not clean:
        return 0
    sent = 0
    for addr in clean:
        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[addr],
                fail_silently=False,
            )
            sent += 1
        except Exception:
            logger.exception("Échec d'envoi email événement à %s", addr)
    return sent


def notifier_creation_admin_publie(evenement, request=None):
    """Scénario A : un admin publie directement un événement -> email à tous les utilisateurs avec email valide."""
    if evenement.statut_moderation != "published":
        return 0
    url = _event_url(evenement, request)
    emails = list(
        User.objects.filter(is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )
    subject = f"[Smart City] Nouvel événement : {evenement.titre}"
    body = (
        f"Bonjour,\n\n"
        f"Un nouvel événement vient d'être publié sur Smart City :\n\n"
        f"Titre : {evenement.titre}\n"
        f"Date : {_fmt_dt(evenement.date_effective)}\n"
        f"Lieu : {evenement.lieu}\n"
        f"Description : {evenement.description}\n\n"
        f"Consulter l'événement : {url}\n"
    )
    return _safe_send(subject, body, emails)


def notifier_admin_proposition_citoyen(evenement, request=None):
    """Scénario B : un citoyen propose un événement -> notifier les administrateurs."""
    url = request.build_absolute_uri(reverse("evenements:admin")) if request else reverse("evenements:admin")
    emails = list(
        User.objects.filter(is_staff=True, is_active=True)
        .exclude(email="")
        .values_list("email", flat=True)
    )
    subject = f"[Smart City] Nouvelle proposition d'événement : {evenement.titre}"
    body = (
        f"Bonjour,\n\n"
        f"Un citoyen a proposé un nouvel événement en attente de validation :\n\n"
        f"Titre : {evenement.titre}\n"
        f"Date : {_fmt_dt(evenement.date)}\n"
        f"Lieu : {evenement.lieu}\n\n"
        f"Modérer dans le tableau d'administration : {url}\n"
    )
    return _safe_send(subject, body, emails)


def notifier_validation_evenement(evenement, request=None):
    """Scénario C : validation (approbation ou refus) -> notifier le citoyen organisateur."""
    org = evenement.organisateur
    url = _event_url(evenement, request)
    rel_url = reverse("evenements:detail", args=[evenement.pk])

    if evenement.statut_moderation == "published":
        titre_notif = f"Événement approuvé : {evenement.titre}"
        msg_notif = "Votre proposition d'événement a été publiée par l'administration."
        subject = f"[Smart City] Votre événement « {evenement.titre} » est publié !"
        body = (
            f"Bonjour,\n\n"
            f"Bonne nouvelle ! Votre événement « {evenement.titre} » prévu le {_fmt_dt(evenement.date_effective)} "
            f"à {evenement.lieu} a été approuvé et publié.\n\n"
            f"Voir l'événement : {url}\n"
        )
    else:
        titre_notif = f"Événement refusé : {evenement.titre}"
        msg_notif = f"Motif : {evenement.motif_refus}" if evenement.motif_refus else "Votre proposition n'a pas été retenue."
        subject = f"[Smart City] Proposition refusée : {evenement.titre}"
        body = (
            f"Bonjour,\n\n"
            f"Votre proposition d'événement « {evenement.titre} » n'a pas été approuvée.\n"
            f"Motif du refus : {evenement.motif_refus or 'Non précisé'}\n\n"
            f"Détails : {url}\n"
        )

    Notification.objects.create(
        user=org,
        type="annonce",
        titre=titre_notif[:160],
        message=msg_notif[:300],
        url=rel_url,
        icone="evenement",
    )
    if org.email:
        _safe_send(subject, body, [org.email])


def notifier_report_meteo(evenement, request=None):
    """Scénario D : report météo -> email et notification aux participants inscrits avec la nouvelle date."""
    url = _event_url(evenement, request)
    rel_url = reverse("evenements:detail", args=[evenement.pk])
    nouvelle_date = _fmt_dt(evenement.date_repli or evenement.date)
    participants = list(evenement.participants.filter(is_active=True))

    emails = []
    for p in participants:
        Notification.objects.create(
            user=p,
            type="annonce",
            titre=f"Report météo : {evenement.titre}"[:160],
            message=f"Reporté pour cause de pluie. Nouvelle date : {nouvelle_date}"[:300],
            url=rel_url,
            icone="evenement",
        )
        if p.email:
            emails.append(p.email)

    subject = f"[Smart City] Report météo : {evenement.titre}"
    body = (
        f"Bonjour,\n\n"
        f"L'événement « {evenement.titre} » ({evenement.lieu}) est reporté pour cause de météo.\n"
        f"Nouvelle date retenue : {nouvelle_date}\n\n"
        f"Consulter l'événement : {url}\n"
    )
    return _safe_send(subject, body, emails)


def notifier_place_liberee_attente(evenement, user, request=None):
    """Scénario E : une place se libère -> notification interne et email au citoyen promu."""
    url = _event_url(evenement, request)
    rel_url = reverse("evenements:detail", args=[evenement.pk])

    Notification.objects.create(
        user=user,
        type="annonce",
        titre=f"Place disponible : {evenement.titre}"[:160],
        message=f"Une place s'est libérée ! Votre inscription est confirmée pour le {_fmt_dt(evenement.date_effective)}."[:300],
        url=rel_url,
        icone="evenement",
    )
    if user.email:
        subject = f"[Smart City] Une place s'est libérée pour « {evenement.titre} »"
        body = (
            f"Bonjour,\n\n"
            f"Une place s'est libérée pour l'événement « {evenement.titre} » ({_fmt_dt(evenement.date_effective)} à {evenement.lieu}).\n"
            f"Vous étiez en tête de la liste d'attente : votre participation est désormais confirmée !\n\n"
            f"Consulter l'événement : {url}\n"
        )
        _safe_send(subject, body, [user.email])
