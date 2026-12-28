"""Espace d'administration du site (frontend/pages/Admin/*). Réservé au staff."""
import logging
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import UserPassesTestMixin
from django.db.models import Count, F, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView, UpdateView

from accounts.models import ConnectionLog, UserProfile
from animaux.models import Observation
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso
from evenements.models import Evenement
from infrastructures.models import Signalement
from marketplace.models import Produit
from mobilite.models import Reservation, Station

log = logging.getLogger(__name__)


class StaffRequiredMixin(UserPassesTestMixin):
    login_url = "accounts:login"

    def test_func(self):
        return self.request.user.is_staff


def risque_payload(u):
    """Avis du modèle de faux comptes, ou None si le compte n'est pas passé par l'inscription évaluée."""
    e = getattr(u, "evaluation_inscription", None)
    if e is None:
        return None
    return {"score": round(e.score * 100), "niveau": e.niveau, "label": e.get_niveau_display(), "raisons": e.raisons}


def account_payload(u):
    profile, _ = UserProfile.objects.get_or_create(user=u)
    banned = profile.is_currently_banned()
    return {
        "id": u.pk,
        "username": u.get_username(),
        "name": display_name(u),
        "first_name": u.first_name,
        "last_name": u.last_name,
        "email": u.email,
        "phone_number": profile.phone_number,
        "date_of_birth": iso(profile.date_of_birth),
        "address": profile.address,
        "city": profile.city,
        "face_id_enabled": profile.face_id_enabled,
        "is_active": u.is_active,
        "is_staff": u.is_staff,
        "is_superuser": u.is_superuser,
        "is_banned": banned,
        "ban_permanent": profile.ban_permanent if banned else False,
        "banned_until": iso(profile.banned_until) if banned else None,
        "ban_reason": profile.ban_reason if banned else "",
        "banned_at": iso(profile.banned_at) if banned else None,
        "risque": risque_payload(u),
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
    "risk_desc": (F("evaluation_inscription__score").desc(nulls_last=True), "username"),
}


class AdminUserListView(StaffRequiredMixin, InertiaMixin, ListView):
    model = get_user_model()
    component = "Admin/Users"
    paginate_by = 20

    def get_queryset(self):
        sort_key = self.request.GET.get("sort", "name_asc")
        if sort_key not in USER_SORTS:
            sort_key = "name_asc"
        queryset = super().get_queryset().select_related("profile", "evaluation_inscription").order_by(*USER_SORTS[sort_key])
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

        # Motif obligatoire : sans motif, rien n'est enregistré et le compte reste actif.
        if not reason:
            messages.error(request, "Le motif est obligatoire")
            return redirect(next_url)

        if ban_type == "permanent":
            profile.is_banned = True
            profile.ban_permanent = True
            profile.banned_until = None
            profile.ban_reason = reason
            profile.banned_at = timezone.now()
            profile.save()
            messages.success(request, "Compte banni définitivement avec succès")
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
        messages.success(request, "Compte banni avec succès")
        return redirect(next_url)


PERIOD_DAYS = {"7j": 7, "30j": 30, "90j": 90, "tout": None}
PERIOD_CHOICES = [
    {"value": "7j", "label": "7 derniers jours"},
    {"value": "30j", "label": "30 derniers jours"},
    {"value": "90j", "label": "90 derniers jours"},
    {"value": "tout", "label": "Depuis le début"},
]
DAY_NAMES = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]


def segments_payload():
    """Groupes de citoyens trouvés par K-Means, ou None si le modèle est indisponible (la page reste utilisable)."""
    from .ia.segmentation import segmenter

    try:
        paquet, affectations = segmenter()
    except Exception:
        log.exception("Segmentation des citoyens impossible")
        return None
    membres = [[] for _ in paquet["groupes"]]
    for user, g in affectations:
        membres[g].append(user)
    m = paquet["metriques"]
    groupes = [
        {
            "label": g["nom"],
            "description": g["description"],
            "count": len(us),
            "membres": [{"id": u.pk, "name": display_name(u), "url": reverse("accounts:admin_user_detail", args=[u.pk])} for u in us[:5]],
        }
        for g, us in zip(paquet["groupes"], membres)
    ]
    return {
        "groupes": sorted(groupes, key=lambda g: -g["count"]),
        "total": len(affectations),
        "simule": m["source"] == "simulation",
        "silhouette": m["silhouette"],
        "entraine_le": iso(paquet["entraine_le"]),
    }


def niveaux_payload():
    """Niveau d'activité de chaque citoyen (K-Means) et coordonnées du nuage de points, ou None si indisponible."""
    from .ia.niveaux import NIVEAUX, classer

    try:
        paquet, citoyens = classer()
    except Exception:
        log.exception("Niveaux d'activité indisponibles")
        return None
    return {
        "niveaux": NIVEAUX,
        "simule": paquet["metriques"]["source"] == "simulation",
        "citoyens": [
            {"id": u.pk, "name": display_name(u), "url": reverse("accounts:admin_user_detail", args=[u.pk]), "connexions": c, "actions": a, "niveau": n}
            for u, c, a, n in citoyens
        ],
    }


def voisinage_payload(x, y):
    """Groupes de citoyens proches (KNN) selon deux critères, ou None si indisponible."""
    from .ia.similaires import K_RESEAU, LIBELLES, VARIABLES, grouper

    if x not in VARIABLES or y not in VARIABLES or x == y:
        x, y = "trajets", "signalements"
    try:
        points, groupes = grouper(x, y)
    except Exception:
        log.exception("Groupes KNN indisponibles")
        return None
    page, mots = reverse("accounts:admin_similar_users"), ("peu", "moyen", "beaucoup")
    return {
        "criteres": [{"value": v, "label": LIBELLES[v]} for v in VARIABLES],
        "x": x,
        "y": y,
        "k": K_RESEAU,
        "groupes": [
            {
                "citoyens": g["citoyens"],
                "criteres": [{"label": LIBELLES[v], "niveau": mots[n], "moyenne": round(float(m), 1)} for v, n, m in zip((x, y), g["niveaux"], g["moyenne"])],
            }
            for g in groupes
        ],
        "points": [
            {**{c: p[c] for c in ("x", "y", "groupe", "voisins")}, "citoyens": [{"id": u.pk, "name": display_name(u), "url": f"{page}?citoyen={u.pk}"} for u in p["users"]]}
            for p in points
        ],
    }


IDEES_RELANCE = {
    "trajets": "Lui proposer un trajet offert",
    "signalements": "Lui montrer les signalements résolus de son quartier",
    "vie_locale": "L'inviter au prochain événement de son quartier",
    "marche": "Lui présenter les nouveautés du marché",
    None: "Lui présenter les services de la ville",
}


def departs_payload():
    """Clients qui risquent de partir (réseau de neurones), ou None si indisponible."""
    from .ia.departs import predire

    try:
        _, clients, partis, recents = predire()
    except Exception:
        log.exception("Prédiction des départs indisponible")
        return None
    return {
        "clients": [
            {
                "id": c["user"].pk,
                "name": display_name(c["user"]),
                "url": reverse("accounts:admin_user_detail", args=[c["user"].pk]),
                "risque": round(c["risque"] * 100),
                "idee": IDEES_RELANCE[c["service"]],
                **{k: c[k] for k in ("niveau", "avant", "maintenant", "absence")},
            }
            for c in clients
        ],
        "partis": partis,
        "recents": recents,
    }


class AdminUserStatsView(StaffRequiredMixin, InertiaMixin, TemplateView):
    component = "Admin/UsersStats"

    def get_props(self, context):
        period = self.request.GET.get("periode", "30j")
        if period not in PERIOD_DAYS:
            period = "30j"

        days_count = PERIOD_DAYS[period]
        now = timezone.now()
        since = (now - timedelta(days=days_count)) if days_count else None

        User = get_user_model()
        all_users = User.objects.select_related("profile")
        total_users = all_users.count()

        new_users_qs = all_users.filter(date_joined__gte=since) if since else all_users
        logs_qs = ConnectionLog.objects.filter(logged_in_at__gte=since) if since else ConnectionLog.objects.all()

        banned_perm = 0
        banned_temp = 0
        face_enabled = 0
        active_clean = 0
        disabled_count = 0
        city_counts = {}

        for u in all_users:
            p, _ = UserProfile.objects.get_or_create(user=u)
            is_banned = p.is_currently_banned()
            if is_banned:
                if p.ban_permanent:
                    banned_perm += 1
                else:
                    banned_temp += 1
            elif not u.is_active:
                disabled_count += 1
            else:
                active_clean += 1

            if p.face_id_enabled:
                face_enabled += 1

            city_label = (p.city or "").strip() or "Non renseignée"
            city_counts[city_label] = city_counts.get(city_label, 0) + 1

        staff_count = all_users.filter(is_staff=True).count()
        citizen_count = total_users - staff_count

        # Timeline (daily buckets for 7j/30j/90j, or last 14 days for "tout" if sparse)
        bucket_days = days_count if days_count and days_count <= 30 else 14
        start_day = timezone.localdate(now) - timedelta(days=bucket_days - 1)
        signup_by_day = dict(
            all_users.filter(date_joined__date__gte=start_day)
            .annotate(d=TruncDate("date_joined"))
            .values("d")
            .annotate(c=Count("id"))
            .values_list("d", "c")
        )
        login_by_day = dict(
            ConnectionLog.objects.filter(logged_in_at__date__gte=start_day)
            .annotate(d=TruncDate("logged_in_at"))
            .values("d")
            .annotate(c=Count("id"))
            .values_list("d", "c")
        )
        timeline = []
        for i in range(bucket_days):
            day = start_day + timedelta(days=i)
            timeline.append({
                "label": day.strftime("%d/%m"),
                "signups": signup_by_day.get(day, 0),
                "logins": login_by_day.get(day, 0),
            })

        # Heatmap 7 days x 24 hours
        heatmap = [[0] * 24 for _ in range(7)]
        for dt in logs_qs.values_list("logged_in_at", flat=True):
            local_dt = timezone.localtime(dt)
            heatmap[local_dt.weekday()][local_dt.hour] += 1

        cities = sorted(
            [{"label": k, "count": v} for k, v in city_counts.items()],
            key=lambda x: (-x["count"], x["label"]),
        )[:6]

        top_users = [
            {
                "id": u.pk,
                "username": u.get_username(),
                "name": display_name(u),
                "email": u.email,
                "connections": u.conn_count,
                "last_login": iso(u.last_login),
                "detail_url": reverse("accounts:admin_user_detail", args=[u.pk]),
            }
            for u in User.objects.annotate(conn_count=Count("connection_logs")).order_by("-conn_count", "-last_login")[:5]
        ]

        return {
            "period": period,
            "periods": PERIOD_CHOICES,
            "kpis": {
                "total": total_users,
                "new_users": new_users_qs.count(),
                "active": active_clean,
                "banned": banned_perm + banned_temp,
                "face_id": face_enabled,
                "connections": logs_qs.count(),
            },
            "breakdown": {
                "status": [
                    {"label": "Actifs", "count": active_clean},
                    {"label": "Bannis temporairement", "count": banned_temp},
                    {"label": "Bannis (permanent)", "count": banned_perm},
                    {"label": "Désactivés", "count": disabled_count},
                ],
                "roles": [
                    {"label": "Citoyens", "count": citizen_count},
                    {"label": "Administrateurs / Staff", "count": staff_count},
                ],
                "security": [
                    {"label": "Face ID activé", "count": face_enabled},
                    {"label": "Mot de passe uniquement", "count": max(0, total_users - face_enabled)},
                ],
            },
            "timeline": timeline,
            "heatmap": heatmap,
            "days": DAY_NAMES,
            "cities": cities,
            "top_users": top_users,
            "niveaux": niveaux_payload(),
            "departs": departs_payload(),
            "voisinage": voisinage_payload(self.request.GET.get("x"), self.request.GET.get("y")),
            "segments": segments_payload(),
        }


class AdminSimilarUsersView(StaffRequiredMixin, InertiaMixin, TemplateView):
    """Les 5 citoyens les plus proches du citoyen choisi (KNN)."""

    component = "Admin/SimilarUsers"

    def get_props(self, context):
        from .ia.similaires import LIBELLES, VARIABLES, comparer

        choix = self.request.GET.get("citoyen", "")
        users, r = comparer(int(choix) if choix.isascii() and choix.isdigit() else None)
        if r is None:
            return {"citoyens": [], "citoyen": None, "voisins": [], "suivants": [], "comparaison": [], "suggestions": []}

        def payload(u, activite, distance=None):
            return {
                "id": u.pk,
                "name": display_name(u),
                "url": reverse("accounts:admin_user_detail", args=[u.pk]),
                "similaires_url": f"{reverse('accounts:admin_similar_users')}?citoyen={u.pk}",
                "activite": [int(n) for n in activite],
                "distance": distance,
            }

        moyenne = r["moyenne"] if r["moyenne"] is not None else r["activite"]
        return {
            "citoyens": sorted(({"id": u.pk, "name": display_name(u), "username": u.get_username()} for u in users), key=lambda c: c["name"].lower()),
            "citoyen": payload(r["user"], r["activite"]),
            "voisins": [payload(u, x, d) for u, d, x in r["voisins"]],
            "suivants": [payload(u, x, d) for u, d, x in r["suivants"]],
            "comparaison": [{"label": LIBELLES[v], "citoyen": int(r["activite"][c]), "voisins": round(float(moyenne[c]), 1)} for c, v in enumerate(VARIABLES)],
            "suggestions": [{"label": LIBELLES[v], "nombre": n} for v, n in r["suggestions"]],
        }


class AdminUserUpdateView(StaffRequiredMixin, View):
    """Les informations personnelles sont en lecture seule pour l'administrateur."""

    def dispatch(self, request, *args, **kwargs):
        if not self.test_func():
            return self.handle_no_permission()
        messages.info(request, "Les informations personnelles des utilisateurs sont en lecture seule.")
        return redirect("accounts:admin_user_detail", pk=kwargs["pk"])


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
