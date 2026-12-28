import json
import logging
import math
import secrets
import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.mail import send_mail
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, FormView, UpdateView

from core.inertia_utils import InertiaFormMixin, InertiaMixin, iso
from .forms import LoginForm, PasswordResetCodeForm, PasswordResetRequestForm, ProfileForm, SignUpForm
from .models import PasswordResetCode, UserProfile
from .signals import _client_ip


from django.utils import timezone

log = logging.getLogger(__name__)


def _ban_message(profile):
    reason = f" Motif : {profile.ban_reason}" if profile.ban_reason else ""
    if profile.ban_permanent:
        return f"Votre compte a été banni définitivement.{reason}"
    until = timezone.localtime(profile.banned_until).strftime("%d/%m/%Y à %H:%M") if profile.banned_until else ""
    return f"Votre compte est suspendu jusqu'au {until}.{reason}"


# --- Connexion / inscription (frontend/pages/Auth/*) ----------------------

class LoginView(InertiaFormMixin, auth_views.LoginView):
    component = "Auth/Login"
    authentication_form = LoginForm

    def form_valid(self, form):
        user = form.get_user()
        profile, _ = UserProfile.objects.get_or_create(user=user)
        if profile.is_currently_banned():
            form.add_error(None, _ban_message(profile))
            return self.form_invalid(form)
        return super().form_valid(form)


class SignUpView(InertiaFormMixin, CreateView):
    form_class = SignUpForm
    component = "Auth/Signup"
    success_url = reverse_lazy("dashboard")

    def get(self, request, *args, **kwargs):
        request.session["inscription_debut"] = time.time()  # pour mesurer la durée de remplissage
        return super().get(request, *args, **kwargs)

    def _evaluer(self, form):
        """Risque de faux compte, pour l'administration. Une panne du modèle ne doit jamais empêcher une inscription."""
        debut = self.request.session.pop("inscription_debut", None)
        try:
            from .ia.faux_comptes import evaluer_inscription

            duree = max(0.0, time.time() - debut) if debut else None
            evaluer_inscription(self.object, form.cleaned_data, _client_ip(self.request), duree)
        except Exception:
            log.exception("Évaluation de l'inscription impossible")

    def form_valid(self, form):
        response = super().form_valid(form)
        raw_face = self.request.POST.get("face_descriptor")
        if raw_face:
            try:
                parsed = json.loads(raw_face)
                if isinstance(parsed, list) and len(parsed) == 128:
                    vec = [float(x) for x in parsed]
                    if all(math.isfinite(x) for x in vec):
                        profile, _ = UserProfile.objects.get_or_create(user=self.object)
                        profile.face_descriptor = vec
                        profile.face_id_enabled = True
                        profile.save(update_fields=["face_descriptor", "face_id_enabled"])
            except (ValueError, TypeError):
                pass
        self._evaluer(form)
        login(self.request, self.object)
        messages.success(self.request, "Bienvenue à My City ! Votre compte est créé.")
        return response


# --- Mot de passe oublié (par e-mail + code à 6 chiffres) ------------------

def _send_reset_code_for_email(email):
    user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    if not user:
        return
    profile, _ = UserProfile.objects.get_or_create(user=user)
    if profile.is_currently_banned():
        return
    PasswordResetCode.objects.filter(user=user, is_used=False).update(is_used=True)
    code = f"{secrets.randbelow(1000000):06d}"
    PasswordResetCode.objects.create(
        user=user,
        code=code,
        expires_at=timezone.now() + timedelta(minutes=10),
    )
    try:
        send_mail(
            subject="Smart City — Code de réinitialisation",
            message=(
                f"Bonjour {user.first_name or user.get_username()},\n\n"
                f"Voici votre code de vérification pour réinitialiser votre mot de passe : {code}\n"
                "Ce code est valable pendant 10 minutes.\n\n"
                "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail."
            ),
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
            recipient_list=[user.email],
            fail_silently=False,
        )
    except Exception as exc:
        if settings.DEBUG:
            print(f"[SMTP FALLBACK] Impossible d'envoyer à {user.email} ({exc}). Code : {code}")
        else:
            raise


class PasswordResetView(InertiaFormMixin, FormView):
    form_class = PasswordResetRequestForm
    component = "Auth/PasswordReset"
    success_url = reverse_lazy("accounts:password_reset_verify")

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        _send_reset_code_for_email(email)
        self.request.session["password_reset_email"] = email
        self.request.session.pop("password_reset_verified_user_id", None)
        self.request.session.pop("password_reset_code_id", None)
        messages.info(self.request, "Si un compte existe avec cette adresse, un code à 6 chiffres vient d'être envoyé.")
        return super().form_valid(form)


class PasswordResetVerifyView(InertiaFormMixin, FormView):
    form_class = PasswordResetCodeForm
    component = "Auth/PasswordResetVerify"
    success_url = reverse_lazy("accounts:password_reset_new")

    def dispatch(self, request, *args, **kwargs):
        if not request.session.get("password_reset_email"):
            return redirect("accounts:password_reset")
        return super().dispatch(request, *args, **kwargs)

    def get_props(self, context):
        return {**super().get_props(context), "email": self.request.session.get("password_reset_email", "")}

    def form_valid(self, form):
        email = self.request.session.get("password_reset_email", "")
        code_input = form.cleaned_data["code"]
        reset_code = (
            PasswordResetCode.objects.select_related("user")
            .filter(user__email__iexact=email, is_used=False)
            .first()
        )
        if not reset_code or not reset_code.is_valid():
            form.add_error("code", "Code expiré ou invalide. Demandez un nouveau code.")
            return self.form_invalid(form)
        if reset_code.code != code_input:
            reset_code.attempts += 1
            reset_code.save(update_fields=["attempts"])
            if reset_code.attempts >= 5:
                form.add_error("code", "Trop de tentatives. Veuillez demander un nouveau code.")
            else:
                form.add_error("code", "Code incorrect. Vérifiez votre boîte mail.")
            return self.form_invalid(form)

        self.request.session["password_reset_verified_user_id"] = reset_code.user_id
        self.request.session["password_reset_code_id"] = reset_code.pk
        return super().form_valid(form)


class PasswordResetResendView(View):
    def post(self, request):
        email = request.session.get("password_reset_email")
        if not email:
            return redirect("accounts:password_reset")
        _send_reset_code_for_email(email)
        messages.success(request, "Un nouveau code vient d'être envoyé.")
        return redirect("accounts:password_reset_verify")


class PasswordResetNewView(InertiaFormMixin, FormView):
    form_class = SetPasswordForm
    component = "Auth/PasswordResetConfirm"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def _verified_user(self):
        uid = self.request.session.get("password_reset_verified_user_id")
        cid = self.request.session.get("password_reset_code_id")
        if not uid or not cid:
            return None, None
        reset_code = PasswordResetCode.objects.select_related("user").filter(pk=cid, user_id=uid).first()
        if not reset_code or not reset_code.is_valid():
            return None, None
        return reset_code.user, reset_code

    def dispatch(self, request, *args, **kwargs):
        user, _ = self._verified_user()
        if not user:
            return redirect("accounts:password_reset")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        user, _ = self._verified_user()
        kwargs["user"] = user
        return kwargs

    def get_props(self, context):
        user, _ = self._verified_user()
        return {**super().get_props(context), "validlink": bool(user)}

    def form_valid(self, form):
        user, reset_code = self._verified_user()
        if not user:
            return redirect("accounts:password_reset")
        form.save()
        reset_code.is_used = True
        reset_code.save(update_fields=["is_used"])
        for key in ("password_reset_email", "password_reset_verified_user_id", "password_reset_code_id"):
            self.request.session.pop(key, None)
        return super().form_valid(form)


class MessagePage(InertiaMixin):
    """Page d'information simple : un titre, un texte, un bouton."""

    component = "Auth/Message"
    eyebrow = title = text = action = ""
    action_url = "accounts:login"

    def get_props(self, context):
        return {
            "eyebrow": self.eyebrow,
            "title": self.title,
            "text": self.text,
            "action": {"label": self.action, "url": reverse(self.action_url)},
        }


class PasswordResetDoneView(MessagePage, auth_views.PasswordResetDoneView):
    eyebrow = "Vérifiez votre boîte mail"
    title = "Lien envoyé"
    text = "Si un compte correspond à cette adresse, un lien de réinitialisation vient d'être envoyé."
    action = "Retour à la connexion"


class PasswordResetConfirmView(InertiaFormMixin, auth_views.PasswordResetConfirmView):
    component = "Auth/PasswordResetConfirm"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def get_props(self, context):
        return {**super().get_props(context), "validlink": bool(context.get("validlink"))}


class PasswordResetCompleteView(MessagePage, auth_views.PasswordResetCompleteView):
    eyebrow = "Sécurité du compte"
    title = "Mot de passe modifié"
    text = "Votre nouveau mot de passe est enregistré."
    action = "Se connecter"


# --- Profil (frontend/pages/Account/*) ------------------------------------

def _animaux_bilan(user):
    """Badges et classement du module Animaux, affichés sur le profil des citoyens (pas des admins)."""
    if user.is_staff:
        return None
    from animaux.badges import bilan_citoyen_animaux

    return bilan_citoyen_animaux(user)


class ProfileUpdateView(LoginRequiredMixin, InertiaFormMixin, UpdateView):
    model = get_user_model()
    form_class = ProfileForm
    component = "Account/Profile"
    success_url = reverse_lazy("accounts:profile")

    def get_object(self, queryset=None):
        return self.request.user

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_props(self, context):
        # On relit l'utilisateur en base : si le formulaire est invalide,
        # `request.user` contient les valeurs saisies non enregistrées.
        user = get_user_model().objects.get(pk=self.request.user.pk)
        profile, _ = UserProfile.objects.get_or_create(user=user)
        return {
            **super().get_props(context),
            "account": {
                "username": user.get_username(),
                "first_name": user.first_name,
                "last_name": user.last_name,
                "email": user.email,
                "phone_number": profile.phone_number,
                "date_of_birth": iso(profile.date_of_birth),
                "address": profile.address,
                "city": profile.city,
                "date_joined": iso(user.date_joined),
                "is_staff": user.is_staff,
                "face_id_enabled": profile.face_id_enabled,
            },
            "animaux_bilan": _animaux_bilan(user),
        }

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            "Votre profil a été mis à jour avec succès.",
            extra_tags="profile-success",
        )
        return response


class PasswordChangeView(InertiaFormMixin, auth_views.PasswordChangeView):
    component = "Account/PasswordChange"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Votre mot de passe a été modifié.")
        return response


class AccountDeleteView(LoginRequiredMixin, View):
    """Supprime définitivement le compte de l'utilisateur connecté."""

    def post(self, request):
        user = request.user
        logout(request)
        user.delete()
        messages.success(request, "Votre compte a été supprimé définitivement.")
        return redirect("home")


def _parse_descriptor(request):
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None, None
    action = data.get("action")
    raw = data.get("descriptor")
    if not isinstance(raw, list) or len(raw) != 128:
        return action, None
    try:
        vec = [float(x) for x in raw]
    except (TypeError, ValueError):
        return action, None
    if not all(math.isfinite(x) for x in vec):
        return action, None
    return action, vec


class FaceIdEnrollView(LoginRequiredMixin, View):
    """Enregistre ou désactive l'empreinte faciale de l'utilisateur connecté."""

    def post(self, request):
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        action, vec = _parse_descriptor(request)
        if action == "disable":
            profile.face_id_enabled = False
            profile.face_descriptor = None
            profile.save(update_fields=["face_id_enabled", "face_descriptor"])
            return JsonResponse({"ok": True, "face_id_enabled": False})
        if vec is None:
            return JsonResponse({"ok": False, "error": "Empreinte faciale invalide."}, status=400)
        profile.face_descriptor = vec
        profile.face_id_enabled = True
        profile.save(update_fields=["face_id_enabled", "face_descriptor"])
        return JsonResponse({"ok": True, "face_id_enabled": True})


class FaceIdLoginView(View):
    """Authentifie un utilisateur via son empreinte faciale."""

    THRESHOLD = 0.55

    def post(self, request):
        _, vec = _parse_descriptor(request)
        if vec is None:
            return JsonResponse({"ok": False, "error": "Empreinte faciale invalide."}, status=400)

        best_profile = None
        best_dist = float("inf")
        for profile in UserProfile.objects.select_related("user").filter(
            face_id_enabled=True,
            face_descriptor__isnull=False,
            user__is_active=True,
        ):
            stored = profile.face_descriptor
            if not isinstance(stored, list) or len(stored) != 128:
                continue
            dist = math.sqrt(sum((a - b) ** 2 for a, b in zip(vec, stored)))
            if dist < best_dist:
                best_dist = dist
                best_profile = profile

        if best_profile is None or best_dist >= self.THRESHOLD:
            return JsonResponse(
                {"ok": False, "error": "Visage non reconnu. Réessayez ou connectez-vous avec votre mot de passe."},
                status=401,
            )

        if best_profile.is_currently_banned():
            return JsonResponse({"ok": False, "error": _ban_message(best_profile)}, status=403)

        login(request, best_profile.user, backend="django.contrib.auth.backends.ModelBackend")
        name = best_profile.user.first_name or best_profile.user.get_username()
        messages.success(request, f"Bon retour, {name} !")
        return JsonResponse({"ok": True, "redirect": reverse("dashboard")})
