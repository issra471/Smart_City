"""Services métier du module Marché local."""
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count

from .conf import TRUSTED_SELLER_MIN_RATING, TRUSTED_SELLER_MIN_SALES
from .models import AvisVendeur, Commande, CommandeItem, HistoriqueAdminMarketplace, Produit


def journaliser_action_admin(admin_user, action, cible, motif, produit_id=None):
    """Enregistre une action administrative du Marché local dans le journal en lecture seule."""
    return HistoriqueAdminMarketplace.objects.create(
        admin=admin_user,
        action=action,
        cible=cible[:200],
        produit_id=produit_id,
        motif=motif,
    )


def stats_vendeurs(vendeur_ids):
    """Calcule en lot la note moyenne, le nombre d'avis, les ventes remises et le badge Vendeur de confiance."""
    ids = list(set(vendeur_ids))
    if not ids:
        return {}

    avis_agg = {
        row["vendeur_id"]: {
            "note_moyenne": round(float(row["avg_note"]), 1) if row["avg_note"] is not None else None,
            "nb_avis": row["cnt"],
        }
        for row in AvisVendeur.objects.filter(vendeur_id__in=ids)
        .values("vendeur_id")
        .annotate(avg_note=Avg("note"), cnt=Count("id"))
    }
    ventes_agg = {
        row["vendeur_id"]: row["cnt"]
        for row in Commande.objects.filter(vendeur_id__in=ids, statut="remise")
        .values("vendeur_id")
        .annotate(cnt=Count("id"))
    }

    result = {}
    for vid in ids:
        a = avis_agg.get(vid, {"note_moyenne": None, "nb_avis": 0})
        nb_ventes = ventes_agg.get(vid, 0)
        moy = a["note_moyenne"]
        confiance = (
            nb_ventes >= TRUSTED_SELLER_MIN_SALES
            and moy is not None
            and moy >= TRUSTED_SELLER_MIN_RATING
        )
        result[vid] = {
            "note_moyenne": moy,
            "nb_avis": a["nb_avis"],
            "nb_ventes_remises": nb_ventes,
            "vendeur_confiance": confiance,
        }
    return result


def restituer_stock_commande(commande):
    """Restitue le stock des produits d'une commande annulée ou refusée."""
    lignes = list(commande.lignes.select_related("produit").all())
    product_ids = [l.produit_id for l in lignes if l.produit_id is not None]
    if not product_ids:
        return

    locked = {
        p.pk: p for p in Produit.objects.select_for_update().filter(pk__in=product_ids)
    }
    for ligne in lignes:
        p = locked.get(ligne.produit_id)
        if not p:
            continue
        p.quantite += ligne.quantite
        update_fields = ["quantite"]
        # Si le produit était passé à « Vendu » (rupture) et n'est pas retiré par l'admin, il redevient disponible
        if p.statut == "vendu" and p.quantite > 0:
            p.statut = "disponible"
            update_fields.append("statut")
        p.save(update_fields=update_fields)


def creer_commandes_depuis_panier(acheteur, items, locked_products, mode_remise, adresse_livraison=""):
    """Crée une commande par vendeur à partir des articles du panier et met à jour les stocks."""
    groupes = defaultdict(list)
    for item in items:
        p = locked_products[item.produit_id]
        groupes[p.vendeur_id].append((item, p))

    commandes = []
    for vendeur_id, pairs in groupes.items():
        commande = Commande.objects.create(
            acheteur=acheteur,
            vendeur_id=vendeur_id,
            mode_remise=mode_remise,
            adresse_livraison=adresse_livraison if mode_remise == "livraison" else "",
            statut="en_attente",
            total=Decimal("0.00"),
        )
        total = Decimal("0.00")
        for item, p in pairs:
            CommandeItem.objects.create(
                commande=commande,
                produit=p,
                titre_produit=p.titre,
                unite=p.unite,
                prix_unitaire=p.prix,
                quantite=item.quantite,
            )
            total += p.prix * item.quantite

            p.quantite -= item.quantite
            update_fields = ["quantite"]
            if p.quantite == 0 and p.statut == "disponible":
                p.statut = "vendu"
                update_fields.append("statut")
            p.save(update_fields=update_fields)

        commande.total = total
        commande.save(update_fields=["total"])
        commandes.append(commande)

    return commandes
