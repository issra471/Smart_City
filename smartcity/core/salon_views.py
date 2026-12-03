"""Salons de quartier : pages et actions (les messages arrivent en JSON, la page les interroge toutes les 3 secondes)."""
from datetime import timedelta

from django.contrib import messages as flash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from infrastructures.models import Signalement
from .inertia_utils import InertiaMixin, iso
from .models import Choix, Habitant, Message, Quartier, Sondage, Vote
from .salons import clore_expires, cloturer, marquer_lu, message_payload, messages_qs, nom_court, non_lus, peut_ecrire, poll_payload

PAGE = 60  # messages chargés à l'ouverture du salon
PAUSE = timedelta(seconds=3)  # anti-spam : un message toutes les 3 secondes


def apercu(m):
    """Dernier message d'un salon, en une ligne."""
    if m.type == "texte":
        return m.texte
    if m.type == "sondage":
        return f"📊 {m.texte}"
    if m.type == "resultat":
        return f"🏆 {m.texte}"
    titre = m.signalement.titre if m.signalement else ""
    return f"{'📍' if m.type == 'signalement' else '✅'} {titre}"


def _quartier_accessible(request, pk):
    q = get_object_or_404(Quartier, pk=pk)
    return q if peut_ecrire(request.user, q) else None


class SalonList(LoginRequiredMixin, InertiaMixin, TemplateView):
    """Mes salons de quartier (frontend/pages/Salon/List.jsx). La Mairie voit tous les salons."""

    component = "Salon/List"

    def get_props(self, context):
        user = self.request.user
        if user.is_staff:
            quartiers = list(Quartier.objects.all())
        else:
            h = Habitant.objects.filter(user=user).first()
            quartiers = list(h.quartiers.all()) if h else []
        clore_expires(quartiers)
        unread = non_lus(user, quartiers) if not user.is_staff else {}
        membres = dict(Quartier.objects.filter(pk__in=[q.pk for q in quartiers]).annotate(n=Count("habitants")).values_list("pk", "n"))
        signales = {}
        if user.is_staff:
            flagged = Message.objects.filter(quartier__in=quartiers, supprime=False, signale_par__isnull=False).values("quartier").annotate(c=Count("pk", distinct=True))
            signales = {r["quartier"]: r["c"] for r in flagged}
        rows = []
        for q in quartiers:
            last = Message.objects.filter(quartier=q, supprime=False).select_related("auteur", "signalement").order_by("-pk").first()
            rows.append(
                {
                    "id": q.pk,
                    "name": q.nom,
                    "members": membres.get(q.pk, 0),
                    "unread": unread.get(q.pk, 0),
                    "flagged": signales.get(q.pk, 0),
                    "url": reverse("salon", args=[q.pk]),
                    "last": (
                        {
                            "author": "Mairie" if last.officiel else nom_court(last.auteur) if last.auteur else "Smart City",
                            "text": apercu(last),
                            "date": iso(last.created_at),
                        }
                        if last
                        else None
                    ),
                }
            )
        rows.sort(key=lambda r: r["last"]["date"] if r["last"] else "", reverse=True)
        return {"salons": rows, "staff": user.is_staff, "preferences_url": reverse("notifications_preferences")}


class SalonShow(LoginRequiredMixin, InertiaMixin, TemplateView):
    """Le salon d'un quartier (frontend/pages/Salon/Show.jsx)."""

    component = "Salon/Show"

    def get(self, request, *args, **kwargs):
        self.quartier = _quartier_accessible(request, kwargs["pk"])
        if not self.quartier:
            q = get_object_or_404(Quartier, pk=kwargs["pk"])
            flash.info(request, f"Suivez « {q.nom} » pour rejoindre la discussion de ses habitants.")
            return redirect("notifications_preferences")
        return super().get(request, *args, **kwargs)

    def get_props(self, context):
        user, q = self.request.user, self.quartier
        clore_expires([q])
        rows = list(messages_qs().filter(quartier=q).order_by("-pk")[:PAGE])[::-1]
        if not user.is_staff:
            marquer_lu(user, q, rows[-1].pk if rows else 0)
        cible = self.request.GET.get("msg", "")
        return {
            "district": {"id": q.pk, "name": q.nom, "members": q.habitants.count()},
            "messages": [message_payload(m, user) for m in rows],
            "highlight": int(cible) if cible.isdigit() else None,
            "max_length": Message.MAX,
            "official": user.is_staff,
            "poll_durations": [{"value": v, "label": label} for v, label in Sondage.DUREES],
            "urls": {
                "poll": reverse("salon_messages", args=[q.pk]),
                "send": reverse("salon_envoyer", args=[q.pk]),
                "create_poll": reverse("salon_sondage", args=[q.pk]),
                "list": reverse("salons"),
            },
        }


@login_required
def salon_messages(request, pk):
    """Nouveaux messages depuis `apres`, et messages supprimés depuis `depuis` (pour les retirer de l'écran)."""
    q = _quartier_accessible(request, pk)
    if not q:
        return JsonResponse({"error": "Accès réservé aux habitants du quartier."}, status=403)
    apres = int(request.GET.get("apres", "0") or 0)
    depuis = int(request.GET.get("depuis", "0") or 0)
    clore_expires([q])
    nouveaux = list(messages_qs().filter(quartier=q, pk__gt=apres)[:100])
    if nouveaux and not request.user.is_staff:
        marquer_lu(request.user, q, nouveaux[-1].pk)
    supprimes = list(Message.objects.filter(quartier=q, supprime=True, pk__gte=depuis, pk__lte=apres).values_list("pk", flat=True)) if depuis else []
    # Sondages affichés à l'écran : leurs barres bougent quand les voisins votent.
    sondages = Sondage.objects.filter(quartier=q, messages__pk__gte=depuis, messages__pk__lte=apres).distinct().select_related("auteur").prefetch_related("choix", "votes") if depuis else []
    return JsonResponse({"messages": [message_payload(m, request.user) for m in nouveaux], "deleted": supprimes, "polls": [poll_payload(sd, request.user) for sd in sondages]})


@login_required
@require_POST
def salon_envoyer(request, pk):
    q = _quartier_accessible(request, pk)
    if not q:
        return JsonResponse({"error": "Suivez ce quartier pour écrire à ses habitants."}, status=403)
    texte = request.POST.get("texte", "").strip()
    if not texte:
        return JsonResponse({"error": "Le message est vide."}, status=400)
    if len(texte) > Message.MAX:
        return JsonResponse({"error": f"{Message.MAX} caractères maximum."}, status=400)
    if Message.objects.filter(auteur=request.user, created_at__gte=timezone.now() - PAUSE).exists():
        return JsonResponse({"error": "Doucement : un message toutes les 3 secondes."}, status=429)
    reponse = request.POST.get("reponse_a", "")
    reponse = Message.objects.filter(pk=reponse, quartier=q).first() if reponse.isdigit() else None
    m = Message.objects.create(quartier=q, auteur=request.user, texte=texte, reponse_a=reponse, officiel=request.user.is_staff)
    return JsonResponse({"message": message_payload(messages_qs().get(pk=m.pk), request.user)})


@login_required
@require_POST
def salon_supprimer(request, pk):
    m = get_object_or_404(Message, pk=pk, type="texte")
    if not (request.user.is_staff or m.auteur_id == request.user.pk):
        return JsonResponse({"error": "Vous ne pouvez supprimer que vos messages."}, status=403)
    m.supprime = True
    m.save(update_fields=["supprime"])
    return JsonResponse({"ok": True})


@login_required
@require_POST
def salon_signaler(request, pk):
    """Un voisin signale un message déplacé ; la Mairie le voit et peut le supprimer."""
    m = get_object_or_404(Message, pk=pk, type="texte")
    if request.user.is_staff or m.auteur_id == request.user.pk or not peut_ecrire(request.user, m.quartier):
        return JsonResponse({"error": "Action impossible."}, status=403)
    m.signale_par.add(request.user)
    return JsonResponse({"ok": True})


MAX_SONDAGES_OUVERTS = 2  # par voisin et par quartier


@login_required
@require_POST
def salon_sondage(request, pk):
    """Publier un sondage dans le salon du quartier."""
    q = _quartier_accessible(request, pk)
    if not q:
        return JsonResponse({"error": "Suivez ce quartier pour y publier un sondage."}, status=403)
    user, now = request.user, timezone.now()
    question = request.POST.get("question", "").strip()
    choix, vus = [], set()
    for c in request.POST.getlist("choix"):
        c = c.strip()[:80]
        if c and c.lower() not in vus:
            vus.add(c.lower())
            choix.append(c)
    duree = request.POST.get("duree", "")
    if len(question) < 5:
        return JsonResponse({"error": "Écrivez la question (5 caractères minimum)."}, status=400)
    if not Sondage.MIN_CHOIX <= len(choix) <= Sondage.MAX_CHOIX:
        return JsonResponse({"error": f"Proposez entre {Sondage.MIN_CHOIX} et {Sondage.MAX_CHOIX} choix différents."}, status=400)
    if not duree.isdigit() or int(duree) not in dict(Sondage.DUREES):
        return JsonResponse({"error": "Choisissez la durée du sondage."}, status=400)
    if not user.is_staff and Sondage.objects.filter(quartier=q, auteur=user, supprime=False, ferme_le=None, fin__gt=now).count() >= MAX_SONDAGES_OUVERTS:
        return JsonResponse({"error": f"Vous avez déjà {MAX_SONDAGES_OUVERTS} sondages en cours ici. Attendez qu'ils se terminent."}, status=429)
    sd = Sondage.objects.create(quartier=q, auteur=user, question=question[:150], officiel=user.is_staff, fin=now + timedelta(days=int(duree)))
    Choix.objects.bulk_create(Choix(sondage=sd, texte=t, ordre=i) for i, t in enumerate(choix))
    m = Message.objects.create(quartier=q, auteur=user, type="sondage", sondage=sd, texte=sd.question, officiel=user.is_staff)
    return JsonResponse({"message": message_payload(messages_qs().get(pk=m.pk), user)})


def _sondage(pk):
    return get_object_or_404(Sondage.objects.select_related("quartier", "auteur").prefetch_related("choix", "votes"), pk=pk)


@login_required
@require_POST
def sondage_voter(request, pk):
    """Voter, ou changer son vote tant que le sondage est ouvert."""
    sd = _sondage(pk)
    if request.user.is_staff:
        return JsonResponse({"error": "La Mairie consulte les habitants : elle ne vote pas."}, status=403)
    if not peut_ecrire(request.user, sd.quartier):
        return JsonResponse({"error": "Réservé aux habitants du quartier."}, status=403)
    if not sd.ouvert:
        return JsonResponse({"error": "Ce sondage est terminé."}, status=400)
    choix = sd.choix.filter(pk=request.POST.get("choix") or 0).first()
    if not choix:
        return JsonResponse({"error": "Choix introuvable."}, status=400)
    Vote.objects.update_or_create(sondage=sd, user=request.user, defaults={"choix": choix})
    return JsonResponse({"poll": poll_payload(_sondage(pk), request.user)})


@login_required
@require_POST
def sondage_fermer(request, pk):
    """Le créateur ou la Mairie ferme le sondage avant la date de fin : le résultat est publié."""
    sd = _sondage(pk)
    if not (request.user.is_staff or sd.auteur_id == request.user.pk):
        return JsonResponse({"error": "Seul le créateur du sondage ou la Mairie peut le fermer."}, status=403)
    if sd.ouvert:
        sd.ferme_le = timezone.now()
        sd.save(update_fields=["ferme_le"])
        cloturer(sd)
    return JsonResponse({"poll": poll_payload(_sondage(pk), request.user)})


@login_required
@require_POST
def sondage_supprimer(request, pk):
    sd = _sondage(pk)
    if not (request.user.is_staff or sd.auteur_id == request.user.pk):
        return JsonResponse({"error": "Seul le créateur du sondage ou la Mairie peut le supprimer."}, status=403)
    sd.supprime = True
    sd.save(update_fields=["supprime"])
    Message.objects.filter(sondage=sd).update(supprime=True)
    return JsonResponse({"ok": True})


@login_required
@require_POST
def salon_soutenir(request, pk):
    """« Moi aussi » depuis la carte d'un signalement dans le salon."""
    s = get_object_or_404(Signalement, pk=pk)
    if request.user.is_staff or s.user_id == request.user.pk or s.statut == "resolu":
        return JsonResponse({"error": "Action impossible."}, status=403)
    if s.soutiens.filter(pk=request.user.pk).exists():
        s.soutiens.remove(request.user)
    else:
        s.soutiens.add(request.user)
    return JsonResponse({"supports": s.soutiens.count(), "supported": s.soutiens.filter(pk=request.user.pk).exists()})
