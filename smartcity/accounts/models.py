from django.conf import settings
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    phone_number = models.CharField("Téléphone", max_length=30, blank=True)
    date_of_birth = models.DateField("Date de naissance", blank=True, null=True)
    address = models.CharField("Adresse complète", max_length=255, blank=True)
    city = models.CharField("Ville / Commune", max_length=120, blank=True)
    is_banned = models.BooleanField("Banni", default=False)
    ban_permanent = models.BooleanField("Bannissement permanent", default=False)
    banned_until = models.DateTimeField("Banni jusqu'au", blank=True, null=True)
    ban_reason = models.CharField("Motif du bannissement", max_length=255, blank=True)
    banned_at = models.DateTimeField("Banni le", blank=True, null=True)
    face_id_enabled = models.BooleanField("Face ID activé", default=False)
    face_descriptor = models.JSONField("Empreinte faciale", blank=True, null=True)

    def is_currently_banned(self):
        if not self.is_banned:
            return False
        if self.ban_permanent:
            return True
        if self.banned_until:
            if timezone.now() >= self.banned_until:
                self.is_banned = False
                self.banned_until = None
                self.ban_reason = ""
                self.banned_at = None
                self.save(update_fields=["is_banned", "banned_until", "ban_reason", "banned_at"])
                return False
            return True
        return False

    def __str__(self):
        return f"Profil de {self.user.get_username()}"


class ConnectionLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="connection_logs",
    )
    logged_in_at = models.DateTimeField("Connecté le", auto_now_add=True)
    ip_address = models.GenericIPAddressField("Adresse IP", blank=True, null=True)
    user_agent = models.CharField("Navigateur / Appareil", max_length=255, blank=True)

    class Meta:
        ordering = ["-logged_in_at"]
        verbose_name = "Historique de connexion"
        verbose_name_plural = "Historiques de connexion"

    def __str__(self):
        return f"{self.user.get_username()} — {self.logged_in_at:%Y-%m-%d %H:%M}"


class PasswordResetCode(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reset_codes",
    )
    code = models.CharField("Code", max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-created_at"]

    def is_valid(self):
        return not self.is_used and self.attempts < 5 and timezone.now() < self.expires_at

    def __str__(self):
        return f"Code reset {self.user.get_username()} ({self.code})"


class EvaluationInscription(models.Model):
    """Risque de faux compte estimé à l'inscription (accounts/ia/faux_comptes.py). Simple avis pour l'administrateur."""

    NIVEAUX = [("faible", "Faible"), ("moyen", "Moyen"), ("eleve", "Élevé")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="evaluation_inscription")
    score = models.FloatField("Probabilité de faux compte")
    niveau = models.CharField(max_length=6, choices=NIVEAUX)
    raisons = models.JSONField(default=list)
    ip = models.GenericIPAddressField("Adresse IP", blank=True, null=True, db_index=True)
    duree_remplissage = models.FloatField("Durée de remplissage (s)", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Évaluation d'inscription"
        verbose_name_plural = "Évaluations d'inscription"

    def __str__(self):
        return f"{self.user.get_username()} : {self.get_niveau_display()} ({self.score:.0%})"
