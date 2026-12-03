"""Salons de quartier : discussion entre voisins, signalements partagés, sondages, messages de la Mairie."""
from collections import Counter

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from .inertia_utils import iso
from .models import Habitant, LectureSalon, Message, Notification, Quartier, Sondage

STATUTS_PUBLIES = {"en_cours": "Pris en charge", "resolu": "Réparé"}


def nom_court(u):
    """« Sami B. » : le prénom et l'initiale du nom, jamais le nom complet."""
    if not u:
        return "Smart City"
    prenom, nom = u.first_name.strip(), u.last_name.strip()
    if prenom:
        return f"{prenom} {nom[0]}." if nom else prenom
    return u.get_username()


def peut_ecrire(user, quartier):
    """Les habitants qui suivent le quartier, et la Mairie."""
    return user.is_authenticated and (user.is_staff or Habitant.objects.filter(user=user, quartiers=quartier).exists())


def messages_qs():
    return Message.objects.select_related("auteur", "signalement", "sondage__auteur", "reponse_a__auteur", "reponse_a__signalement").prefetch_related(
        "signale_par", "signalement__soutiens", "sondage__choix", "sondage__votes"
    )


# ------------------------------------------------------------------ Sondages


def poll_payload(sd, user):
    """Un sondage pour l'écran. Les résultats sont cachés tant qu'on n'a pas voté (sauf créateur et Mairie)."""
    votes = list(sd.votes.all())
    total = len(votes)
    compte = Counter(v.choix_id for v in votes)
    mon_choix = next((v.choix_id for v in votes if v.user_id == user.pk), None)
    ouvert = sd.ouvert
    voir = mon_choix is not None or not ouvert or user.is_staff or sd.auteur_id == user.pk
    meilleur = max(compte.values(), default=0)
    return {
        "id": sd.pk,
        "question": sd.question,
        "author": "Mairie" if sd.officiel else nom_court(sd.auteur),
        "official": sd.officiel,
        "ends": iso(sd.fin),
        "closed_at": iso(sd.ferme_le),
        "open": ouvert,
        "deleted": sd.supprime,
        "total": total,
        "my_choice": mon_choix,
        "show_results": voir,
        "can_vote": ouvert and not user.is_staff,
        "can_close": ouvert and (user.is_staff or sd.auteur_id == user.pk),
        "can_delete": not sd.supprime and (user.is_staff or sd.auteur_id == user.pk),
        "options": [
            {
                "id": c.pk,
                "text": c.texte,
                "votes": compte[c.pk] if voir else None,
                "pct": round(compte[c.pk] * 100 / total) if voir and total else 0,
                "winner": not ouvert and total > 0 and compte[c.pk] == meilleur,
            }
            for c in sd.choix.all()
        ],
        "vote_url": reverse("sondage_voter", args=[sd.pk]),
        "close_url": reverse("sondage_fermer", args=[sd.pk]),
        "delete_url": reverse("sondage_supprimer", args=[sd.pk]),
    }


def resume_resultat(sd):
    votes = list(sd.votes.select_related("choix"))
    if not votes:
        return "Aucun vote"
    compte = Counter(v.choix.texte for v in votes)
    meilleur = max(compte.values())
    gagnants = [t for t, n in compte.items() if n == meilleur]
    pct = round(meilleur * 100 / len(votes))
    if len(gagnants) > 1:
        return f"Égalité : {' / '.join(gagnants)} ({pct} % chacun)"
    return f"{gagnants[0]} ({pct} %, {meilleur} vote{'s' if meilleur > 1 else ''} sur {len(votes)})"


def cloturer(sd):
    """Publie le résultat dans le salon et prévient les votants. Une seule fois, même si deux personnes ferment en même temps."""
    with transaction.atomic():
        if not Sondage.objects.filter(pk=sd.pk, resultat_publie=False, supprime=False).update(resultat_publie=True):
            return None
        sd.refresh_from_db()
        texte = resume_resultat(sd)
        msg = Message.objects.create(quartier=sd.quartier, type="resultat", sondage=sd, texte=texte[: Message.MAX])
        url = f"{reverse('salon', args=[sd.quartier_id])}?msg={msg.pk}"
        votants = set(sd.votes.values_list("user_id", flat=True))
        Notification.objects.bulk_create(
            Notification(user_id=uid, type="sondage", titre=f"Résultat : {sd.question}"[:160], message=f"🏆 {texte}"[:300], url=url, icone="sondage") for uid in votants
        )
    return msg


def clore_expires(quartiers):
    """Les sondages arrivés à leur date de fin se ferment au premier passage (pas besoin de tâche planifiée)."""
    for sd in Sondage.objects.filter(quartier__in=quartiers, supprime=False, resultat_publie=False, fin__lte=timezone.now()):
        cloturer(sd)


def _carte(s, user):
    soutiens = {u.pk for u in s.soutiens.all()}
    return {
        "id": s.pk,
        "title": s.titre,
        "category": s.categorie,
        "category_label": s.get_categorie_display(),
        "status": s.statut,
        "status_label": s.get_statut_display(),
        "address": s.adresse,
        "url": reverse("infrastructures:detail", args=[s.pk]),
        "supports": len(soutiens),
        "supported": user.pk in soutiens,
        "can_support": not user.is_staff and s.user_id != user.pk and s.statut != "resolu",
        "support_url": reverse("salon_soutenir", args=[s.pk]),
    }


def _auteur(m):
    return "Mairie" if m.officiel else nom_court(m.auteur)


def message_payload(m, user):
    rep = m.reponse_a
    signaleurs = {u.pk for u in m.signale_par.all()}
    return {
        "id": m.pk,
        "type": m.type,
        "text": "" if m.supprime else m.texte,
        "deleted": m.supprime,
        "author": _auteur(m),
        "mine": m.auteur_id == user.pk,
        "official": m.officiel,
        "date": iso(m.created_at),
        "reply_to": (
            {
                "id": rep.pk,
                "author": _auteur(rep),
                "text": "Message supprimé" if rep.supprime else (rep.signalement.titre if rep.type in ("signalement", "statut") and rep.signalement else rep.texte)[:120],
                "is_report": rep.type in ("signalement", "statut"),
                "is_poll": rep.type in ("sondage", "resultat"),
            }
            if rep
            else None
        ),
        "report": _carte(m.signalement, user) if m.signalement_id and m.type in ("signalement", "statut") else None,
        "poll": poll_payload(m.sondage, user) if m.sondage_id else None,
        "reports": len(signaleurs) if user.is_staff else 0,
        "reported_by_me": user.pk in signaleurs,
        "can_delete": not m.supprime and m.type == "texte" and (user.is_staff or m.auteur_id == user.pk),
        "can_report": not m.supprime and m.type == "texte" and not user.is_staff and m.auteur_id != user.pk,
        "delete_url": reverse("salon_supprimer", args=[m.pk]),
        "report_url": reverse("salon_signaler", args=[m.pk]),
    }


def partager(s, user):
    """Partage un signalement dans le salon de son quartier. Renvoie (message, créé ?) : pas de doublon."""
    existant = Message.objects.filter(quartier=s.quartier, type="signalement", signalement=s).first()
    if existant:
        return existant, False
    return Message.objects.create(quartier=s.quartier, auteur=user, type="signalement", signalement=s, officiel=user.is_staff), True


def publier_statut(s, statut_avant):
    """Un signalement partagé avance : carte « Pris en charge » / « Réparé » dans les salons où il a été partagé."""
    if s.statut == statut_avant or s.statut not in STATUTS_PUBLIES:
        return
    quartiers = set(Message.objects.filter(signalement=s, type="signalement").values_list("quartier_id", flat=True))
    Message.objects.bulk_create(Message(quartier_id=q, type="statut", signalement=s, texte=STATUTS_PUBLIES[s.statut]) for q in quartiers)


def publier_annonce(annonce):
    """Le message de la Mairie apparaît aussi dans le salon (ou dans tous les salons)."""
    texte = annonce.titre + (f"\n{annonce.message}" if annonce.message else "")
    quartiers = [annonce.quartier] if annonce.quartier else list(Quartier.objects.all())
    Message.objects.bulk_create(Message(quartier=q, auteur=annonce.auteur, type="texte", texte=texte[: Message.MAX], officiel=True) for q in quartiers)


def marquer_lu(user, quartier, dernier):
    if dernier:
        lecture, _ = LectureSalon.objects.get_or_create(user=user, quartier=quartier)
        if dernier > lecture.dernier_lu:
            lecture.dernier_lu = dernier
            lecture.save(update_fields=["dernier_lu"])


def non_lus(user, quartiers):
    """{id du quartier : nombre de messages des autres pas encore lus}."""
    lus = dict(LectureSalon.objects.filter(user=user, quartier__in=quartiers).values_list("quartier_id", "dernier_lu"))
    return {q.pk: Message.objects.filter(quartier=q, pk__gt=lus.get(q.pk, 0), supprime=False).exclude(auteur=user).count() for q in quartiers}


def total_non_lus(user):
    if not user.is_authenticated or user.is_staff:
        return 0
    h = Habitant.objects.filter(user=user).first()
    return sum(non_lus(user, list(h.quartiers.all())).values()) if h else 0
