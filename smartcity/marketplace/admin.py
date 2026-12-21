from django.contrib import admin
from .models import (
    AvisVendeur,
    Commande,
    CommandeItem,
    EstimationPrix,
    Favori,
    HistoriqueAdminMarketplace,
    Panier,
    PanierItem,
    Produit,
    SignalementProduit,
)

admin.site.register(Produit)
admin.site.register(Panier)
admin.site.register(PanierItem)
admin.site.register(Commande)
admin.site.register(CommandeItem)
admin.site.register(AvisVendeur)
admin.site.register(Favori)
admin.site.register(SignalementProduit)
admin.site.register(HistoriqueAdminMarketplace)
admin.site.register(EstimationPrix)
