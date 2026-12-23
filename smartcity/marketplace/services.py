"""Services métier du module Marché local."""
import logging
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count
from django.utils import timezone

from .conf import TRUSTED_SELLER_MIN_RATING, TRUSTED_SELLER_MIN_SALES
from .models import (
    AvisVendeur,
    Commande,
    CommandeItem,
    EstimationPrix,
    HistoriqueAdminMarketplace,
    Produit,
)

logger = logging.getLogger(__name__)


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


# ------------------------------------------------------------------ IA Estimation de prix


def _to_decimal_or_none(val):
    if val is None:
        return None
    try:
        return Decimal(f"{float(val):.2f}")
    except (TypeError, ValueError):
        return None


def evaluer_et_enregistrer_estimation(produit):
    """Recalcule côté serveur l'estimation de prix et l'alerte éventuelle pour `produit`.

    Ne lève JAMAIS d'exception afin que la publication/modification d'un produit
    ne puisse jamais échouer à cause du modèle ML.
    """
    try:
        from .ml.predictor import estimer_prix, evaluer_alerte_prix

        est = estimer_prix(
            titre=produit.titre,
            description=produit.description,
            categorie=produit.categorie,
            quantite=produit.quantite,
            unite=produit.unite,
            bio=produit.est_bio,
        )
        statut_alerte, ecart_pct = evaluer_alerte_prix(produit.prix, est)

        existant = EstimationPrix.objects.filter(produit=produit).first()
        # On ne réinitialise la décision admin que si une nouvelle alerte apparaît ou change de nature
        reset_admin = (
            statut_alerte in ("eleve", "bas")
            and (existant is None or existant.statut_alerte != statut_alerte or existant.prix_saisi != produit.prix)
        )

        defaults = {
            "prix_saisi": produit.prix,
            "prix_estime": _to_decimal_or_none(est.get("prix_estime")),
            "borne_basse": _to_decimal_or_none(est.get("prix_bas")),
            "borne_haute": _to_decimal_or_none(est.get("prix_haut")),
            "ecart_pct": ecart_pct,
            "statut_estimation": est.get("statut", "indisponible"),
            "statut_alerte": statut_alerte,
            "quantite_estimee": est.get("quantite_estimee"),
            "unite_estimee": str(est.get("unite_estimee") or "")[:10],
            "version_modele": str(est.get("version_modele") or "")[:40],
        }
        if reset_admin or existant is None:
            defaults["vue_par_admin"] = False
            defaults["decision_admin"] = "en_attente"
            defaults["traite_par"] = None
            defaults["date_decision"] = None

        obj, _ = EstimationPrix.objects.update_or_create(produit=produit, defaults=defaults)
        return obj
    except Exception as exc:
        logger.error("Échec de l'enregistrement d'EstimationPrix pour produit=%s : %s", getattr(produit, "pk", None), exc.__class__.__name__)
        return None


def traiter_alerte_prix(estimation, admin_user, decision, motif=""):
    """Enregistre la décision admin sur une alerte de prix suspect.

    - decision='ignorer' : marque l'alerte comme vue/ignorée.
    - decision='retirer' : réutilise la logique de retrait existante (statut='retire' + journalisation).
    """
    now = timezone.now()
    motif_clean = str(motif or "").strip()
    with transaction.atomic():
        if decision == "ignorer":
            estimation.vue_par_admin = True
            estimation.decision_admin = "ignoree"
            estimation.traite_par = admin_user
            estimation.date_decision = now
            estimation.save(update_fields=["vue_par_admin", "decision_admin", "traite_par", "date_decision"])
            return estimation

        if decision == "retirer":
            p = estimation.produit
            if p.statut != "retire":
                p.statut = "retire"
                p.motif_retrait = motif_clean
                p.save(update_fields=["statut", "motif_retrait"])
                journaliser_action_admin(
                    admin_user,
                    "retrait_produit",
                    p.titre,
                    motif_clean,
                    produit_id=p.pk,
                )
            estimation.vue_par_admin = True
            estimation.decision_admin = "retire"
            estimation.traite_par = admin_user
            estimation.date_decision = now
            estimation.save(update_fields=["vue_par_admin", "decision_admin", "traite_par", "date_decision"])
            return estimation

    raise ValueError("Décision invalide.")
