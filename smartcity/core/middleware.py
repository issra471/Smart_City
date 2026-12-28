"""Données partagées avec toutes les pages React (Inertia).

Les valeurs sont des fonctions : elles ne sont calculées que lorsqu'une page
Inertia est rendue, donc les pages Django classiques ne sont pas affectées
(les messages flash, par exemple, ne sont pas consommés par erreur).
"""
from django.contrib.messages import get_messages
from django.middleware.csrf import get_token
from django.urls import reverse
from inertia import share


def _auth(request):
    user = request.user
    if not user.is_authenticated:
        return {"user": None}
    name = user.get_full_name() or user.get_username()
    panier_count = 0
    if not user.is_staff:
        from marketplace.models import PanierItem
        panier_count = PanierItem.objects.filter(panier__citoyen=user).count()
    return {
        "user": {
            "username": user.get_username(),
            "first_name": user.first_name,
            "name": name,
            "initials": "".join(part[0] for part in name.split()[:2]).upper() or "?",
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
            "panier_count": panier_count,
        }
    }


# Adresses fixes utilisées par le menu et les boutons des pages React.
_ROUTES = {
    "home": "home",
    "dashboard": "dashboard",
    "login": "accounts:login",
    "face_id_login": "accounts:face_id_login",
    "face_id_enroll": "accounts:face_id_enroll",
    "signup": "accounts:signup",
    "logout": "accounts:logout",
    "profile": "accounts:profile",
    "account_delete": "accounts:delete",
    "password_change": "accounts:password_change",
    "password_reset": "accounts:password_reset",
    "password_reset_resend": "accounts:password_reset_resend",
    "mobilite": "mobilite:list",
    "mobilite_create": "mobilite:create",
    "mobilite_transport_create": "mobilite:transport_create",
    "reservations": "mobilite:reservations",
    "mobilite_assistant": "mobilite:assistant",
    "mobilite_assistant_voix": "mobilite:assistant_transcrire",
    "mobilite_disponibilite": "mobilite:disponibilite",
    "mobilite_coach": "mobilite:coach",
    "admin_transports": "mobilite:admin_transports",
    "admin_mobilite": "mobilite:admin",
    "admin_bookings": "mobilite:admin_reservations",
    "admin_mobilite_stats": "mobilite:admin_stats",
    "admin_bilan": "mobilite:admin_bilan",
    "admin_reequilibrage": "mobilite:admin_reequilibrage",
    "admin_maintenance": "mobilite:admin_maintenance",
    "admin_emplacements": "mobilite:admin_emplacements",
    "notifications": "notifications",
    "notifications_etat": "notifications_etat",
    "notifications_tout_lu": "notifications_tout_lu",
    "notifications_preferences": "notifications_preferences",
    "admin_quartiers": "admin_quartiers",
    "salons": "salons",
    "infrastructures": "infrastructures:list",
    "infrastructures_create": "infrastructures:create",
    "evenements": "evenements:list",
    "evenements_create": "evenements:create",
    "evenements_favoris": "evenements:mes_favoris",
    "animaux": "animaux:list",
    "animaux_create": "animaux:create",
    "admin_animals": "animaux:admin",
    "admin_partners": "animaux:partenaires",
    "marketplace": "marketplace:list",
    "marketplace_create": "marketplace:create",
    "marketplace_panier": "marketplace:panier",
    "marketplace_favoris": "marketplace:mes_favoris",
    "marketplace_commandes": "marketplace:mes_commandes",
    "marketplace_ventes": "marketplace:mes_ventes",
    "admin_dashboard": "accounts:admin_dashboard",
    "admin_users": "accounts:admin_users",
    "admin_users_stats": "accounts:admin_users_stats",
    "admin_similar_users": "accounts:admin_similar_users",
    "admin_modules": "accounts:admin_modules",
    "admin_reports": "infrastructures:admin",
    "admin_teams": "infrastructures:equipes",
    "admin_reports_stats": "infrastructures:statistiques",
    "admin_reports_bilan": "infrastructures:bilan",
    "admin_events": "evenements:admin",
    "admin_marketplace": "marketplace:admin",
    "admin_marketplace_signalements": "marketplace:admin_signalements",
    "admin_marketplace_historique": "marketplace:admin_historique",
    "admin_marketplace_stats": "marketplace:admin_stats",
    "django_admin": "admin:index",
}


def _urls():
    return {key: reverse(name) for key, name in _ROUTES.items()}


def _chat_unread(request):
    """Messages non lus dans les salons du citoyen (pastille du menu « Mon quartier »)."""
    from .salons import total_non_lus

    return total_non_lus(request.user)


def _flash(request):
    return [{"text": str(m), "level": m.level_tag, "tags": m.tags} for m in get_messages(request)]


def vite_manifest_reload(get_response):
    """En développement : relit la compilation React dès qu'elle change.

    django-vite garde en mémoire la liste des fichiers compilés lue au démarrage.
    Après un `npm run build`, les anciens fichiers n'existent plus et la page
    restait blanche tant qu'on ne redémarrait pas le serveur.
    """
    from django.conf import settings
    from django_vite.core.asset_loader import DjangoViteAssetLoader

    manifest = settings.DJANGO_VITE["default"]["manifest_path"]

    def stamp():
        try:
            return manifest.stat().st_mtime
        except OSError:
            return None

    # Date relevée au démarrage du serveur, au moment où django-vite lit la compilation.
    # (La relever à la première visite ne suffisait pas : une compilation faite entre
    # le démarrage et cette première visite passait inaperçue.)
    last = {"mtime": stamp()}
    # Version Inertia = date de la compilation : un onglet ouvert avec l'ancienne version
    # reçoit une réponse 409 et se recharge tout seul (sinon ses pages introuvables
    # bloquaient la navigation, par exemple après une réservation).
    settings.INERTIA_VERSION = str(last["mtime"])

    def middleware(request):
        mtime = stamp()
        if mtime != last["mtime"]:
            DjangoViteAssetLoader._instance = None
            last["mtime"] = mtime
            settings.INERTIA_VERSION = str(mtime)
        return get_response(request)

    return middleware


ACCUEIL_LIBRE = ("/bienvenue/", "/compte/", "/static/", "/media/", "/admin/", "/notifications/", "/mobilite/deverrouiller/", "/salon/", "/ia/")


def accueil_quartier(get_response):
    """Premier passage d'un citoyen : « Où habitez-vous ? » avant le reste de l'application (une seule fois)."""
    from django.shortcuts import redirect
    from urllib.parse import quote

    def middleware(request):
        user = request.user
        if (
            request.method == "GET"
            and user.is_authenticated
            and not user.is_staff
            and not request.session.get("accueil_ok")
            and not request.path.startswith(ACCUEIL_LIBRE)
        ):
            from .models import Habitant

            if Habitant.objects.filter(user=user, accueil_fait=True).exists():
                request.session["accueil_ok"] = True
            else:
                return redirect(f"{reverse('bienvenue')}?next={quote(request.get_full_path())}")
        return get_response(request)

    return middleware


def inertia_shared_props(get_response):
    def middleware(request):
        if getattr(request, "user", None) and request.user.is_authenticated:
            from accounts.models import UserProfile
            from accounts.views import _ban_message
            from django.contrib import messages
            from django.contrib.auth import logout
            from django.shortcuts import redirect

            profile = UserProfile.objects.filter(user=request.user).first()
            if profile and profile.is_currently_banned():
                msg = _ban_message(profile)
                logout(request)
                messages.error(request, msg)
                return redirect("accounts:login")
        share(
            request,
            auth=lambda: _auth(request),
            urls=_urls,
            csrf_token=lambda: get_token(request),
            flash=lambda: _flash(request),
            chat_unread=lambda: _chat_unread(request),
        )
        return get_response(request)

    return middleware
