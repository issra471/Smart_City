"""Quartiers et notifications : accueil « Où habitez-vous ? », cloche, préférences, et gestion par l'administration."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from accounts.admin_views import StaffRequiredMixin
from infrastructures.models import Signalement
from .inertia_utils import InertiaMixin, display_name, iso
from .models import Annonce, Habitant, Notification, Quartier
from .notifications import envoyer_annonce, notification_payload
from .salons import publier_annonce


def _staff(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def _suivant(value, defaut):
    return value if value and value.startswith("/") and not value.startswith("//") else defaut


def quartiers_payload():
    qs = Quartier.objects.annotate(
        ouverts=Count("signalements", filter=~Q(signalements__statut="resolu"), distinct=True),
        suiveurs=Count("habitants", distinct=True),
    )
    return [{"id": q.pk, "name": q.nom, "lat": q.latitude, "lng": q.longitude, "radius": q.rayon, "open": q.ouverts, "followers": q.suiveurs} for q in qs]


def _ids(texte, valides, maxi=None):
    ids = [int(x) for x in texte.split(",") if x.strip().isdigit() and int(x) in valides]
    ids = list(dict.fromkeys(ids))
    return ids[:maxi] if maxi else ids


# ------------------------------------------------------------------ Citoyens


class Bienvenue(LoginRequiredMixin, InertiaMixin, TemplateView):
    """Premier lancement : le citoyen choisit son quartier (frontend/pages/Bienvenue.jsx)."""

    component = "Bienvenue"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)

    def get_props(self, context):
        h = Habitant.de(self.request.user)
        return {
            "quartiers": quartiers_payload(),
            "selected": list(h.quartiers.values_list("pk", flat=True)),
            "max": Habitant.MAX_QUARTIERS,
            "next": _suivant(self.request.GET.get("next"), reverse("dashboard")),
        }

    def post(self, request, *args, **kwargs):
        h = Habitant.de(request.user)
        valides = set(Quartier.objects.values_list("pk", flat=True))
        ids = [] if request.POST.get("plus_tard") else _ids(request.POST.get("quartiers", ""), valides, Habitant.MAX_QUARTIERS)
        h.quartiers.set(ids)
        h.accueil_fait = True
        h.save()
        request.session["accueil_ok"] = True
        if ids:
            noms = ", ".join(Quartier.objects.filter(pk__in=ids).values_list("nom", flat=True))
            messages.success(request, f"C'est noté ! Vous serez prévenu des signalements à {noms}.")
        return redirect(_suivant(request.POST.get("next"), reverse("dashboard")))


class Preferences(LoginRequiredMixin, InertiaMixin, TemplateView):
    """Mes quartiers et mes réglages de notifications (frontend/pages/Notifications/Preferences.jsx)."""

    component = "Notifications/Preferences"

    def get_props(self, context):
        h = Habitant.de(self.request.user)
        return {
            "quartiers": quartiers_payload(),
            "selected": list(h.quartiers.values_list("pk", flat=True)),
            "max": Habitant.MAX_QUARTIERS,
            "categories": [{"value": v, "label": label} for v, label in Signalement.CATEGORIES],
            "selected_categories": h.categories,
            "urgent_only": h.urgences_seulement,
            "quiet_night": h.nuit_calme,
            "list_url": reverse("notifications"),
        }

    def post(self, request, *args, **kwargs):
        h = Habitant.de(request.user)
        valides = set(Quartier.objects.values_list("pk", flat=True))
        h.quartiers.set(_ids(request.POST.get("quartiers", ""), valides, Habitant.MAX_QUARTIERS))
        categories = dict(Signalement.CATEGORIES)
        h.categories = [c for c in request.POST.get("categories", "").split(",") if c in categories]
        h.urgences_seulement = request.POST.get("urgences") == "1"
        h.nuit_calme = request.POST.get("nuit") == "1"
        h.accueil_fait = True
        h.save()
        request.session["accueil_ok"] = True
        messages.success(request, "Préférences enregistrées.")
        return redirect("notifications_preferences")


class MesNotifications(LoginRequiredMixin, InertiaMixin, TemplateView):
    """Historique de la cloche (frontend/pages/Notifications/List.jsx)."""

    component = "Notifications/List"

    def get_props(self, context):
        user = self.request.user
        quartiers = list(Habitant.de(user).quartiers.values_list("nom", flat=True)) if not user.is_staff else []
        return {
            "notifications": [notification_payload(n) for n in user.notifications.all()[:100]],
            "unread": user.notifications.filter(lu=False).count(),
            "districts": quartiers,
            "actions": {"all_read": reverse("notifications_tout_lu"), "preferences": reverse("notifications_preferences")},
        }


@login_required
def etat(request):
    """Ce que la cloche affiche : nombre de non lues + les dernières. Interrogé régulièrement par la page."""
    user = request.user
    return JsonResponse({"unread": user.notifications.filter(lu=False).count(), "items": [notification_payload(n) for n in user.notifications.all()[:8]]})


@login_required
@require_POST
def lue(request, pk):
    Notification.objects.filter(pk=pk, user=request.user).update(lu=True)
    return JsonResponse({"unread": request.user.notifications.filter(lu=False).count()})


@login_required
@require_POST
def tout_lu(request):
    n = request.user.notifications.filter(lu=False).update(lu=True)
    if request.headers.get("X-Inertia"):
        if n:
            messages.success(request, "Tout est marqué comme lu.")
        return redirect("notifications")
    return JsonResponse({"unread": 0})


# ------------------------------------------------------------------ Administration


class AdminQuartiers(StaffRequiredMixin, InertiaMixin, TemplateView):
    """Quartiers de la ville et messages aux habitants (frontend/pages/Admin/Quartiers.jsx)."""

    component = "Admin/Quartiers"

    def get_props(self, context):
        return {
            "quartiers": [
                {**q, "edit_url": reverse("quartier_modifier", args=[q["id"]]), "delete_url": reverse("quartier_supprimer", args=[q["id"]])} for q in quartiers_payload()
            ],
            "annonces": [
                {
                    "id": a.pk,
                    "title": a.titre,
                    "message": a.message,
                    "district": a.quartier.nom if a.quartier else "Toute la ville",
                    "recipients": a.destinataires,
                    "author": display_name(a.auteur) if a.auteur else "—",
                    "date": iso(a.created_at),
                }
                for a in Annonce.objects.select_related("quartier", "auteur")[:10]
            ],
            "citizens": Habitant.objects.filter(user__is_staff=False).count(),
            "actions": {"create": reverse("quartier_creer"), "announce": reverse("annonce_envoyer")},
        }


@require_POST
@_staff
def quartier_enregistrer(request, pk=None):
    q = get_object_or_404(Quartier, pk=pk) if pk else Quartier()
    nom = request.POST.get("nom", "").strip()
    try:
        lat, lng, rayon = float(request.POST.get("lat")), float(request.POST.get("lng")), int(float(request.POST.get("rayon")))
    except (TypeError, ValueError):
        messages.error(request, "Placez le centre du quartier en cliquant sur la carte.")
        return redirect("admin_quartiers")
    if len(nom) < 2:
        messages.error(request, "Donnez un nom au quartier.")
    elif Quartier.objects.filter(nom__iexact=nom).exclude(pk=q.pk).exists():
        messages.error(request, f"Le quartier « {nom} » existe déjà.")
    elif not (300 <= rayon <= 6000):
        messages.error(request, "Le rayon doit être entre 300 m et 6 km.")
    else:
        q.nom, q.latitude, q.longitude, q.rayon = nom[:80], lat, lng, rayon
        q.save()
        Quartier.rattacher_signalements()
        messages.success(request, f"Quartier « {q.nom} » enregistré.")
    return redirect("admin_quartiers")


@require_POST
@_staff
def quartier_supprimer(request, pk):
    q = get_object_or_404(Quartier, pk=pk)
    nom = q.nom
    q.delete()
    Quartier.rattacher_signalements()
    messages.success(request, f"Quartier « {nom} » supprimé. Ses habitants ne le suivent plus.")
    return redirect("admin_quartiers")


@require_POST
@_staff
def annonce_envoyer(request):
    titre = request.POST.get("titre", "").strip()
    if len(titre) < 3:
        messages.error(request, "Écrivez le message (3 caractères minimum).")
        return redirect("admin_quartiers")
    quartier_id = request.POST.get("quartier", "")
    quartier = get_object_or_404(Quartier, pk=quartier_id) if quartier_id else None
    a = Annonce.objects.create(auteur=request.user, quartier=quartier, titre=titre[:120], message=request.POST.get("message", "").strip()[:300])
    n = envoyer_annonce(a)
    publier_annonce(a)
    cible = f"aux habitants de {quartier.nom}" if quartier else "à tous les citoyens"
    messages.success(request, f"Message envoyé {cible} ({n} personne{'s' if n > 1 else ''}).")
    return redirect("admin_quartiers")
