"""Quartiers de la ville et notifications des citoyens (partagés par tous les modules)."""
from math import asin, cos, radians, sin, sqrt

from django.conf import settings
from django.db import models


def distance_m(lat1, lng1, lat2, lng2):
    h = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lng2 - lng1) / 2) ** 2
    return 12742000 * asin(sqrt(h))


class Quartier(models.Model):
    """Zone de la ville (un cercle sur la carte), définie par l'administration."""

    nom = models.CharField("Nom du quartier", max_length=80, unique=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    rayon = models.PositiveIntegerField("Rayon (m)", default=1500)

    class Meta:
        ordering = ["nom"]

    def __str__(self):
        return self.nom

    @classmethod
    def pour_position(cls, lat, lng):
        """Quartier qui contient ce point (le plus proche si les cercles se chevauchent), ou None."""
        if lat is None or lng is None:
            return None
        dedans = [(distance_m(q.latitude, q.longitude, lat, lng), q) for q in cls.objects.all()]
        dedans = [(d, q) for d, q in dedans if d <= q.rayon]
        return min(dedans, key=lambda x: x[0])[1] if dedans else None

    @classmethod
    def rattacher_signalements(cls):
        """Après un changement de quartier (ajout, déplacement, suppression) : chaque signalement retrouve le sien."""
        from infrastructures.models import Signalement

        quartiers = list(cls.objects.all())
        modifies = []
        for s in Signalement.objects.exclude(latitude=None).exclude(longitude=None):
            dedans = [(distance_m(q.latitude, q.longitude, s.latitude, s.longitude), q) for q in quartiers]
            dedans = [(d, q) for d, q in dedans if d <= q.rayon]
            nouveau = min(dedans, key=lambda x: x[0])[1].pk if dedans else None
            if nouveau != s.quartier_id:
                s.quartier_id = nouveau
                modifies.append(s)
        Signalement.objects.bulk_update(modifies, ["quartier"])


class Habitant(models.Model):
    """Ce que le citoyen suit : ses quartiers (3 au plus) et ses préférences de notification."""

    MAX_QUARTIERS = 3

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habitant")
    quartiers = models.ManyToManyField(Quartier, blank=True, related_name="habitants")
    categories = models.JSONField("Catégories suivies", default=list, blank=True)  # vide = toutes
    urgences_seulement = models.BooleanField(default=False)
    nuit_calme = models.BooleanField("Pas d'alerte de 22 h à 7 h", default=True)
    accueil_fait = models.BooleanField(default=False)  # écran « Où habitez-vous ? » vu

    def __str__(self):
        return f"Habitant {self.user}"

    @classmethod
    def de(cls, user):
        return cls.objects.get_or_create(user=user)[0]


class Notification(models.Model):
    """Un message dans la cloche du citoyen."""

    TYPES = [
        ("signalement", "Nouveau signalement"),
        ("statut", "Suivi de mon signalement"),
        ("soutien", "Signalement soutenu"),
        ("annonce", "Message de la ville"),
        ("sondage", "Résultat d'un sondage"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    type = models.CharField(max_length=20, choices=TYPES)
    titre = models.CharField(max_length=160)
    message = models.CharField(max_length=300, blank=True)
    url = models.CharField(max_length=200, blank=True)
    icone = models.CharField(max_length=20, blank=True)  # catégorie du signalement, pour l'icône
    nombre = models.PositiveIntegerField(default=1)  # notifications regroupées (« 5 nouveaux signalements »)
    groupe = models.CharField(max_length=40, blank=True)
    silencieuse = models.BooleanField(default=False)  # arrivée pendant la nuit calme : pas de bulle à l'écran
    lu = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["user", "lu"])]

    def __str__(self):
        return self.titre


class Sondage(models.Model):
    """Sondage publié dans le salon d'un quartier par un voisin ou la Mairie. Vote anonyme, un seul par personne."""

    DUREES = [(1, "1 jour"), (3, "3 jours"), (7, "1 semaine")]
    MIN_CHOIX, MAX_CHOIX = 2, 6

    quartier = models.ForeignKey(Quartier, on_delete=models.CASCADE, related_name="sondages")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="sondages")
    question = models.CharField(max_length=150)
    officiel = models.BooleanField(default=False)
    fin = models.DateTimeField()
    ferme_le = models.DateTimeField(null=True, blank=True)  # fermé avant la date de fin
    supprime = models.BooleanField(default=False)
    resultat_publie = models.BooleanField(default=False)  # carte 🏆 et notifications déjà envoyées
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.question

    @property
    def ouvert(self):
        from django.utils import timezone

        return not self.supprime and self.ferme_le is None and self.fin > timezone.now()


class Choix(models.Model):
    sondage = models.ForeignKey(Sondage, on_delete=models.CASCADE, related_name="choix")
    texte = models.CharField(max_length=80)
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "pk"]

    def __str__(self):
        return self.texte


class Vote(models.Model):
    sondage = models.ForeignKey(Sondage, on_delete=models.CASCADE, related_name="votes")
    choix = models.ForeignKey(Choix, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes_sondage")

    class Meta:
        unique_together = [("sondage", "user")]


class Message(models.Model):
    """Un message dans le salon d'un quartier : texte d'un voisin, signalement partagé, carte de suivi, sondage."""

    TYPES = [
        ("texte", "Message"),
        ("signalement", "Signalement partagé"),
        ("statut", "Suivi d'un signalement"),
        ("sondage", "Sondage"),
        ("resultat", "Résultat d'un sondage"),
    ]
    MAX = 500

    quartier = models.ForeignKey(Quartier, on_delete=models.CASCADE, related_name="messages")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)  # vide = message automatique
    type = models.CharField(max_length=12, choices=TYPES, default="texte")
    texte = models.CharField(max_length=MAX, blank=True)
    signalement = models.ForeignKey("infrastructures.Signalement", on_delete=models.SET_NULL, null=True, blank=True, related_name="messages")
    sondage = models.ForeignKey(Sondage, on_delete=models.CASCADE, null=True, blank=True, related_name="messages")
    reponse_a = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="reponses")
    officiel = models.BooleanField(default=False)  # écrit par la Mairie
    supprime = models.BooleanField(default=False)  # retiré par son auteur ou la modération
    signale_par = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="messages_signales")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return f"{self.quartier} · {self.texte[:40] or self.get_type_display()}"


class LectureSalon(models.Model):
    """Dernier message lu par un habitant dans un salon : sert au compteur de non lus."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lectures_salon")
    quartier = models.ForeignKey(Quartier, on_delete=models.CASCADE, related_name="lectures")
    dernier_lu = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("user", "quartier")]


class Annonce(models.Model):
    """Message de la ville aux habitants d'un quartier (ou de toute la ville)."""

    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    quartier = models.ForeignKey(Quartier, on_delete=models.SET_NULL, null=True, blank=True, related_name="annonces")  # vide = toute la ville
    titre = models.CharField(max_length=120)
    message = models.CharField(max_length=300, blank=True)
    destinataires = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.titre
