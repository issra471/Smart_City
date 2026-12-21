"""Marché local : les citoyens publient des produits, les autres consultent et contactent le vendeur.

Le vendeur modifie, marque « vendu » ou supprime son annonce.
Les citoyens peuvent ajouter des produits au panier et passer commande.
L'administration retire une annonce inappropriée (avec motif) et voit le tableau de gestion.
"""
import csv
import json

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from accounts.admin_views import StaffRequiredMixin
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso
from .forms import ProduitForm
from .models import (
    AvisVendeur,
    Commande,
    EstimationPrix,
    Favori,
    HistoriqueAdminMarketplace,
    Panier,
    PanierItem,
    Produit,
    SignalementProduit,
)
from .services import (
    creer_commandes_depuis_panier,
    evaluer_et_enregistrer_estimation,
    journaliser_action_admin,
    restituer_stock_commande,
    stats_vendeurs,
    traiter_alerte_prix,
)

User = get_user_model()


def _favoris_ids_for(user, produit_ids):
    if not user.is_authenticated or user.is_staff or not produit_ids:
        return set()
    return set(
        Favori.objects.filter(utilisateur=user, produit_id__in=produit_ids).values_list("produit_id", flat=True)
    )


def produit_payload(p, user, seller_stats=None, favoris_ids=None):
    st = (seller_stats or {}).get(p.vendeur_id)
    if st is None:
        st = stats_vendeurs([p.vendeur_id]).get(p.vendeur_id, {})
    if favoris_ids is not None:
        is_favori = p.pk in favoris_ids
    elif user.is_authenticated and not user.is_staff:
        is_favori = Favori.objects.filter(utilisateur=user, produit=p).exists()
    else:
        is_favori = False
    return {
        "id": p.pk,
        "title": p.titre,
        "description": p.description,
        "category": p.categorie,
        "category_label": p.get_categorie_display(),
        "price": str(p.prix),
        "quantite": p.quantite,
        "unite": p.unite,
        "unite_label": p.get_unite_display(),
        "status": p.statut,
        "status_label": p.get_statut_display(),
        "est_bio": p.est_bio,
        "en_rupture": p.en_rupture,
        "phone": p.telephone,
        "image": p.image.url if p.image else None,
        "author": display_name(p.vendeur),
        "vendeur_id": p.vendeur_id,
        "vendeur_url": reverse("marketplace:vendeur_profil", args=[p.vendeur_id]),
        "vendeur_note": st.get("note_moyenne"),
        "vendeur_nb_avis": st.get("nb_avis", 0),
        "vendeur_confiance": st.get("vendeur_confiance", False),
        "is_favori": is_favori,
        "favori_url": reverse("marketplace:toggle_favori", args=[p.pk]),
        "mine": user.is_authenticated and p.vendeur_id == user.pk,
        "reason": p.motif_retrait,
        "date": iso(p.created_at),
        "url": reverse("marketplace:detail", args=[p.pk]),
    }


def panier_payload(user):
    """Retourne les données du panier de l'utilisateur."""
    if not user.is_authenticated:
        return {"items": [], "total": "0.00", "count": 0}
    panier, _ = Panier.objects.get_or_create(citoyen=user)
    items = list(panier.items.select_related("produit").all())
    items_data = []
    for item in items:
        p = item.produit
        items_data.append({
            "id": item.pk,
            "produit_id": p.pk,
            "title": p.titre,
            "price": str(p.prix),
            "quantite": item.quantite,
            "unite": p.unite,
            "unite_label": p.get_unite_display(),
            "sous_total": f"{item.sous_total():.2f}",
            "image": p.image.url if p.image else None,
            "url": reverse("marketplace:detail", args=[p.pk]),
            "stock_dispo": p.quantite,
            "status": p.statut,
            "status_label": p.get_statut_display(),
            "en_rupture": p.en_rupture,
            "retirer_url": reverse("marketplace:retirer_du_panier", args=[item.pk]),
            "modifier_url": reverse("marketplace:modifier_quantite", args=[item.pk]),
        })
    return {
        "items": items_data,
        "total": f"{panier.total():.2f}",
        "count": sum(i.quantite for i in items),
    }


# ------------------------------------------------------------------ Citoyens


class ItemList(InertiaMixin, ListView):
    component = "Marketplace/List"

    def get_queryset(self):
        return Produit.objects.select_related("vendeur").exclude(statut="retire")

    def get_props(self, context):
        user = self.request.user
        produits = list(context["object_list"])
        seller_stats = stats_vendeurs([p.vendeur_id for p in produits])
        favoris_ids = _favoris_ids_for(user, [p.pk for p in produits])
        return {
            "items": [produit_payload(p, user, seller_stats=seller_stats, favoris_ids=favoris_ids) for p in produits],
            "categories": [{"value": v, "label": label} for v, label in Produit.CATEGORIES],
            "create_url": reverse("marketplace:create"),
            "manage_url": reverse("marketplace:admin") if user.is_staff else None,
        }


class FormPageMixin(InertiaFormMixin):
    component = "Marketplace/Form"

    def get_props(self, context):
        editing = bool(self.object and self.object.pk)
        return {
            **super().get_props(context),
            "categories": [{"value": v, "label": label} for v, label in Produit.CATEGORIES],
            "unites": [{"value": v, "label": label} for v, label in Produit.UNITES],
            "editing": editing,
            "current_image": self.object.image.url if editing and self.object.image else None,
            "action": self.request.path,
            "cancel_url": reverse("marketplace:detail", args=[self.object.pk]) if editing else reverse("marketplace:list"),
            "estimer_prix_url": reverse("marketplace:estimer_prix"),
        }


class ItemCreate(LoginRequiredMixin, FormPageMixin, CreateView):
    model = Produit
    form_class = ProduitForm

    def form_valid(self, form):
        form.instance.vendeur = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, "Produit publié sur le marché local.")
        estimation = evaluer_et_enregistrer_estimation(self.object)
        if estimation and estimation.statut_alerte == "eleve":
            messages.warning(
                self.request,
                "Votre produit est publié, mais son prix semble élevé par rapport au marché : il sera vérifié par l'administration.",
            )
        elif estimation and estimation.statut_alerte == "bas":
            messages.warning(
                self.request,
                "Votre produit est publié, mais son prix semble anormalement bas par rapport au marché : il sera vérifié par l'administration.",
            )
        return response

    def get_success_url(self):
        return reverse("marketplace:detail", args=[self.object.pk])


class ItemUpdate(LoginRequiredMixin, FormPageMixin, UpdateView):
    model = Produit
    form_class = ProduitForm

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.modifiable_par(self.request.user):
            raise PermissionDenied
        return obj

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Produit modifié.")
        estimation = evaluer_et_enregistrer_estimation(self.object)
        if estimation and estimation.statut_alerte == "eleve":
            messages.warning(
                self.request,
                "Modification enregistrée. Ce prix semble élevé par rapport au marché et sera vérifié par l'administration.",
            )
        elif estimation and estimation.statut_alerte == "bas":
            messages.warning(
                self.request,
                "Modification enregistrée. Ce prix semble anormalement bas par rapport au marché et sera vérifié par l'administration.",
            )
        return response

    def get_success_url(self):
        return reverse("marketplace:detail", args=[self.object.pk])


class ItemDetail(InertiaMixin, DetailView):
    model = Produit
    component = "Marketplace/Detail"

    def get_queryset(self):
        return Produit.objects.select_related("vendeur")

    def get_props(self, context):
        p, user = self.object, self.request.user
        in_cart_qty = 0
        already_reported = False
        if user.is_authenticated and not user.is_staff:
            in_cart_qty = (
                PanierItem.objects.filter(panier__citoyen=user, produit=p)
                .values_list("quantite", flat=True)
                .first()
                or 0
            )
            already_reported = SignalementProduit.objects.filter(produit=p, auteur=user).exists()
        can_report = user.is_authenticated and not user.is_staff and p.vendeur_id != user.pk and p.statut != "retire"
        return {
            "product": produit_payload(p, user),
            "can_edit": p.modifiable_par(user),
            "can_delete": p.supprimable_par(user),
            "can_contact": user.is_authenticated and not user.is_staff and p.vendeur_id != user.pk and p.statut == "disponible",
            "can_add_to_cart": user.is_authenticated and not user.is_staff and p.vendeur_id != user.pk and p.statut == "disponible" and not p.en_rupture,
            "can_report": can_report,
            "already_reported": already_reported,
            "report_url": reverse("marketplace:signaler_produit", args=[p.pk]),
            "motifs_signalement": [{"value": v, "label": l} for v, l in SignalementProduit.MOTIFS],
            "in_cart_qty": in_cart_qty,
            "add_to_cart_url": reverse("marketplace:add_to_cart", args=[p.pk]),
            "edit_url": reverse("marketplace:update", args=[p.pk]),
            "delete_url": reverse("marketplace:delete", args=[p.pk]),
            "mark_sold_url": reverse("marketplace:mark_sold", args=[p.pk]),
            "list_url": reverse("marketplace:admin") if user.is_staff else reverse("marketplace:list"),
        }


@login_required
@require_POST
def supprimer(request, pk):
    p = get_object_or_404(Produit, pk=pk)
    if not p.supprimable_par(request.user):
        raise PermissionDenied
    p.delete()
    messages.success(request, "Produit supprimé.")
    return redirect("marketplace:admin" if request.user.is_staff else "marketplace:list")


@login_required
@require_POST
def mark_sold(request, pk):
    p = get_object_or_404(Produit, pk=pk)
    if p.vendeur != request.user:
        raise PermissionDenied
    if p.statut == "disponible":
        p.statut = "vendu"
        p.save()
        messages.success(request, "Marqué comme vendu.")
    elif p.statut == "vendu":
        p.statut = "disponible"
        p.save()
        messages.success(request, "Remis en vente.")
    return redirect("marketplace:detail", pk=pk)


# ------------------------------------------------------------------ Panier


class PanierView(LoginRequiredMixin, InertiaMixin, TemplateView):
    component = "Marketplace/Panier"

    def get_props(self, context):
        return {
            "panier": panier_payload(self.request.user),
            "passer_commande_url": reverse("marketplace:passer_commande"),
        }


def _extract_quantite(request):
    """Lit la quantité envoyée en FormData/POST ou en JSON (Inertia)."""
    if "quantite" in request.POST:
        return str(request.POST.get("quantite", "")).strip()
    if request.content_type == "application/json" and request.body:
        try:
            payload = json.loads(request.body.decode("utf-8"))
            if isinstance(payload, dict) and "quantite" in payload:
                return str(payload["quantite"]).strip()
        except (ValueError, UnicodeDecodeError):
            pass
    return ""


@login_required
@require_POST
def add_to_cart(request, pk):
    """Ajoute un produit au panier du citoyen avec la quantité demandée."""
    p = get_object_or_404(Produit, pk=pk)
    if p.vendeur == request.user or request.user.is_staff:
        messages.error(request, "Vous ne pouvez pas ajouter votre propre produit au panier.")
        return redirect("marketplace:detail", pk=pk)
    if p.statut != "disponible" or p.en_rupture:
        messages.error(request, "Ce produit est en rupture de stock ou indisponible.")
        return redirect("marketplace:detail", pk=pk)

    raw_qte = _extract_quantite(request)
    if not raw_qte.isdigit():
        messages.error(request, "Quantité invalide.")
        return redirect("marketplace:detail", pk=pk)
    qte = int(raw_qte)
    if qte < 1:
        messages.error(request, "La quantité doit être au moins 1.")
        return redirect("marketplace:detail", pk=pk)

    if qte > p.quantite:
        messages.error(request, f"Stock insuffisant. Seulement {p.quantite} {p.get_unite_display()} disponible(s).")
        return redirect("marketplace:detail", pk=pk)

    panier, _ = Panier.objects.get_or_create(citoyen=request.user)
    item, created = PanierItem.objects.get_or_create(panier=panier, produit=p, defaults={"quantite": qte})
    if not created:
        new_qte = item.quantite + qte
        if new_qte > p.quantite:
            messages.error(request, f"Stock insuffisant. Vous avez déjà {item.quantite} dans votre panier.")
            return redirect("marketplace:detail", pk=pk)
        item.quantite = new_qte
        item.save()

    messages.success(request, f"« {p.titre} » ajouté au panier ({qte} {p.get_unite_display()}).")
    return redirect("marketplace:detail", pk=pk)


@login_required
@require_POST
def retirer_du_panier(request, item_pk):
    """Retire un article du panier."""
    panier, _ = Panier.objects.get_or_create(citoyen=request.user)
    item = get_object_or_404(PanierItem, pk=item_pk, panier=panier)
    titre = item.produit.titre
    item.delete()
    messages.success(request, f"« {titre} » retiré du panier.")
    return redirect("marketplace:panier")


@login_required
@require_POST
def modifier_quantite(request, item_pk):
    """Modifie la quantité d'un article dans le panier."""
    panier, _ = Panier.objects.get_or_create(citoyen=request.user)
    item = get_object_or_404(PanierItem, pk=item_pk, panier=panier)
    raw_qte = _extract_quantite(request)
    if not raw_qte.isdigit():
        messages.error(request, "Quantité invalide.")
        return redirect("marketplace:panier")
    qte = int(raw_qte)
    if qte < 1:
        messages.error(request, "La quantité doit être au moins 1.")
        return redirect("marketplace:panier")

    if item.produit.statut != "disponible" or item.produit.quantite == 0:
        messages.error(request, f"« {item.produit.titre} » est en rupture de stock.")
        return redirect("marketplace:panier")

    if qte > item.produit.quantite:
        messages.error(request, f"Stock insuffisant. Seulement {item.produit.quantite} disponible(s).")
        return redirect("marketplace:panier")

    item.quantite = qte
    item.save()
    return redirect("marketplace:panier")


def _extract_payload(request):
    """Lit les données envoyées en POST ou JSON (Inertia)."""
    if request.POST:
        return request.POST
    if request.content_type == "application/json" and request.body:
        try:
            data = json.loads(request.body.decode("utf-8"))
            if isinstance(data, dict):
                return data
        except (ValueError, UnicodeDecodeError):
            pass
    return {}


@login_required
@require_POST
def passer_commande(request):
    """Passe la commande : crée une commande par vendeur, réduit les stocks et vide le panier."""
    if request.user.is_staff:
        raise PermissionDenied

    data = _extract_payload(request)
    mode_remise = str(data.get("mode_remise") or "retrait").strip()
    adresse_livraison = str(data.get("adresse_livraison") or "").strip()

    if mode_remise not in ("retrait", "livraison"):
        messages.error(request, "Mode de remise invalide.")
        return redirect("marketplace:panier")
    if mode_remise == "livraison" and len(adresse_livraison) < 5:
        messages.error(request, "Veuillez indiquer une adresse de livraison valide (5 caractères minimum).")
        return redirect("marketplace:panier")

    with transaction.atomic():
        panier, _ = Panier.objects.get_or_create(citoyen=request.user)
        items = list(panier.items.select_related("produit").all())

        if not items:
            messages.error(request, "Votre panier est vide.")
            return redirect("marketplace:panier")

        product_ids = [item.produit_id for item in items]
        locked_products = {
            p.pk: p for p in Produit.objects.select_for_update().filter(pk__in=product_ids)
        }

        for item in items:
            p = locked_products.get(item.produit_id)
            if not p or p.statut != "disponible" or p.quantite == 0:
                messages.error(request, f"« {item.produit.titre} » n'est plus disponible (rupture de stock).")
                return redirect("marketplace:panier")
            if p.vendeur_id == request.user.pk:
                messages.error(request, f"Vous ne pouvez pas commander votre propre produit (« {p.titre} »).")
                return redirect("marketplace:panier")
            if item.quantite > p.quantite:
                messages.error(
                    request,
                    f"Stock insuffisant pour « {p.titre} » ({p.quantite} disponible(s)).",
                )
                return redirect("marketplace:panier")

        commandes = creer_commandes_depuis_panier(
            request.user,
            items,
            locked_products,
            mode_remise=mode_remise,
            adresse_livraison=adresse_livraison,
        )
        panier.vider()

    if len(commandes) > 1:
        messages.success(
            request,
            f"{len(commandes)} commandes ont été passées avec succès (une par vendeur) ! Votre panier a été vidé.",
        )
    else:
        messages.success(request, "Votre commande a été passée avec succès ! Votre panier a été vidé.")
    return redirect("marketplace:panier")


# ------------------------------------------------------------------ Commandes & Ventes


def commande_payload(c):
    lignes = []
    for l in c.lignes.all():
        lignes.append({
            "id": l.pk,
            "produit_id": l.produit_id,
            "titre": l.titre_produit,
            "unite_label": l.get_unite_display(),
            "prix_unitaire": str(l.prix_unitaire),
            "quantite": l.quantite,
            "sous_total": f"{l.sous_total():.2f}",
            "produit_url": reverse("marketplace:detail", args=[l.produit_id]) if l.produit_id else None,
        })
    try:
        avis_obj = c.avis
    except AvisVendeur.DoesNotExist:
        avis_obj = None
    return {
        "id": c.pk,
        "statut": c.statut,
        "statut_label": c.get_statut_display(),
        "mode_remise": c.mode_remise,
        "mode_remise_label": c.get_mode_remise_display(),
        "adresse_livraison": c.adresse_livraison,
        "motif_annulation": c.motif_annulation,
        "total": f"{c.total:.2f}",
        "date": iso(c.created_at),
        "updated_at": iso(c.updated_at),
        "acheteur": display_name(c.acheteur),
        "vendeur": display_name(c.vendeur),
        "vendeur_id": c.vendeur_id,
        "vendeur_url": reverse("marketplace:vendeur_profil", args=[c.vendeur_id]),
        "lignes": lignes,
        "avis": {
            "note": avis_obj.note,
            "commentaire": avis_obj.commentaire,
            "date": iso(avis_obj.created_at),
        } if avis_obj else None,
        "can_review": c.statut == "remise" and avis_obj is None,
        "avis_url": reverse("marketplace:laisser_avis", args=[c.pk]),
        "annuler_url": reverse("marketplace:annuler_commande", args=[c.pk]),
        "confirmer_url": reverse("marketplace:confirmer_commande", args=[c.pk]),
        "refuser_url": reverse("marketplace:refuser_commande", args=[c.pk]),
        "remettre_url": reverse("marketplace:remettre_commande", args=[c.pk]),
    }


class MesCommandesView(LoginRequiredMixin, InertiaMixin, ListView):
    component = "Marketplace/Commandes"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Commande.objects.filter(acheteur=self.request.user)
            .select_related("acheteur", "vendeur", "avis")
            .prefetch_related("lignes__produit")
        )

    def get_props(self, context):
        return {
            "commandes": [commande_payload(c) for c in context["object_list"]],
            "statuts": [{"value": v, "label": l} for v, l in Commande.STATUTS],
        }


class MesVentesView(LoginRequiredMixin, InertiaMixin, ListView):
    component = "Marketplace/Ventes"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Commande.objects.filter(vendeur=self.request.user)
            .select_related("acheteur", "vendeur")
            .prefetch_related("lignes__produit")
        )

    def get_props(self, context):
        return {
            "ventes": [commande_payload(c) for c in context["object_list"]],
            "statuts": [{"value": v, "label": l} for v, l in Commande.STATUTS],
        }


@login_required
@require_POST
def annuler_commande(request, pk):
    """L'acheteur annule une commande encore « En attente » et restitue le stock."""
    if request.user.is_staff:
        raise PermissionDenied
    with transaction.atomic():
        c = get_object_or_404(Commande.objects.select_for_update(), pk=pk)
        if c.acheteur_id != request.user.pk:
            raise PermissionDenied
        if c.statut != "en_attente":
            messages.error(request, "Seule une commande en attente peut être annulée.")
            return redirect("marketplace:mes_commandes")
        c.statut = "annulee"
        c.motif_annulation = "Annulée par l'acheteur"
        c.save(update_fields=["statut", "motif_annulation", "updated_at"])
        restituer_stock_commande(c)
    messages.success(request, f"Commande #{c.pk} annulée et stock restitué.")
    return redirect("marketplace:mes_commandes")


@login_required
@require_POST
def confirmer_commande(request, pk):
    """Le vendeur confirme une commande en attente."""
    if request.user.is_staff:
        raise PermissionDenied
    c = get_object_or_404(Commande, pk=pk)
    if c.vendeur_id != request.user.pk:
        raise PermissionDenied
    if c.statut != "en_attente":
        messages.error(request, "Cette commande ne peut plus être confirmée.")
        return redirect("marketplace:mes_ventes")
    c.statut = "confirmee"
    c.save(update_fields=["statut", "updated_at"])
    messages.success(request, f"Commande #{c.pk} confirmée.")
    return redirect("marketplace:mes_ventes")


@login_required
@require_POST
def refuser_commande(request, pk):
    """Le vendeur refuse une commande (en attente ou confirmée) et restitue le stock."""
    if request.user.is_staff:
        raise PermissionDenied
    data = _extract_payload(request)
    motif = str(data.get("motif") or "").strip()
    with transaction.atomic():
        c = get_object_or_404(Commande.objects.select_for_update(), pk=pk)
        if c.vendeur_id != request.user.pk:
            raise PermissionDenied
        if c.statut not in ("en_attente", "confirmee"):
            messages.error(request, "Cette commande ne peut plus être refusée.")
            return redirect("marketplace:mes_ventes")
        c.statut = "annulee"
        c.motif_annulation = motif or "Refusée par le vendeur"
        c.save(update_fields=["statut", "motif_annulation", "updated_at"])
        restituer_stock_commande(c)
    messages.success(request, f"Commande #{c.pk} refusée et stock restitué.")
    return redirect("marketplace:mes_ventes")


@login_required
@require_POST
def remettre_commande(request, pk):
    """Le vendeur marque une commande confirmée comme remise."""
    if request.user.is_staff:
        raise PermissionDenied
    c = get_object_or_404(Commande, pk=pk)
    if c.vendeur_id != request.user.pk:
        raise PermissionDenied
    if c.statut != "confirmee":
        messages.error(request, "La commande doit d'abord être confirmée avant d'être marquée remise.")
        return redirect("marketplace:mes_ventes")
    c.statut = "remise"
    c.save(update_fields=["statut", "updated_at"])
    messages.success(request, f"Commande #{c.pk} marquée comme remise.")
    return redirect("marketplace:mes_ventes")


@login_required
@require_POST
def laisser_avis(request, pk):
    """L'acheteur laisse une note (1-5) et un commentaire optionnel sur une commande remise."""
    if request.user.is_staff:
        raise PermissionDenied
    c = get_object_or_404(Commande, pk=pk)
    if c.acheteur_id != request.user.pk or c.vendeur_id == request.user.pk:
        raise PermissionDenied
    if c.statut != "remise":
        messages.error(request, "Vous ne pouvez laisser un avis que sur une commande remise.")
        return redirect("marketplace:mes_commandes")
    if AvisVendeur.objects.filter(commande=c).exists():
        messages.error(request, "Vous avez déjà laissé un avis pour cette commande.")
        return redirect("marketplace:mes_commandes")

    data = _extract_payload(request)
    raw_note = str(data.get("note") or "").strip()
    if not raw_note.isdigit() or not (1 <= int(raw_note) <= 5):
        messages.error(request, "La note doit être comprise entre 1 et 5 étoiles.")
        return redirect("marketplace:mes_commandes")
    commentaire = str(data.get("commentaire") or "").strip()

    AvisVendeur.objects.create(
        commande=c,
        auteur=request.user,
        vendeur=c.vendeur,
        note=int(raw_note),
        commentaire=commentaire,
    )
    messages.success(request, "Merci pour votre avis sur le vendeur !")
    return redirect("marketplace:mes_commandes")


class VendeurProfilView(InertiaMixin, DetailView):
    model = User
    component = "Marketplace/Vendeur"

    def get_props(self, context):
        vendeur = self.object
        user = self.request.user
        st = stats_vendeurs([vendeur.pk]).get(vendeur.pk, {})
        produits = list(
            Produit.objects.filter(vendeur=vendeur)
            .exclude(statut="retire")
            .select_related("vendeur")
        )
        favoris_ids = _favoris_ids_for(user, [p.pk for p in produits])
        avis_list = [
            {
                "id": a.pk,
                "auteur": display_name(a.auteur),
                "note": a.note,
                "commentaire": a.commentaire,
                "date": iso(a.created_at),
            }
            for a in AvisVendeur.objects.filter(vendeur=vendeur).select_related("auteur")
        ]
        return {
            "vendeur": {
                "id": vendeur.pk,
                "name": display_name(vendeur),
                "date_joined": iso(vendeur.date_joined),
                "note_moyenne": st.get("note_moyenne"),
                "nb_avis": st.get("nb_avis", 0),
                "nb_ventes_remises": st.get("nb_ventes_remises", 0),
                "vendeur_confiance": st.get("vendeur_confiance", False),
            },
            "produits": [produit_payload(p, user, seller_stats={vendeur.pk: st}, favoris_ids=favoris_ids) for p in produits],
            "avis": avis_list,
        }


# ------------------------------------------------------------------ Favoris


@login_required
@require_POST
def toggle_favori(request, pk):
    """Ajoute ou retire un produit des favoris du citoyen."""
    if request.user.is_staff:
        raise PermissionDenied
    p = get_object_or_404(Produit.objects.exclude(statut="retire"), pk=pk)
    fav = Favori.objects.filter(utilisateur=request.user, produit=p).first()
    if fav:
        fav.delete()
        messages.success(request, f"« {p.titre} » retiré de vos favoris.")
    else:
        Favori.objects.get_or_create(utilisateur=request.user, produit=p)
        messages.success(request, f"« {p.titre} » ajouté à vos favoris.")
    referer = request.META.get("HTTP_REFERER", "")
    if referer and "/marketplace/" in referer:
        return redirect(referer)
    return redirect("marketplace:detail", pk=p.pk)


class MesFavorisView(LoginRequiredMixin, InertiaMixin, ListView):
    component = "Marketplace/Favoris"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            Produit.objects.filter(favoris__utilisateur=self.request.user)
            .exclude(statut="retire")
            .select_related("vendeur")
            .order_by("-favoris__created_at")
        )

    def get_props(self, context):
        user = self.request.user
        produits = list(context["object_list"])
        seller_stats = stats_vendeurs([p.vendeur_id for p in produits])
        favoris_ids = {p.pk for p in produits}
        return {
            "items": [produit_payload(p, user, seller_stats=seller_stats, favoris_ids=favoris_ids) for p in produits],
        }


# ------------------------------------------------------------------ Signalements Marketplace


@login_required
@require_POST
def signaler_produit(request, pk):
    """Un citoyen signale un produit du marché local (un seul signalement par produit/auteur)."""
    if request.user.is_staff:
        raise PermissionDenied
    p = get_object_or_404(Produit.objects.exclude(statut="retire"), pk=pk)
    if p.vendeur_id == request.user.pk:
        messages.error(request, "Vous ne pouvez pas signaler votre propre produit.")
        return redirect("marketplace:detail", pk=pk)
    if SignalementProduit.objects.filter(produit=p, auteur=request.user).exists():
        messages.error(request, "Vous avez déjà signalé ce produit.")
        return redirect("marketplace:detail", pk=pk)

    data = _extract_payload(request)
    motif = str(data.get("motif") or "").strip()
    valid_motifs = {v for v, _ in SignalementProduit.MOTIFS}
    if motif not in valid_motifs:
        messages.error(request, "Veuillez choisir un motif de signalement valide.")
        return redirect("marketplace:detail", pk=pk)
    commentaire = str(data.get("commentaire") or "").strip()

    SignalementProduit.objects.create(
        produit=p,
        auteur=request.user,
        motif=motif,
        commentaire=commentaire,
    )
    messages.success(request, "Votre signalement a bien été transmis à l'administration.")
    return redirect("marketplace:detail", pk=pk)


# ------------------------------------------------------------------ Administration


class AdminMarketplace(StaffRequiredMixin, InertiaMixin, ListView):
    component = "Admin/Marketplace"

    def get_queryset(self):
        return Produit.objects.select_related("vendeur")

    def get_props(self, context):
        user = self.request.user
        produits = list(context["object_list"])
        seller_stats = stats_vendeurs([p.vendeur_id for p in produits])
        return {
            "items": [produit_payload(p, user, seller_stats=seller_stats) for p in produits],
            "categories": [{"value": v, "label": label} for v, label in Produit.CATEGORIES],
            "export_produits_url": reverse("marketplace:export_produits_csv"),
            "export_commandes_url": reverse("marketplace:export_commandes_csv"),
            "signalements_url": reverse("marketplace:admin_signalements"),
            "historique_url": reverse("marketplace:admin_historique"),
            "stats_url": reverse("marketplace:admin_stats"),
            "alertes_prix": _alertes_prix_payload(),
            "alertes_prix_count": _alertes_prix_a_verifier_count(),
            "alertes_prix_url": reverse("marketplace:admin_alertes_prix"),
        }


@require_POST
@login_required
def retirer(request, pk):
    """L'admin retire une annonce avec un motif."""
    if not request.user.is_staff:
        raise PermissionDenied
    p = get_object_or_404(Produit, pk=pk)
    motif = request.POST.get("motif", "").strip()
    if len(motif) < 3:
        messages.error(request, "Indiquez un motif de retrait (3 caractères minimum).")
        return redirect("marketplace:admin")
    p.statut = "retire"
    p.motif_retrait = motif
    p.save()
    journaliser_action_admin(request.user, "retrait_produit", p.titre, motif, produit_id=p.pk)
    messages.success(request, f"« {p.titre} » retiré du marché.")
    return redirect("marketplace:admin")


class AdminSignalementsView(StaffRequiredMixin, InertiaMixin, ListView):
    component = "Admin/MarketplaceSignalements"

    def get_queryset(self):
        return SignalementProduit.objects.select_related("produit", "produit__vendeur", "auteur", "traite_par")

    def get_props(self, context):
        items = []
        for s in context["object_list"]:
            items.append({
                "id": s.pk,
                "produit_id": s.produit_id,
                "produit_titre": s.produit.titre,
                "produit_statut": s.produit.statut,
                "produit_url": reverse("marketplace:detail", args=[s.produit_id]),
                "vendeur": display_name(s.produit.vendeur),
                "auteur": display_name(s.auteur),
                "motif": s.motif,
                "motif_label": s.get_motif_display(),
                "commentaire": s.commentaire,
                "statut": s.statut,
                "statut_label": s.get_statut_display(),
                "motif_decision": s.motif_decision,
                "traite_par": display_name(s.traite_par) if s.traite_par else None,
                "date": iso(s.created_at),
                "traiter_url": reverse("marketplace:traiter_signalement", args=[s.pk]),
            })
        return {
            "signalements": items,
            "statuts": [{"value": v, "label": l} for v, l in SignalementProduit.STATUTS],
            "motifs": [{"value": v, "label": l} for v, l in SignalementProduit.MOTIFS],
        }


@login_required
@require_POST
def traiter_signalement(request, pk):
    """L'admin retire le produit signalé ou rejette le signalement (motif obligatoire)."""
    if not request.user.is_staff:
        raise PermissionDenied
    s = get_object_or_404(SignalementProduit.objects.select_related("produit"), pk=pk)
    if s.statut != "en_attente":
        messages.error(request, "Ce signalement a déjà été traité.")
        return redirect("marketplace:admin_signalements")

    data = _extract_payload(request)
    decision = str(data.get("decision") or "").strip()
    motif = str(data.get("motif") or "").strip()
    if decision not in ("retirer", "rejeter"):
        messages.error(request, "Action invalide.")
        return redirect("marketplace:admin_signalements")
    if len(motif) < 3:
        messages.error(request, "Un motif est obligatoire (3 caractères minimum).")
        return redirect("marketplace:admin_signalements")

    with transaction.atomic():
        if decision == "retirer":
            p = s.produit
            if p.statut != "retire":
                p.statut = "retire"
                p.motif_retrait = motif
                p.save(update_fields=["statut", "motif_retrait"])
            s.statut = "traite"
            s.motif_decision = motif
            s.traite_par = request.user
            s.save(update_fields=["statut", "motif_decision", "traite_par", "updated_at"])
            # Traiter les autres signalements en attente sur le même produit
            SignalementProduit.objects.filter(produit=p, statut="en_attente").exclude(pk=s.pk).update(
                statut="traite",
                motif_decision=motif,
                traite_par=request.user,
            )
            journaliser_action_admin(
                request.user,
                "retrait_signalement",
                p.titre,
                motif,
                produit_id=p.pk,
            )
            messages.success(request, f"« {p.titre} » retiré du marché suite au signalement.")
        else:
            s.statut = "rejete"
            s.motif_decision = motif
            s.traite_par = request.user
            s.save(update_fields=["statut", "motif_decision", "traite_par", "updated_at"])
            journaliser_action_admin(
                request.user,
                "rejet_signalement",
                f"Signalement #{s.pk} ({s.produit.titre})",
                motif,
                produit_id=s.produit_id,
            )
            messages.success(request, f"Signalement #{s.pk} rejeté.")

    return redirect("marketplace:admin_signalements")


class AdminHistoriqueView(StaffRequiredMixin, InertiaMixin, ListView):
    component = "Admin/MarketplaceHistorique"

    def get_queryset(self):
        return HistoriqueAdminMarketplace.objects.select_related("admin")

    def get_props(self, context):
        return {
            "entries": [
                {
                    "id": e.pk,
                    "admin": display_name(e.admin) if e.admin else "Admin supprimé",
                    "action": e.action,
                    "action_label": e.get_action_display(),
                    "cible": e.cible,
                    "produit_id": e.produit_id,
                    "motif": e.motif,
                    "date": iso(e.created_at),
                }
                for e in context["object_list"]
            ],
            "actions": [{"value": v, "label": l} for v, l in HistoriqueAdminMarketplace.ACTIONS],
        }


class AdminStatsView(StaffRequiredMixin, InertiaMixin, TemplateView):
    component = "Admin/MarketplaceStats"

    def get_props(self, context):
        total_produits = Produit.objects.count()
        bio_count = Produit.objects.filter(est_bio=True).count()
        bio_pct = round((bio_count / total_produits) * 100, 1) if total_produits else 0.0

        cat_counts = {
            row["categorie"]: row["cnt"]
            for row in Produit.objects.values("categorie").annotate(cnt=Count("id"))
        }
        par_categorie = [
            {"categorie": v, "label": l, "count": cat_counts.get(v, 0)}
            for v, l in Produit.CATEGORIES
        ]

        ventes_par_mois = [
            {
                "mois": row["mois"].strftime("%Y-%m"),
                "label": row["mois"].strftime("%m/%Y"),
                "count": row["cnt"],
                "ca": float(row["ca"] or 0),
            }
            for row in Commande.objects.filter(statut="remise")
            .annotate(mois=TruncMonth("created_at"))
            .values("mois")
            .annotate(cnt=Count("id"), ca=Sum("total"))
            .order_by("mois")
        ]

        top_rows = list(
            Commande.objects.filter(statut="remise")
            .values("vendeur_id", "vendeur__username", "vendeur__first_name", "vendeur__last_name")
            .annotate(nb_ventes=Count("id"), ca=Sum("total"))
            .order_by("-nb_ventes", "-ca")[:10]
        )
        seller_stats = stats_vendeurs([r["vendeur_id"] for r in top_rows])
        top_vendeurs = []
        for r in top_rows:
            full = f"{r['vendeur__first_name']} {r['vendeur__last_name']}".strip()
            st = seller_stats.get(r["vendeur_id"], {})
            top_vendeurs.append({
                "id": r["vendeur_id"],
                "nom": full or r["vendeur__username"],
                "nb_ventes": r["nb_ventes"],
                "ca": float(r["ca"] or 0),
                "note_moyenne": st.get("note_moyenne"),
                "vendeur_confiance": st.get("vendeur_confiance", False),
                "url": reverse("marketplace:vendeur_profil", args=[r["vendeur_id"]]),
            })

        return {
            "resume": {
                "total_produits": total_produits,
                "bio_count": bio_count,
                "bio_pct": bio_pct,
                "total_ventes_remises": Commande.objects.filter(statut="remise").count(),
            },
            "par_categorie": par_categorie,
            "ventes_par_mois": ventes_par_mois,
            "top_vendeurs": top_vendeurs,
            "export_produits_url": reverse("marketplace:export_produits_csv"),
            "export_commandes_url": reverse("marketplace:export_commandes_csv"),
        }


@login_required
def export_produits_csv(request):
    """Exporte la liste des produits en CSV (UTF-8 avec BOM, séparateur ;) pour l'administrateur."""
    if not request.user.is_staff:
        raise PermissionDenied

    qs = Produit.objects.select_related("vendeur").all()
    statut = request.GET.get("status", "").strip()
    categorie = request.GET.get("category", "").strip()
    query = request.GET.get("q", "").strip()
    if statut:
        qs = qs.filter(statut=statut)
    if categorie:
        qs = qs.filter(categorie=categorie)
    if query:
        qs = qs.filter(Q(titre__icontains=query) | Q(vendeur__username__icontains=query))

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="marketplace_produits.csv"'
    response.write("\ufeff")

    writer = csv.writer(response, delimiter=";")
    writer.writerow(["ID", "Titre", "Catégorie", "Prix (DT)", "Quantité", "Unité", "Bio", "Statut", "Vendeur", "Date de création"])
    for p in qs:
        writer.writerow([
            p.pk,
            p.titre,
            p.get_categorie_display(),
            f"{p.prix:.2f}",
            p.quantite,
            p.get_unite_display(),
            "Oui" if p.est_bio else "Non",
            p.get_statut_display(),
            display_name(p.vendeur),
            iso(p.created_at) or "",
        ])
    return response


@login_required
def export_commandes_csv(request):
    """Exporte la liste des commandes en CSV (UTF-8 avec BOM, séparateur ;) pour l'administrateur."""
    if not request.user.is_staff:
        raise PermissionDenied

    qs = Commande.objects.select_related("acheteur", "vendeur").prefetch_related("lignes").all()
    statut = request.GET.get("statut", "").strip()
    if statut:
        qs = qs.filter(statut=statut)

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="marketplace_commandes.csv"'
    response.write("\ufeff")

    writer = csv.writer(response, delimiter=";")
    writer.writerow([
        "ID",
        "Date",
        "Statut",
        "Acheteur",
        "Vendeur",
        "Mode de remise",
        "Adresse de livraison",
        "Articles",
        "Total (DT)",
    ])
    for c in qs:
        articles = " | ".join(f"{l.quantite}x {l.titre_produit} ({l.prix_unitaire} DT)" for l in c.lignes.all())
        writer.writerow([
            c.pk,
            iso(c.created_at) or "",
            c.get_statut_display(),
            display_name(c.acheteur),
            display_name(c.vendeur),
            c.get_mode_remise_display(),
            c.adresse_livraison,
            articles,
            f"{c.total:.2f}",
        ])
    return response


# ------------------------------------------------------------------ IA Estimation de prix & alertes


def _alertes_prix_a_verifier_count():
    """Nombre d'alertes prix encore à vérifier (hors produits déjà retirés par l'administration)."""
    return (
        EstimationPrix.objects.filter(statut_alerte__in=("eleve", "bas"), vue_par_admin=False)
        .exclude(produit__statut="retire")
        .count()
    )


def _alertes_prix_payload(statut_filter="", only_unseen=False):
    """Sérialise les estimations marquées comme prix suspects pour l'administration."""
    qs = (
        EstimationPrix.objects.filter(statut_alerte__in=("eleve", "bas"))
        .select_related("produit", "produit__vendeur", "traite_par")
    )
    if statut_filter in ("eleve", "bas"):
        qs = qs.filter(statut_alerte=statut_filter)
    if only_unseen:
        qs = qs.filter(vue_par_admin=False)
    items = []
    for e in qs:
        p = e.produit
        items.append({
            "id": e.pk,
            "produit_id": p.pk,
            "produit_titre": p.titre,
            "produit_statut": p.statut,
            "produit_statut_label": p.get_statut_display(),
            "produit_url": reverse("marketplace:detail", args=[p.pk]),
            "category_label": p.get_categorie_display(),
            "vendeur": display_name(p.vendeur),
            "prix_saisi": str(e.prix_saisi),
            "prix_estime": str(e.prix_estime) if e.prix_estime is not None else None,
            "borne_basse": str(e.borne_basse) if e.borne_basse is not None else None,
            "borne_haute": str(e.borne_haute) if e.borne_haute is not None else None,
            "ecart_pct": e.ecart_pct,
            "statut_estimation": e.statut_estimation,
            "statut_alerte": e.statut_alerte,
            "statut_alerte_label": e.get_statut_alerte_display(),
            "quantite_estimee": e.quantite_estimee,
            "unite_estimee": e.unite_estimee,
            "version_modele": e.version_modele,
            "date": iso(e.date),
            "vue_par_admin": e.vue_par_admin,
            "decision_admin": e.decision_admin,
            "decision_admin_label": e.get_decision_admin_display(),
            "traite_par": display_name(e.traite_par) if e.traite_par else None,
            "traiter_url": reverse("marketplace:traiter_alerte_prix", args=[e.pk]),
        })
    return items


@require_POST
def estimer_prix_api(request):
    """Endpoint JSON authentifié (POST + CSRF) pour la suggestion de prix en cours de saisie."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentification requise."}, status=401)

    # Limitation de fréquence simple : 30 requêtes par minute et par utilisateur
    rate_key = f"mkt_estimer_prix_rate:{request.user.pk}"
    hits = cache.get(rate_key, 0)
    if hits >= 30:
        return JsonResponse({"error": "Trop de requêtes, veuillez patienter quelques secondes."}, status=429)
    cache.set(rate_key, hits + 1, timeout=60)

    data = _extract_payload(request)
    titre = str(data.get("titre") or "").strip()
    description = str(data.get("description") or "").strip()
    categorie = str(data.get("categorie") or "autre").strip()
    unite = str(data.get("unite") or "piece").strip()
    raw_bio = data.get("bio")
    bio = str(raw_bio).lower() in ("true", "1", "on", "oui") if not isinstance(raw_bio, bool) else raw_bio

    # Validation serveur stricte
    valid_cats = {v for v, _ in Produit.CATEGORIES}
    valid_unites = {v for v, _ in Produit.UNITES}
    if len(titre) > 200 or len(description) > 2000:
        return JsonResponse({"error": "Texte trop long."}, status=400)
    if categorie not in valid_cats:
        return JsonResponse({"error": "Catégorie invalide."}, status=400)
    if unite not in valid_unites:
        return JsonResponse({"error": "Unité invalide."}, status=400)

    prix_val = None
    raw_prix = str(data.get("prix") or "").strip().replace(",", ".")
    if raw_prix:
        try:
            prix_val = float(raw_prix)
            if prix_val <= 0 or prix_val > 1_000_000:
                return JsonResponse({"error": "Le prix doit être supérieur à 0."}, status=400)
        except ValueError:
            return JsonResponse({"error": "Prix invalide."}, status=400)

    raw_qte = str(data.get("quantite") or "").strip()
    qte_val = None
    if raw_qte:
        try:
            qte_val = float(raw_qte.replace(",", "."))
            if qte_val <= 0:
                return JsonResponse({"error": "La quantité doit être supérieure à 0."}, status=400)
        except ValueError:
            return JsonResponse({"error": "Quantité invalide."}, status=400)

    from .ml.predictor import estimer_prix, evaluer_alerte_prix

    est = estimer_prix(
        titre=titre,
        description=description,
        categorie=categorie,
        quantite=qte_val,
        unite=unite,
        bio=bio,
    )
    statut_alerte, ecart_pct = ("aucune", None)
    if prix_val is not None:
        statut_alerte, ecart_pct = evaluer_alerte_prix(prix_val, est)

    return JsonResponse({
        "statut": est.get("statut", "indisponible"),
        "prix_estime": est.get("prix_estime"),
        "prix_bas": est.get("prix_bas"),
        "prix_haut": est.get("prix_haut"),
        "quantite_estimee": est.get("quantite_estimee"),
        "unite_estimee": est.get("unite_estimee"),
        "extraction_source": est.get("extraction_source"),
        "version_modele": est.get("version_modele"),
        "statut_alerte": statut_alerte,
        "ecart_pct": ecart_pct,
        "marge_basse": est.get("marge_basse"),
        "marge_haute": est.get("marge_haute"),
    })


@login_required
def admin_alertes_prix(request):
    """Endpoint JSON réservé à l'administrateur : liste et filtrage des alertes prix suspects."""
    if not request.user.is_staff:
        raise PermissionDenied
    statut_filter = request.GET.get("statut", "").strip()
    only_unseen = request.GET.get("non_vues", "").strip() in ("1", "true", "oui")
    alertes = _alertes_prix_payload(statut_filter=statut_filter, only_unseen=only_unseen)
    return JsonResponse({
        "alertes": alertes,
        "count": _alertes_prix_a_verifier_count(),
    })


@login_required
@require_POST
def traiter_alerte_prix_view(request, pk):
    """L'admin ignore une alerte prix ou retire le produit (réutilise la logique existante)."""
    if not request.user.is_staff:
        raise PermissionDenied
    estimation = get_object_or_404(EstimationPrix.objects.select_related("produit"), pk=pk)
    data = _extract_payload(request)
    decision = str(data.get("decision") or "").strip()
    motif = str(data.get("motif") or "").strip()

    if decision not in ("ignorer", "retirer"):
        if "application/json" in request.META.get("HTTP_ACCEPT", ""):
            return JsonResponse({"error": "Décision invalide."}, status=400)
        messages.error(request, "Décision invalide.")
        return redirect("marketplace:admin")

    if decision == "retirer" and len(motif) < 3:
        if "application/json" in request.META.get("HTTP_ACCEPT", ""):
            return JsonResponse({"error": "Indiquez un motif de retrait (3 caractères minimum)."}, status=400)
        messages.error(request, "Indiquez un motif de retrait (3 caractères minimum).")
        return redirect("marketplace:admin")

    traiter_alerte_prix(estimation, request.user, decision, motif=motif)
    if decision == "ignorer":
        msg = f"Alerte de prix ignorée pour « {estimation.produit.titre} »."
    else:
        msg = f"« {estimation.produit.titre} » retiré du marché suite à l'alerte de prix."

    if "application/json" in request.META.get("HTTP_ACCEPT", ""):
        return JsonResponse({"ok": True, "message": msg})
    messages.success(request, msg)
    return redirect("marketplace:admin")
