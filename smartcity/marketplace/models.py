from decimal import Decimal

from django.conf import settings
from django.db import models


class Produit(models.Model):
    CATEGORIES = [
        ("alimentaire", "Alimentaire"),
        ("artisanat", "Artisanat"),
        ("vetements", "Vêtements"),
        ("services", "Services"),
        ("autre", "Autre"),
    ]
    STATUTS = [
        ("disponible", "Disponible"),
        ("vendu", "Vendu"),
        ("retire", "Retiré"),
    ]
    UNITES = [
        ("piece", "Pièce"),
        ("kg", "Kg"),
        ("litre", "Litre"),
        ("g", "Gramme"),
        ("m", "Mètre"),
        ("lot", "Lot"),
    ]

    vendeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="produits")
    titre = models.CharField(max_length=150)
    description = models.TextField()
    categorie = models.CharField(max_length=20, choices=CATEGORIES, default="autre")
    prix = models.DecimalField(max_digits=8, decimal_places=2)
    quantite = models.PositiveIntegerField("Quantité disponible", default=1)
    unite = models.CharField("Unité", max_length=10, choices=UNITES, default="piece")
    statut = models.CharField(max_length=12, choices=STATUTS, default="disponible")
    est_bio = models.BooleanField("Produit bio", default=False)
    telephone = models.CharField("Téléphone de contact", max_length=20, blank=True)
    image = models.ImageField(upload_to="produits/", blank=True)
    motif_retrait = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.titre

    def modifiable_par(self, user):
        return user == self.vendeur and self.statut != "retire"

    def supprimable_par(self, user):
        return self.modifiable_par(user) or user.is_staff

    @property
    def en_rupture(self):
        return self.quantite == 0

    @property
    def card_image(self):
        return self.image.url if self.image else None

    @property
    def card_title(self):
        return self.titre

    @property
    def card_meta(self):
        return f"{self.prix} DT · {self.vendeur.username}"

    @property
    def card_text(self):
        return self.description


class Panier(models.Model):
    """Panier d'un citoyen : un seul panier actif par utilisateur."""
    citoyen = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="panier")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Panier de {self.citoyen}"

    def total(self):
        return sum((item.sous_total() for item in self.items.select_related("produit").all()), Decimal("0.00"))

    def vider(self):
        self.items.all().delete()


class PanierItem(models.Model):
    """Un produit dans le panier avec la quantité souhaitée."""
    panier = models.ForeignKey(Panier, on_delete=models.CASCADE, related_name="items")
    produit = models.ForeignKey(Produit, on_delete=models.CASCADE, related_name="panier_items")
    quantite = models.PositiveIntegerField(default=1)

    class Meta:
        unique_together = [("panier", "produit")]

    def __str__(self):
        return f"{self.quantite}× {self.produit.titre}"

    def sous_total(self):
        return self.quantite * self.produit.prix


class Commande(models.Model):
    """Commande passée par un citoyen auprès d'un vendeur."""

    MODES_REMISE = [
        ("retrait", "Retrait sur place"),
        ("livraison", "Livraison"),
    ]
    STATUTS = [
        ("en_attente", "En attente"),
        ("confirmee", "Confirmée"),
        ("remise", "Remise"),
        ("annulee", "Annulée"),
    ]

    acheteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="commandes_achats",
    )
    vendeur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="commandes_ventes",
    )
    mode_remise = models.CharField("Mode de remise", max_length=20, choices=MODES_REMISE, default="retrait")
    adresse_livraison = models.CharField("Adresse de livraison", max_length=255, blank=True)
    statut = models.CharField(max_length=20, choices=STATUTS, default="en_attente")
    motif_annulation = models.CharField(max_length=255, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Commande #{self.pk} ({self.acheteur} -> {self.vendeur})"


class CommandeItem(models.Model):
    """Ligne d'une commande : prix et quantité figés au moment de l'achat."""

    commande = models.ForeignKey(Commande, on_delete=models.CASCADE, related_name="lignes")
    produit = models.ForeignKey(
        Produit,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lignes_commandes",
    )
    titre_produit = models.CharField(max_length=150)
    unite = models.CharField(max_length=10, choices=Produit.UNITES, default="piece")
    prix_unitaire = models.DecimalField(max_digits=8, decimal_places=2)
    quantite = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.quantite}× {self.titre_produit}"

    def sous_total(self):
        return self.prix_unitaire * self.quantite


class AvisVendeur(models.Model):
    """Avis et note (1 à 5) laissés par l'acheteur sur une commande remise."""

    commande = models.OneToOneField(Commande, on_delete=models.CASCADE, related_name="avis")
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="avis_donnes",
    )
    vendeur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="avis_recus",
    )
    note = models.PositiveSmallIntegerField()
    commentaire = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Avis {self.note}/5 sur {self.vendeur} (Commande #{self.commande_id})"


class Favori(models.Model):
    """Produit mis en favori par un citoyen (unicité utilisateur + produit)."""

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="favoris_marketplace",
    )
    produit = models.ForeignKey(
        Produit,
        on_delete=models.CASCADE,
        related_name="favoris",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["utilisateur", "produit"], name="unique_favori_user_produit")
        ]

    def __str__(self):
        return f"{self.utilisateur} ♥ {self.produit}"


class SignalementProduit(models.Model):
    """Signalement propre au Marché local (indépendant du module Infrastructures)."""

    MOTIFS = [
        ("faux_bio", "Faux bio"),
        ("prix_abusif", "Prix abusif"),
        ("contenu_inapproprie", "Contenu inapproprié"),
    ]
    STATUTS = [
        ("en_attente", "En attente"),
        ("traite", "Traité"),
        ("rejete", "Rejeté"),
    ]

    produit = models.ForeignKey(
        Produit,
        on_delete=models.CASCADE,
        related_name="signalements",
    )
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="signalements_marketplace",
    )
    motif = models.CharField(max_length=30, choices=MOTIFS)
    commentaire = models.TextField(blank=True)
    statut = models.CharField(max_length=20, choices=STATUTS, default="en_attente")
    motif_decision = models.CharField(max_length=255, blank=True)
    traite_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="signalements_marketplace_traites",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["produit", "auteur"], name="unique_signalement_produit_auteur")
        ]

    def __str__(self):
        return f"Signalement #{self.pk} ({self.get_motif_display()}) sur {self.produit}"


class HistoriqueAdminMarketplace(models.Model):
    """Journal en lecture seule des actions administratives du Marché local."""

    ACTIONS = [
        ("retrait_produit", "Retrait de produit"),
        ("retrait_signalement", "Retrait suite à signalement"),
        ("rejet_signalement", "Rejet de signalement"),
    ]

    admin = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="historique_marketplace",
    )
    action = models.CharField(max_length=30, choices=ACTIONS)
    cible = models.CharField(max_length=200)
    produit_id = models.PositiveIntegerField(null=True, blank=True)
    motif = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.get_action_display()}] {self.cible}"


class EstimationPrix(models.Model):
    """Estimation IA du prix et alerte éventuelle, dans une table séparée de Produit."""

    STATUTS_ESTIMATION = [
        ("ok", "Estimation fiable"),
        ("mode_degrade", "Mode dégradé (baseline)"),
        ("pas_assez_de_donnees", "Pas assez de données"),
        ("indisponible", "Modèle indisponible"),
    ]
    STATUTS_ALERTE = [
        ("aucune", "Aucune alerte"),
        ("eleve", "Prix élevé suspect"),
        ("bas", "Prix anormalement bas"),
    ]
    DECISIONS_ADMIN = [
        ("en_attente", "En attente"),
        ("ignoree", "Alerte ignorée"),
        ("retire", "Produit retiré"),
    ]

    produit = models.OneToOneField(
        Produit,
        on_delete=models.CASCADE,
        related_name="estimation_prix",
    )
    prix_saisi = models.DecimalField(max_digits=8, decimal_places=2)
    prix_estime = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    borne_basse = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    borne_haute = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    ecart_pct = models.FloatField(null=True, blank=True)
    statut_estimation = models.CharField(max_length=25, choices=STATUTS_ESTIMATION, default="indisponible")
    statut_alerte = models.CharField(max_length=10, choices=STATUTS_ALERTE, default="aucune")
    quantite_estimee = models.FloatField(null=True, blank=True)
    unite_estimee = models.CharField(max_length=10, blank=True)
    version_modele = models.CharField(max_length=40, blank=True)
    date = models.DateTimeField(auto_now=True)
    vue_par_admin = models.BooleanField(default=False)
    decision_admin = models.CharField(max_length=15, choices=DECISIONS_ADMIN, default="en_attente")
    traite_par = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="alertes_prix_traitees",
    )
    date_decision = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date"]
        indexes = [models.Index(fields=["statut_alerte", "vue_par_admin"])]

    def __str__(self):
        return f"Estimation {self.produit} ({self.get_statut_alerte_display()})"
