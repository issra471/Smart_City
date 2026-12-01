"""Espace d'administration du site (frontend/pages/Admin/*). Réservé au staff."""
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import UserPassesTestMixin
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView, UpdateView

from accounts.models import UserProfile
from animaux.models import Observation
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso
from evenements.models import Evenement
from infrastructures.models import Signalement
from marketplace.models import Produit
from mobilite.models import Reservation, Station


class StaffRequiredMixin(UserPassesTestMixin):
    login_url = "accounts:login"

    def test_func(self):
        return self.request.user.is_staff


def account_payload(u):
    profile, _ = UserProfile.objects.get_or_create(user=u)
    banned = profile.is_currently_banned()
    return {
        "id": u.pk,
        "username": u.get_username(),
        "name": display_name(u),
        "email": u.email,
        "is_active": u.is_active,
        "is_staff": u.is_staff,
        "is_superuser": u.is_superuser,
        "is_banned": banned,
        "ban_permanent": profile.ban_permanent if banned else False,
        "banned_until": iso(profile.banned_until) if banned else None,
        "ban_reason": profile.ban_reason if banned else "",
        "banned_at": iso(profile.banned_at) if banned else None,
        "connections_count": u.connection_logs.count(),
        "date_joined": iso(u.date_joined),
        "last_login": iso(u.last_login),
        "detail_url": reverse("accounts:admin_user_detail", args=[u.pk]),
        "edit_url": reverse("accounts:admin_user_edit", args=[u.pk]),
        "ban_url": reverse("accounts:admin_user_ban", args=[u.pk]),
    }


class AdminDashboardView(StaffRequiredMixin, InertiaMixin, TemplateView):
    component = "Admin/Dashboard"

    def get_props(self, context):
        users = get_user_model().objects
        return {
            "stats": {
                "users": users.count(),
                "active_users": users.filter(is_active=True).count(),
                "reports": Signalement.objects.count(),
                "open_reports": Signalement.objects.exclude(statut="resolu").count(),
                "events": Evenement.objects.count(),
                "stations": Station.objects.count(),
                "reservations": Reservation.objects.count(),
                "observations": Observation.objects.count(),
                "products": Produit.objects.count(),
            },
            "report_status": [
                {"key": key, "label": label, "count": Signalement.objects.filter(statut=key).count()}
                for key, label in Signalement.STATUTS
            ],
            "recent_users": [account_payload(u) for u in users.order_by("-date_joined")[:5]],
        }


USER_SORTS = {
    "name_asc": ("first_name", "last_name", "username"),
    "name_desc": ("-first_name", "-last_name", "-username"),
    "email_asc": ("email", "username"),
    "email_desc": ("-email", "username"),
    "date_desc": ("-date_joined",),
    "date_asc": ("date_joined",),
    "last_login_desc": ("-last_login", "username"),
}


class AdminUserListView(StaffRequiredMixin, InertiaMixin, ListView):
    model = get_user_model()
    component = "Admin/Users"
    paginate_by = 20

    def get_queryset(self):
        sort_key = self.request.GET.get("sort", "name_asc")
        if sort_key not in USER_SORTS:
            sort_key = "name_asc"
        queryset = super().get_queryset().select_related("profile").order_by(*USER_SORTS[sort_key])
        query = self.request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(email__icontains=query)
            )
        return queryset

    def get_props(self, context):
        page = context["page_obj"]
        sort_key = self.request.GET.get("sort", "name_asc")
        if sort_key not in USER_SORTS:
            sort_key = "name_asc"
        return {
            "users": [account_payload(u) for u in page.object_list],
            "query": self.request.GET.get("q", ""),
            "sort": sort_key,
            "page": {"number": page.number, "pages": page.paginator.num_pages, "count": page.paginator.count},
        }


class AdminUserDetailView(StaffRequiredMixin, InertiaMixin, DetailView):
    model = get_user_model()
    component = "Admin/UserDetail"

    def get_props(self, context):
        u = self.object
        return {
            "account": account_payload(u),
            "activity": {
                "reservations": Reservation.objects.filter(user=u).count(),
                "reports": Signalement.objects.filter(user=u).count(),
                "observations": Observation.objects.filter(user=u).count(),
                "events": Evenement.objects.filter(organisateur=u).count(),
                "products": Produit.objects.filter(vendeur=u).count(),
            },
            "connections": [
                {
                    "id": c.pk,
                    "logged_in_at": iso(c.logged_in_at),
                    "ip_address": c.ip_address or "—",
                    "user_agent": c.user_agent or "—",
                }
                for c in u.connection_logs.all()[:50]
            ],
        }


class AdminUserBanView(StaffRequiredMixin, View):
    """Bannit (définitivement ou temporairement) ou débannit un utilisateur."""

    def post(self, request, pk):
        target = get_object_or_404(get_user_model(), pk=pk)
        next_url = request.POST.get("next") or reverse("accounts:admin_user_detail", args=[pk])

        if target.pk == request.user.pk:
            messages.error(request, "Vous ne pouvez pas bannir votre propre compte.")
            return redirect(next_url)

        if target.is_superuser and not request.user.is_superuser:
            messages.error(request, "Seul un super-administrateur peut bannir ce compte.")
            return redirect(next_url)

        profile, _ = UserProfile.objects.get_or_create(user=target)
        action = request.POST.get("action", "ban")

        if action == "unban":
            profile.is_banned = False
            profile.ban_permanent = False
            profile.banned_until = None
            profile.ban_reason = ""
            profile.banned_at = None
            profile.save()
            messages.success(request, f"Le compte @{target.get_username()} a été débanni.")
            return redirect(next_url)

        ban_type = request.POST.get("ban_type", "partial")
        reason = (request.POST.get("reason") or "").strip()[:255]

        if ban_type == "permanent":
            profile.is_banned = True
            profile.ban_permanent = True
            profile.banned_until = None
            profile.ban_reason = reason
            profile.banned_at = timezone.now()
            profile.save()
            messages.success(request, f"Le compte @{target.get_username()} a été banni définitivement.")
            return redirect(next_url)

        raw_until = (request.POST.get("banned_until") or "").strip()
        until = parse_datetime(raw_until) if raw_until else None
        if until and timezone.is_naive(until):
            until = timezone.make_aware(until, timezone.get_current_timezone())

        if not until or until <= timezone.now():
            messages.error(request, "Veuillez indiquer une date et heure de fin future pour un bannissement partiel.")
            return redirect(next_url)

        profile.is_banned = True
        profile.ban_permanent = False
        profile.banned_until = until
        profile.ban_reason = reason
        profile.banned_at = timezone.now()
        profile.save()
        messages.success(
            request,
            f"@{target.get_username()} est suspendu jusqu'au {timezone.localtime(until).strftime('%d/%m/%Y à %H:%M')}.",
        )
        return redirect(next_url)


class AdminUserUpdateView(StaffRequiredMixin, InertiaFormMixin, UpdateView):
    model = get_user_model()
    fields = ["first_name", "last_name", "email", "is_active", "is_staff"]
    component = "Admin/UserForm"

    def get_success_url(self):
        return reverse("accounts:admin_user_detail", kwargs={"pk": self.object.pk})

    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        if not self.request.user.is_superuser:
            form.fields.pop("is_staff", None)
        return form

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Utilisateur mis à jour.")
        return response

    def get_props(self, context):
        # Relu en base : après une saisie invalide, self.object porte les valeurs non enregistrées.
        return {**super().get_props(context), "account": account_payload(get_user_model().objects.get(pk=self.object.pk))}


class AdminModuleOverviewView(StaffRequiredMixin, InertiaMixin, TemplateView):
    component = "Admin/Modules"

    def get_props(self, context):
        rows = [
            ("Signalements", "infrastructures", Signalement.objects.count(), reverse("infrastructures:admin"), False),
            ("Événements", "evenements", Evenement.objects.count(), reverse("evenements:admin"), False),
            ("Mobilité", "mobilite", Station.objects.count(), reverse("mobilite:admin"), False),
            ("Animaux", "animaux", Observation.objects.count(), reverse("animaux:admin"), False),
            ("Marché local", "marketplace", Produit.objects.count(), reverse("marketplace:admin"), False),
        ]
        return {"modules": [{"label": l, "ns": ns, "count": c, "url": url, "external": ext} for l, ns, c, url, ext in rows]}


class AdminSectionList(StaffRequiredMixin, InertiaMixin, ListView):
    """Tableau de suivi d'un module (signalements, événements)."""

    component = "Admin/ModuleList"
    section_title = section_description = admin_model_url = ""

    def row(self, o):
        raise NotImplementedError

    def get_props(self, context):
        return {
            "title": self.section_title,
            "description": self.section_description,
            "admin_url": reverse(self.admin_model_url),
            "rows": [self.row(o) for o in context["object_list"]],
        }


class AdminEventListView(AdminSectionList):
    queryset = Evenement.objects.select_related("organisateur")
    section_title = "Événements"
    section_description = "Consultez les événements publiés par les organisateurs."
    admin_model_url = "admin:evenements_evenement_changelist"

    def row(self, o):
        return {
            "id": o.pk,
            "title": o.titre,
            "detail": o.lieu,
            "status": None,
            "author": display_name(o.organisateur),
            "date": iso(o.date),
            "manage_url": reverse("admin:evenements_evenement_change", args=[o.pk]),
        }
