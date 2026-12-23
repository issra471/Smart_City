"""Animaux : deux sortes de signalement, placés sur la carte par les citoyens.

- Animal en difficulté (blessé, errant, en danger, mort) : confié à un partenaire et suivi jusqu'au résultat.
- Observation (« j'ai vu cet animal ici ») : simplement partagée sur la carte, sans suivi.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


# Kept for compatibility with upload fields serialized in existing migrations.
def photo_signalement_path(instance, filename):
    return f"animaux/signalements/{filename}"


def photo_declaration_path(instance, filename):
    return f"animaux/declarations/{filename}"


def valider_photo_signalement(photo):
    if photo.size > 8 * 1024 * 1024:
        raise ValidationError("La photo est trop lourde (8 Mo maximum).")


class Partenaire(models.Model):
    """Un partenaire de la ville (vétérinaire, association...). Les cas qu'il traite lui sont confiés automatiquement."""

    nom = models.CharField("Nom du partenaire", max_length=100, unique=True)
    responsable = models.CharField("Responsable", max_length=100, blank=True)
    telephone = models.CharField("Téléphone", max_length=30, blank=True)
    categories = models.JSONField("Cas traités", default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom

    @classmethod
    def pour_cas(cls, cas):
        return next((p for p in cls.objects.all() if cas in p.categories), None)


class Observation(models.Model):
    CAS = [
        ("blesse", "Animal blessé"),
        ("errant", "Animal errant"),
        ("danger", "Animal en danger"),
        ("mort", "Animal mort"),
        ("observation", "Observation"),
    ]
    URGENCES = {"blesse", "errant", "danger", "mort"}  # cas qui demandent une intervention
    ANIMAUX = [
        ("chien", "Chien"),
        ("chat", "Chat"),
        ("oiseau", "Oiseau"),
        ("tortue", "Tortue"),
        ("petit", "Petit mammifère"),
        ("autre", "Autre"),
    ]
    STATUTS = [
        ("ouvert", "Signalé"),
        ("en_cours", "Pris en charge"),
        ("en_soins", "En soins"),
        ("resolu", "Résolu"),
        ("rejete", "Rejeté"),
    ]
    PRIORITES = [("basse", "Basse"), ("moyenne", "Moyenne"), ("urgente", "Urgente")]
    RESULTATS = [
        ("soigne", "Soigné"),
        ("recueilli", "Recueilli par une association"),
        ("relache", "Relâché dans la nature"),
        ("adopte", "Adopté"),
        ("retire", "Retiré de la voie publique"),
        ("decede", "Décédé"),
        ("introuvable", "Introuvable sur place"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="observations")
    cas = models.CharField("Type de cas", max_length=20, choices=CAS, default="observation")
    animal = models.CharField("Animal", max_length=20, choices=ANIMAUX, default="autre")
    espece = models.CharField("Espèce ou description courte", max_length=100, blank=True)
    nombre = models.PositiveIntegerField("Nombre d'animaux", default=1)
    vu_le = models.DateTimeField("Vu le", default=timezone.now)
    description = models.TextField("Description", blank=True)
    lieu = models.CharField("Adresse ou repère", max_length=200, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    photo = models.ImageField("Photo", upload_to="animaux/", blank=True)
    statut = models.CharField(max_length=20, choices=STATUTS, default="ouvert")
    priorite = models.CharField("Priorité", max_length=20, choices=PRIORITES, default="moyenne")
    resultat = models.CharField("Résultat", max_length=20, choices=RESULTATS, blank=True)
    partenaire = models.ForeignKey(Partenaire, on_delete=models.SET_NULL, null=True, blank=True, related_name="cas_confies", verbose_name="Partenaire")
    soutiens = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="animaux_vus_aussi")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.titre

    JOURS_RETARD = 1  # un animal en difficulté encore « Signalé » après 24 h est en retard

    @property
    def urgence(self):
        return self.cas in self.URGENCES

    @property
    def titre(self):
        return self.espece or f"{self.get_animal_display()} — {self.get_cas_display().lower()}"

    @property
    def en_retard(self):
        return self.urgence and self.statut in ("ouvert", "sans_partenaire") and (timezone.now() - self.created_at).days >= self.JOURS_RETARD

    @property
    def termine(self):
        return self.statut in ("resolu", "rejete")

    def priorite_initiale(self):
        return "urgente" if self.cas in ("blesse", "danger") else "moyenne"

    def modifiable_par(self, user):
        """L'auteur modifie son observation, ou son signalement tant qu'il n'est pas pris en charge."""
        if not user.is_authenticated or user.pk != self.user_id:
            return False
        return not self.urgence or self.statut in ("ouvert", "sans_partenaire")

    def supprimable_par(self, user):
        return user.is_authenticated and (user.is_staff or self.modifiable_par(user))

    # Cartes génériques (tableau de bord, profil)
    @property
    def card_image(self): return self.photo.url if self.photo else None
    @property
    def card_title(self): return self.titre
    @property
    def card_meta(self): return f"{self.get_cas_display()} · {self.lieu}"
    @property
    def card_text(self): return self.description


class SuiviAnimal(models.Model):
    """Une étape du suivi d'un animal en difficulté : statut, partenaire, message de la ville."""

    observation = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="suivis")
    statut = models.CharField(max_length=20, choices=Observation.STATUTS)
    commentaire = models.TextField(blank=True)
    partenaire = models.ForeignKey(Partenaire, on_delete=models.SET_NULL, null=True, blank=True)
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]


class HistoriqueStatutAnimal(models.Model):
    """Historique horodaté de chaque transition de statut d'un signalement animal."""

    signalement = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="historiques_statut")
    ancien_statut = models.CharField("Ancien statut", max_length=20, blank=True)
    nouveau_statut = models.CharField("Nouveau statut", max_length=20)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="historiques_statut_animaux",
    )
    date = models.DateTimeField("Date", default=timezone.now)

    class Meta:
        ordering = ["date", "pk"]
        verbose_name = "Historique de statut"
        verbose_name_plural = "Historiques de statut"

    def __str__(self):
        return f"#{self.signalement_id} : {self.ancien_statut or '—'} → {self.nouveau_statut}"


class EngagementVolontaire(models.Model):
    """Engagement d'un citoyen volontaire pour aider un animal signalé."""

    STATUTS = [
        ("en_route", "En route"),
        ("termine", "Terminé"),
    ]

    signalement = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="engagements")
    citoyen = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="engagements_animaux",
    )
    statut = models.CharField("Statut", max_length=20, choices=STATUTS, default="en_route")
    message = models.CharField("Message", max_length=200, blank=True)
    date_engagement = models.DateTimeField("Engagé le", default=timezone.now)
    date_fin = models.DateTimeField("Terminé le", null=True, blank=True)

    class Meta:
        ordering = ["-date_engagement", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["signalement", "citoyen"],
                condition=Q(statut="en_route"),
                name="uniq_engagement_volontaire_actif",
            )
        ]
        verbose_name = "Engagement volontaire"
        verbose_name_plural = "Engagements volontaires"

    def __str__(self):
        return f"{self.citoyen} → #{self.signalement_id} ({self.get_statut_display()})"


class CommentaireAnimal(models.Model):
    """Fil de discussion sur un signalement animal (soft delete pour modération)."""

    signalement = models.ForeignKey(Observation, on_delete=models.CASCADE, related_name="commentaires")
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="commentaires_animaux",
    )
    contenu = models.CharField("Contenu", max_length=500)
    date_creation = models.DateTimeField("Date", default=timezone.now)
    supprime = models.BooleanField("Supprimé", default=False)
    supprime_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="commentaires_animaux_supprimes",
    )

    class Meta:
        ordering = ["date_creation", "pk"]
        indexes = [
            models.Index(fields=["signalement", "supprime"]),
            models.Index(fields=["auteur", "date_creation"]),
        ]
        verbose_name = "Commentaire animal"
        verbose_name_plural = "Commentaires animaux"

    def __str__(self):
        return f"Commentaire #{self.pk} sur #{self.signalement_id}"


class PredictionIA(models.Model):
    """Aide automatique associée à un signalement (IA locale) : espèce vue sur la photo et orientation selon les symptômes.

    Tout est recalculé côté serveur à l'enregistrement du signalement (on ne fait jamais confiance au navigateur).
    Tous les champs sont facultatifs : un signalement sans IA n'a simplement pas de PredictionIA.
    """

    signalement = models.OneToOneField(Observation, on_delete=models.CASCADE, related_name="prediction_ia")
    # IA 1 (photo -> espèce). `espece_predite` utilise le vocabulaire du champ Observation.animal (ex. « petit »),
    # `top3` garde les classes brutes du modèle avec leurs probabilités.
    espece_predite = models.CharField("Espèce suggérée par l'IA", max_length=20, null=True, blank=True)
    confiance_espece = models.FloatField("Confiance (0 à 1)", null=True, blank=True)
    top3 = models.JSONField("Trois meilleures espèces", null=True, blank=True)
    espece_finale = models.CharField("Espèce choisie par le citoyen", max_length=20, null=True, blank=True)
    # IA 2 (symptômes -> orientation)
    symptomes = models.JSONField("Symptômes cochés", null=True, blank=True)
    age = models.CharField("Âge approximatif", max_length=10, null=True, blank=True)
    duree_jours = models.PositiveSmallIntegerField("Depuis (jours)", null=True, blank=True)
    urgence_ia = models.CharField("Urgence suggérée", max_length=30, null=True, blank=True)
    prise_en_charge_ia = models.CharField("Prise en charge conseillée", max_length=30, null=True, blank=True)
    pistes_ia = models.JSONField("Pistes possibles", null=True, blank=True)
    regle_securite = models.BooleanField("Règle de sécurité déclenchée", null=True, blank=True)
    version_regles = models.CharField("Version des règles", max_length=200, null=True, blank=True)
    date_creation = models.DateTimeField("Créée le", default=timezone.now, null=True, blank=True)

    class Meta:
        verbose_name = "Prédiction IA"
        verbose_name_plural = "Prédictions IA"

    def __str__(self):
        return f"IA #{self.signalement_id} · {self.urgence_ia or '—'} · {self.espece_predite or '—'}"


class NotePartenaire(models.Model):
    """Évaluation par le citoyen auteur de l'intervention d'un partenaire sur un cas résolu."""

    signalement = models.OneToOneField(Observation, on_delete=models.CASCADE, related_name="note_partenaire")
    partenaire = models.ForeignKey(Partenaire, on_delete=models.CASCADE, related_name="notes")
    citoyen = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notes_partenaires",
    )
    note = models.PositiveSmallIntegerField("Note")
    commentaire = models.CharField("Commentaire", max_length=300, blank=True)
    date_creation = models.DateTimeField("Créée le", default=timezone.now)
    date_modification = models.DateTimeField("Modifiée le", auto_now=True)

    class Meta:
        ordering = ["-date_modification", "-pk"]
        verbose_name = "Note partenaire"
        verbose_name_plural = "Notes partenaires"

    def __str__(self):
        return f"{self.partenaire} · {self.note}/5 (#{self.signalement_id})"
