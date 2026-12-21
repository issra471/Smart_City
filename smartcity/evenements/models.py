from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Evenement(models.Model):
    CATEGORIES = [
        ("culture", "Culture & spectacles"),
        ("sport", "Sport & bien-être"),
        ("nature", "Nature & environnement"),
        ("marche", "Marchés & brocantes"),
        ("atelier", "Ateliers & formations"),
        ("famille", "Famille"),
        ("gastronomie", "Gastronomie"),
        ("loisirs", "Loisirs"),
        ("patrimoine", "Patrimoine"),
        ("sensibilisation", "Sensibilisation"),
        ("sport_nature", "Sport & Nature"),
        ("ecologie", "Écologie"),
        ("autre", "Autre"),
    ]
    MODERATION_STATUTS = [
        ("pending", "En attente"),
        ("published", "Publié"),
        ("rejected", "Refusé"),
    ]

    organisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="evenements")
    titre = models.CharField(max_length=150)
    description = models.TextField()
    categorie = models.CharField(max_length=20, choices=CATEGORIES, default="autre")
    lieu = models.CharField(max_length=150)
    adresse = models.CharField(max_length=255, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    date = models.DateTimeField()
    date_fin = models.DateTimeField(null=True, blank=True, help_text="Facultatif. Si vide, durée estimée à 2 h.")
    image = models.ImageField(upload_to="evenements/", blank=True)
    participants = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="participations")
    created_at = models.DateTimeField(default=timezone.now)

    # Modération
    statut_moderation = models.CharField(max_length=15, choices=MODERATION_STATUTS, default="published")
    motif_refus = models.TextField(blank=True)

    # Capacité, matériel, public & accessibilité
    capacite = models.PositiveIntegerField("Capacité maximale", null=True, blank=True)
    materiel_fourni = models.TextField("Matériel fourni par l'organisateur", blank=True)
    materiel_a_apporter = models.TextField("Matériel à apporter", blank=True)
    famille_enfants_bienvenus = models.BooleanField("Famille / enfants bienvenus", default=False)
    accessible_pmr = models.BooleanField("Accessible PMR", default=False)

    # Report météo
    est_reporte = models.BooleanField("Reporté pour cause de météo", default=False)
    date_repli = models.DateTimeField("Date de repli (météo)", null=True, blank=True)

    # Impact post-événement
    dechets_kg = models.DecimalField("Déchets collectés (kg)", max_digits=8, decimal_places=2, default=Decimal("0.00"))
    arbres_plantes = models.PositiveIntegerField("Arbres plantés", default=0)
    personnes_sensibilisees = models.PositiveIntegerField("Personnes sensibilisées", default=0)
    impact_description = models.TextField("Description de l'impact", blank=True)

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return self.titre

    @property
    def date_effective(self):
        if self.est_reporte and self.date_repli:
            return self.date_repli
        return self.date

    @property
    def date_fin_effective(self):
        if self.est_reporte and self.date_repli:
            duree = (self.date_fin - self.date) if self.date_fin else timezone.timedelta(hours=2)
            return self.date_repli + duree
        return self.date_fin or (self.date + timezone.timedelta(hours=2))

    # --- statut calculé ---
    @property
    def statut(self):
        now = timezone.now()
        debut = self.date_effective
        fin = self.date_fin_effective
        if now < debut:
            return "avenir"
        if now <= fin:
            return "en_cours"
        return "passe"

    STATUT_LABELS = {"avenir": "À venir", "en_cours": "En cours", "Passé": "passe"}

    @property
    def statut_label(self):
        return {"avenir": "À venir", "en_cours": "En cours", "passe": "Passé"}[self.statut]

    @property
    def nb_participants(self):
        return self.participants.count()

    @property
    def places_restantes(self):
        if self.capacite is None:
            return None
        return max(0, self.capacite - self.nb_participants)

    @property
    def est_complet(self):
        return self.capacite is not None and self.nb_participants >= self.capacite

    def modifiable_par(self, user):
        return user == self.organisateur and self.statut == "avenir"

    def supprimable_par(self, user):
        return self.modifiable_par(user) or user.is_staff

    # --- cartes génériques (Module/List) ---
    @property
    def card_image(self):
        return self.image.url if self.image else None

    @property
    def card_title(self):
        return self.titre

    @property
    def card_meta(self):
        return f"{self.date:%d/%m/%Y %H:%M} · {self.lieu}"

    @property
    def card_text(self):
        return self.description


class ListeAttenteEvenement(models.Model):
    """Liste d'attente FIFO lorsqu'un événement atteint sa capacité maximale."""

    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="liste_attente")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attentes_evenements")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["evenement", "user"], name="unique_attente_evenement_user")
        ]

    def __str__(self):
        return f"{self.user} en attente pour {self.evenement}"


class FavoriEvenement(models.Model):
    """Événement mis en favori par un citoyen."""

    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="favoris")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favoris_evenements")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["evenement", "user"], name="unique_favori_evenement_user")
        ]

    def __str__(self):
        return f"{self.user} ♥ {self.evenement}"


class PhotoEvenement(models.Model):
    """Photo avant/après et/ou de concours publiée par un participant après l'événement."""

    TYPES = [
        ("avant", "Avant"),
        ("apres", "Après"),
    ]

    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="photos")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="photos_evenements")
    image = models.ImageField(upload_to="evenements/galerie/")
    type_photo = models.CharField(max_length=10, choices=TYPES, default="apres")
    est_concours = models.BooleanField("Participation au concours photo", default=False)
    masquee = models.BooleanField("Masquée par l'administration", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Photo {self.get_type_photo_display()} - {self.evenement}"


class VotePhotoEvenement(models.Model):
    """Vote unique d'un utilisateur pour une photo du concours."""

    photo = models.ForeignKey(PhotoEvenement, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes_photos_evenements")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["photo", "user"], name="unique_vote_photo_evenement")
        ]


class MessageRemerciement(models.Model):
    """Message ou emoji laissé sur le mur de remerciements après l'événement."""

    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="remerciements")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="remerciements_evenements")
    contenu = models.TextField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Merci de {self.auteur} ({self.evenement})"
