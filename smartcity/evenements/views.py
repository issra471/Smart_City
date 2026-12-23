"""Événements : les citoyens proposent des événements (validés par l'admin), participent, notent l'impact et partagent.

Le CRUD existant est préservé : création, modification, suppression, liste, détail, participation et gestion admin.
"""
from datetime import datetime
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.admin_views import StaffRequiredMixin
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso
from ia_evenements.service import recommander
from .emails import (
    notifier_admin_proposition_citoyen,
    notifier_creation_admin_publie,
    notifier_report_meteo,
    notifier_validation_evenement,
)
from .forms import EvenementForm, ImpactEvenementForm, PhotoEvenementForm
from .models import (
    Evenement,
    FavoriEvenement,
    ListeAttenteEvenement,
    MessageRemerciement,
    PhotoEvenement,
    VotePhotoEvenement,
)
from .services import (
    generer_certificat_pdf,
    generer_ics,
    photo_gagnante_concours,
    promouvoir_liste_attente,
)


def _extract_payload(request):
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


def _favoris_ids_for(user, event_ids):
    if not user.is_authenticated or user.is_staff or not event_ids:
        return set()
    return set(
        FavoriEvenement.objects.filter(user=user, evenement_id__in=event_ids).values_list("evenement_id", flat=True)
    )


def _attente_ids_for(user, event_ids):
    if not user.is_authenticated or user.is_staff or not event_ids:
        return set()
    return set(
        ListeAttenteEvenement.objects.filter(user=user, evenement_id__in=event_ids).values_list("evenement_id", flat=True)
    )


def event_payload(e, user, favoris_ids=None, attente_ids=None):
    nb_part = e.nb_participants if not hasattr(e, "nb_participants_count") else e.nb_participants_count
    places_restantes = max(0, e.capacite - nb_part) if e.capacite is not None else None
    est_complet = e.capacite is not None and nb_part >= e.capacite

    winner = photo_gagnante_concours(e)
    cover_image = winner.image.url if winner else (e.image.url if e.image else None)

    if favoris_ids is not None:
        is_favori = e.pk in favoris_ids
    elif user.is_authenticated and not user.is_staff:
        is_favori = FavoriEvenement.objects.filter(user=user, evenement=e).exists()
    else:
        is_favori = False

    if attente_ids is not None:
        in_waitlist = e.pk in attente_ids
    elif user.is_authenticated and not user.is_staff:
        in_waitlist = ListeAttenteEvenement.objects.filter(user=user, evenement=e).exists()
    else:
        in_waitlist = False

    return {
        "id": e.pk,
        "title": e.titre,
        "description": e.description,
        "category": e.categorie,
        "category_label": e.get_categorie_display(),
        "place": e.lieu,
        "address": e.adresse,
        "lat": e.latitude,
        "lng": e.longitude,
        "date": iso(e.date_effective),
        "date_initiale": iso(e.date),
        "date_end": iso(e.date_fin_effective),
        "date_repli": iso(e.date_repli) if e.date_repli else None,
        "est_reporte": e.est_reporte,
        "image": cover_image,
        "winner_cover": bool(winner),
        "status": e.statut,
        "status_label": e.statut_label,
        "statut_moderation": e.statut_moderation,
        "statut_moderation_label": e.get_statut_moderation_display(),
        "motif_refus": e.motif_refus,
        "author": display_name(e.organisateur),
        "mine": user.is_authenticated and e.organisateur_id == user.pk,
        "participants": nb_part,
        "capacite": e.capacite,
        "places_restantes": places_restantes,
        "est_complet": est_complet,
        "participating": user.is_authenticated and e.participants.filter(pk=user.pk).exists(),
        "in_waitlist": in_waitlist,
        "waitlist_count": e.liste_attente.count(),
        "materiel_fourni": e.materiel_fourni,
        "materiel_a_apporter": e.materiel_a_apporter,
        "famille_enfants_bienvenus": e.famille_enfants_bienvenus,
        "accessible_pmr": e.accessible_pmr,
        "dechets_kg": float(e.dechets_kg),
        "arbres_plantes": e.arbres_plantes,
        "personnes_sensibilisees": e.personnes_sensibilisees,
        "impact_description": e.impact_description,
        "is_favori": is_favori,
        "created": iso(e.created_at),
        "url": reverse("evenements:detail", args=[e.pk]),
        "participate_url": reverse("evenements:participer", args=[e.pk]),
        "waitlist_url": reverse("evenements:liste_attente", args=[e.pk]),
        "favori_url": reverse("evenements:toggle_favori", args=[e.pk]),
        "ics_url": reverse("evenements:ics", args=[e.pk]),
        "certificat_url": reverse("evenements:certificat", args=[e.pk]),
    }


def event_qs():
    return (
        Evenement.objects.select_related("organisateur")
        .exclude(organisateur__username__startswith="reco_synthetic_")
        .annotate(nb_participants_count=Count("participants"))
    )


# ------------------------------------------------------------------ Citoyens


class ItemList(InertiaMixin, ListView):
    component = "Evenement/List"

    def get_queryset(self):
        return event_qs().filter(statut_moderation="published")

    def get_props(self, context):
        user = self.request.user
        events = list(context["object_list"])
        ids = [e.pk for e in events]
        fav_ids = _favoris_ids_for(user, ids)
        att_ids = _attente_ids_for(user, ids)

        recommendations = {"source": "popular", "results": []}
        if user.is_authenticated and not user.is_staff:
            recommendations = recommander(user, k=5)

        recommendation_ids = [item["id"] for item in recommendations["results"]]
        recommended_events = event_qs().filter(
            pk__in=recommendation_ids,
            statut_moderation="published",
            date__gt=timezone.now(),
            est_reporte=False,
        )
        recommended_by_id = {event.pk: event for event in recommended_events}
        ordered_recommendations = [
            recommended_by_id[event_id]
            for event_id in recommendation_ids
            if event_id in recommended_by_id
        ]
        recommendation_event_ids = [event.pk for event in ordered_recommendations]
        recommendation_fav_ids = _favoris_ids_for(user, recommendation_event_ids)
        recommendation_waiting_ids = _attente_ids_for(user, recommendation_event_ids)

        mes_propositions = []
        if user.is_authenticated and not user.is_staff:
            props_qs = list(event_qs().filter(organisateur=user).order_by("-created_at"))
            mes_propositions = [event_payload(e, user, favoris_ids=fav_ids, attente_ids=att_ids) for e in props_qs]

        return {
            "items": [event_payload(e, user, favoris_ids=fav_ids, attente_ids=att_ids) for e in events],
            "recommendations": {
                "source": recommendations["source"],
                "items": [
                    event_payload(
                        event,
                        user,
                        favoris_ids=recommendation_fav_ids,
                        attente_ids=recommendation_waiting_ids,
                    )
                    for event in ordered_recommendations
                ],
            },
            "mes_propositions": mes_propositions,
            "categories": [{"value": v, "label": label} for v, label in Evenement.CATEGORIES],
            "create_url": reverse("evenements:create"),
            "manage_url": reverse("evenements:admin") if user.is_staff else None,
        }


class MesFavorisEvenementsView(LoginRequiredMixin, InertiaMixin, ListView):
    component = "Evenement/Favoris"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return (
            event_qs()
            .filter(favoris__user=self.request.user, statut_moderation="published")
            .order_by("-favoris__created_at")
        )

    def get_props(self, context):
        user = self.request.user
        events = list(context["object_list"])
        ids = [e.pk for e in events]
        fav_ids = set(ids)
        att_ids = _attente_ids_for(user, ids)
        return {
            "items": [event_payload(e, user, favoris_ids=fav_ids, attente_ids=att_ids) for e in events],
        }


class FormPageMixin(InertiaFormMixin):
    component = "Evenement/Form"

    def get_props(self, context):
        editing = bool(self.object and self.object.pk)
        return {
            **super().get_props(context),
            "categories": [{"value": v, "label": label} for v, label in Evenement.CATEGORIES],
            "editing": editing,
            "current_image": self.object.image.url if editing and self.object.image else None,
            "action": self.request.path,
            "cancel_url": reverse("evenements:detail", args=[self.object.pk]) if editing else reverse("evenements:list"),
        }


class ItemCreate(LoginRequiredMixin, FormPageMixin, CreateView):
    model = Evenement
    form_class = EvenementForm

    def form_valid(self, form):
        form.instance.organisateur = self.request.user
        if self.request.user.is_staff:
            form.instance.statut_moderation = "published"
        else:
            form.instance.statut_moderation = "pending"
        response = super().form_valid(form)

        if self.object.statut_moderation == "published":
            notifier_creation_admin_publie(self.object, self.request)
            messages.success(self.request, "Événement publié. Tous les citoyens ont été notifiés !")
        else:
            notifier_admin_proposition_citoyen(self.object, self.request)
            messages.success(self.request, "Proposition envoyée ! Elle sera visible après validation par l'administration.")
        return response

    def get_success_url(self):
        return reverse("evenements:detail", args=[self.object.pk])


class ItemUpdate(LoginRequiredMixin, FormPageMixin, UpdateView):
    model = Evenement
    form_class = EvenementForm

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.modifiable_par(self.request.user):
            raise PermissionDenied
        return obj

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Événement modifié.")
        return response

    def get_success_url(self):
        return reverse("evenements:detail", args=[self.object.pk])


class ItemDetail(InertiaMixin, DetailView):
    model = Evenement
    component = "Evenement/Detail"

    def get_queryset(self):
        return event_qs()

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        user = self.request.user
        if obj.statut_moderation != "published":
            if not user.is_authenticated or (not user.is_staff and obj.organisateur_id != user.pk):
                raise PermissionDenied
        return obj

    def get_props(self, context):
        e, user = self.object, self.request.user
        is_participant = user.is_authenticated and e.participants.filter(pk=user.pk).exists()
        is_owner_or_staff = user.is_authenticated and (user.is_staff or e.organisateur_id == user.pk)
        published = e.statut_moderation == "published"

        photos_qs = (
            PhotoEvenement.objects.filter(evenement=e)
            .select_related("auteur")
            .annotate(nb_votes=Count("votes"))
        )
        if not user.is_authenticated or not user.is_staff:
            photos_qs = photos_qs.filter(masquee=False)

        voted_photo_ids = set()
        if user.is_authenticated:
            voted_photo_ids = set(
                VotePhotoEvenement.objects.filter(user=user, photo__evenement=e).values_list("photo_id", flat=True)
            )
        winner = photo_gagnante_concours(e)
        winner_id = winner.pk if winner else None

        photos = [
            {
                "id": ph.pk,
                "url": ph.image.url,
                "type_photo": ph.type_photo,
                "type_label": ph.get_type_photo_display(),
                "est_concours": ph.est_concours,
                "masquee": ph.masquee,
                "auteur": display_name(ph.auteur),
                "votes": ph.nb_votes,
                "voted": ph.pk in voted_photo_ids,
                "is_winner": ph.pk == winner_id,
                "can_delete": user.is_authenticated and (ph.auteur_id == user.pk or user.is_staff),
                "can_moderate": user.is_authenticated and user.is_staff,
                "vote_url": reverse("evenements:voter_photo", args=[ph.pk]),
                "delete_url": reverse("evenements:supprimer_photo", args=[ph.pk]),
                "moderate_url": reverse("evenements:moderer_photo", args=[ph.pk]),
                "date": iso(ph.created_at),
            }
            for ph in photos_qs
        ]

        remerciements = [
            {
                "id": m.pk,
                "auteur": display_name(m.auteur),
                "contenu": m.contenu,
                "date": iso(m.created_at),
                "can_delete": user.is_authenticated and (m.auteur_id == user.pk or user.is_staff),
                "delete_url": reverse("evenements:supprimer_remerciement", args=[m.pk]),
            }
            for m in MessageRemerciement.objects.filter(evenement=e).select_related("auteur")
        ]

        return {
            "event": event_payload(e, user),
            "absolute_url": self.request.build_absolute_uri(reverse("evenements:detail", args=[e.pk])),
            "can_edit": e.modifiable_par(user),
            "can_delete": e.supprimable_par(user),
            "can_participate": (
                published
                and user.is_authenticated
                and not user.is_staff
                and e.organisateur_id != user.pk
                and e.statut != "passe"
            ),
            "can_manage_impact": is_owner_or_staff,
            "can_report_meteo": is_owner_or_staff and e.statut != "passe",
            "can_post_after": (
                published
                and user.is_authenticated
                and e.statut == "passe"
                and (is_participant or is_owner_or_staff)
            ),
            "can_download_certificat": published and user.is_authenticated and is_participant,
            "edit_url": reverse("evenements:update", args=[e.pk]),
            "delete_url": reverse("evenements:delete", args=[e.pk]),
            "impact_url": reverse("evenements:impact", args=[e.pk]),
            "report_meteo_url": reverse("evenements:report_meteo", args=[e.pk]),
            "ajouter_photo_url": reverse("evenements:ajouter_photo", args=[e.pk]),
            "ajouter_remerciement_url": reverse("evenements:ajouter_remerciement", args=[e.pk]),
            "list_url": reverse("evenements:admin") if user.is_staff else reverse("evenements:list"),
            "participants_list": [display_name(u) for u in e.participants.all()[:20]],
            "photos": photos,
            "remerciements": remerciements,
        }


@login_required
@require_POST
def supprimer(request, pk):
    e = get_object_or_404(Evenement, pk=pk)
    if not e.supprimable_par(request.user):
        raise PermissionDenied
    e.delete()
    messages.success(request, "Événement supprimé.")
    return redirect("evenements:admin" if request.user.is_staff else "evenements:list")


@login_required
@require_POST
def participer(request, pk):
    if request.user.is_staff:
        raise PermissionDenied
    with transaction.atomic():
        e = get_object_or_404(Evenement.objects.select_for_update(), pk=pk)
        if e.statut_moderation != "published":
            raise PermissionDenied
        if e.statut == "passe":
            messages.info(request, "Cet événement est déjà passé.")
        elif e.participants.filter(pk=request.user.pk).exists():
            e.participants.remove(request.user)
            messages.info(request, "Participation retirée.")
            promouvoir_liste_attente(e, request=request)
        elif e.est_complet:
            messages.error(request, "Cet événement est complet. Vous pouvez rejoindre la liste d'attente.")
        else:
            e.participants.add(request.user)
            ListeAttenteEvenement.objects.filter(evenement=e, user=request.user).delete()
            messages.success(request, "Vous participez ! Rendez-vous là-bas.")
    nxt = request.POST.get("next", "")
    fallback = reverse("evenements:detail", args=[pk])
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else fallback)


@login_required
@require_POST
def rejoindre_liste_attente(request, pk):
    if request.user.is_staff:
        raise PermissionDenied
    with transaction.atomic():
        e = get_object_or_404(Evenement.objects.select_for_update(), pk=pk)
        if e.statut_moderation != "published":
            raise PermissionDenied
        if e.statut == "passe":
            messages.info(request, "Cet événement est déjà passé.")
        elif e.participants.filter(pk=request.user.pk).exists():
            messages.info(request, "Vous participez déjà à cet événement.")
        else:
            existant = ListeAttenteEvenement.objects.filter(evenement=e, user=request.user).first()
            if existant:
                existant.delete()
                messages.info(request, "Vous avez quitté la liste d'attente.")
            elif not e.est_complet:
                e.participants.add(request.user)
                messages.success(request, "Une place était disponible : vous êtes inscrit !")
            else:
                ListeAttenteEvenement.objects.get_or_create(evenement=e, user=request.user)
                messages.success(request, "Vous avez rejoint la liste d'attente.")
    return redirect("evenements:detail", pk=pk)


@login_required
@require_POST
def toggle_favori(request, pk):
    if request.user.is_staff:
        raise PermissionDenied
    e = get_object_or_404(Evenement, pk=pk, statut_moderation="published")
    fav = FavoriEvenement.objects.filter(evenement=e, user=request.user).first()
    if fav:
        fav.delete()
        messages.info(request, "Événement retiré de vos favoris.")
    else:
        FavoriEvenement.objects.get_or_create(evenement=e, user=request.user)
        messages.success(request, "Événement ajouté à vos favoris.")
    referer = request.META.get("HTTP_REFERER", "")
    if referer and "/evenements/" in referer:
        return redirect(referer)
    return redirect("evenements:detail", pk=pk)


def telecharger_ics(request, pk):
    e = get_object_or_404(Evenement, pk=pk, statut_moderation="published")
    ics_content = generer_ics(e, request)
    resp = HttpResponse(ics_content, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="evenement-{e.pk}.ics"'
    return resp


@login_required
def telecharger_certificat(request, pk):
    e = get_object_or_404(Evenement, pk=pk, statut_moderation="published")
    if not e.participants.filter(pk=request.user.pk).exists():
        raise PermissionDenied
    pdf_bytes = generer_certificat_pdf(e, request.user)
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="certificat-evenement-{e.pk}.pdf"'
    return resp


@login_required
@require_POST
def enregistrer_impact(request, pk):
    e = get_object_or_404(Evenement, pk=pk)
    if not (request.user.is_staff or e.organisateur_id == request.user.pk):
        raise PermissionDenied
    form = ImpactEvenementForm(request.POST, instance=e)
    if form.is_valid():
        form.save()
        messages.success(request, "Impact de l'événement enregistré.")
    else:
        messages.error(request, "Valeurs d'impact invalides.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("evenements:detail", args=[pk]))


@login_required
@require_POST
def declarer_report_meteo(request, pk):
    e = get_object_or_404(Evenement, pk=pk)
    if not (request.user.is_staff or e.organisateur_id == request.user.pk):
        raise PermissionDenied
    data = _extract_payload(request)
    raw_date = str(data.get("date_repli") or "").strip()
    dt = parse_datetime(raw_date)
    if dt is None:
        try:
            dt = datetime.fromisoformat(raw_date)
        except ValueError:
            dt = None
    if dt is None:
        messages.error(request, "Veuillez saisir une date de repli valide.")
        return redirect("evenements:detail", pk=pk)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    if dt <= timezone.now():
        messages.error(request, "La nouvelle date doit être dans le futur.")
        return redirect("evenements:detail", pk=pk)

    e.est_reporte = True
    e.date_repli = dt
    e.save(update_fields=["est_reporte", "date_repli"])
    notifier_report_meteo(e, request=request)
    messages.success(request, "Événement déclaré reporté pour cause de météo. Les participants ont été prévenus.")
    nxt = str(data.get("next") or "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("evenements:detail", args=[pk]))


@login_required
@require_POST
def ajouter_photo(request, pk):
    e = get_object_or_404(Evenement, pk=pk, statut_moderation="published")
    is_part = e.participants.filter(pk=request.user.pk).exists()
    if not (is_part or e.organisateur_id == request.user.pk or request.user.is_staff):
        raise PermissionDenied
    if e.statut != "passe":
        messages.error(request, "La galerie photo est ouverte après l'événement.")
        return redirect("evenements:detail", pk=pk)

    form = PhotoEvenementForm(request.POST, request.FILES)
    if form.is_valid():
        photo = form.save(commit=False)
        photo.evenement = e
        photo.auteur = request.user
        photo.save()
        messages.success(request, "Photo ajoutée à la galerie !")
    else:
        err = next(iter(form.errors.values()))[0] if form.errors else "Fichier image invalide."
        messages.error(request, str(err))
    return redirect("evenements:detail", pk=pk)


@login_required
@require_POST
def voter_photo(request, photo_pk):
    if request.user.is_staff:
        raise PermissionDenied
    photo = get_object_or_404(PhotoEvenement.objects.select_related("evenement"), pk=photo_pk, est_concours=True, masquee=False)
    if photo.evenement.statut_moderation != "published":
        raise PermissionDenied
    _, created = VotePhotoEvenement.objects.get_or_create(photo=photo, user=request.user)
    if created:
        messages.success(request, "Vote enregistré pour cette photo !")
    else:
        messages.info(request, "Vous avez déjà voté pour cette photo.")
    return redirect("evenements:detail", pk=photo.evenement_id)


@login_required
@require_POST
def supprimer_photo(request, photo_pk):
    photo = get_object_or_404(PhotoEvenement, pk=photo_pk)
    if not (photo.auteur_id == request.user.pk or request.user.is_staff):
        raise PermissionDenied
    ev_id = photo.evenement_id
    photo.delete()
    messages.success(request, "Photo supprimée.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("evenements:detail", args=[ev_id]))


@login_required
@require_POST
def moderer_photo(request, photo_pk):
    if not request.user.is_staff:
        raise PermissionDenied
    photo = get_object_or_404(PhotoEvenement, pk=photo_pk)
    photo.masquee = not photo.masquee
    photo.save(update_fields=["masquee"])
    messages.success(request, "Photo masquée." if photo.masquee else "Photo rétablie.")
    return redirect("evenements:admin")


@login_required
@require_POST
def ajouter_remerciement(request, pk):
    e = get_object_or_404(Evenement, pk=pk, statut_moderation="published")
    is_part = e.participants.filter(pk=request.user.pk).exists()
    if not (is_part or e.organisateur_id == request.user.pk or request.user.is_staff):
        raise PermissionDenied
    if e.statut != "passe":
        messages.error(request, "Le mur de remerciements est ouvert après l'événement.")
        return redirect("evenements:detail", pk=pk)

    data = _extract_payload(request)
    contenu = str(data.get("contenu") or "").strip()
    if not contenu:
        messages.error(request, "Le message ne peut pas être vide.")
        return redirect("evenements:detail", pk=pk)
    MessageRemerciement.objects.create(evenement=e, auteur=request.user, contenu=contenu[:500])
    messages.success(request, "Merci pour votre message !")
    return redirect("evenements:detail", pk=pk)


@login_required
@require_POST
def supprimer_remerciement(request, msg_pk):
    msg = get_object_or_404(MessageRemerciement, pk=msg_pk)
    if not (msg.auteur_id == request.user.pk or request.user.is_staff):
        raise PermissionDenied
    ev_id = msg.evenement_id
    msg.delete()
    messages.success(request, "Message supprimé.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("evenements:detail", args=[ev_id]))


# ------------------------------------------------------------------ Administration


class AdminEvenements(StaffRequiredMixin, InertiaMixin, ListView):
    component = "Admin/Evenements"

    def get_queryset(self):
        return event_qs().prefetch_related(
            "participants",
            "liste_attente__user",
            "photos__auteur",
            "remerciements__auteur",
        ).order_by("-created_at")

    def get_props(self, context):
        user = self.request.user
        events = list(context["object_list"])
        items = []
        for e in events:
            payload = event_payload(e, user)
            winner = photo_gagnante_concours(e)
            photos_admin = [
                {
                    "id": ph.pk,
                    "url": ph.image.url,
                    "type_label": ph.get_type_photo_display(),
                    "est_concours": ph.est_concours,
                    "masquee": ph.masquee,
                    "auteur": display_name(ph.auteur),
                    "votes": ph.votes.count(),
                    "is_winner": bool(winner and winner.pk == ph.pk),
                    "moderate_url": reverse("evenements:moderer_photo", args=[ph.pk]),
                    "delete_url": reverse("evenements:supprimer_photo", args=[ph.pk]),
                }
                for ph in e.photos.all()
            ]
            remerciements_admin = [
                {
                    "id": m.pk,
                    "auteur": display_name(m.auteur),
                    "contenu": m.contenu,
                    "date": iso(m.created_at),
                    "delete_url": reverse("evenements:supprimer_remerciement", args=[m.pk]),
                }
                for m in e.remerciements.all()
            ]
            items.append({
                **payload,
                "approve_url": reverse("evenements:approuver", args=[e.pk]),
                "reject_url": reverse("evenements:refuser", args=[e.pk]),
                "impact_url": reverse("evenements:impact", args=[e.pk]),
                "report_meteo_url": reverse("evenements:report_meteo", args=[e.pk]),
                "participants_detail": [
                    {
                        "id": u.pk,
                        "name": display_name(u),
                        "remove_url": reverse("evenements:retirer_participant", args=[e.pk, u.pk]),
                    }
                    for u in e.participants.all()
                ],
                "waitlist_detail": [
                    {
                        "id": w.pk,
                        "name": display_name(w.user),
                        "date": iso(w.created_at),
                        "remove_url": reverse("evenements:retirer_attente", args=[e.pk, w.pk]),
                    }
                    for w in e.liste_attente.all()
                ],
                "photos_admin": photos_admin,
                "remerciements_admin": remerciements_admin,
            })

        return {
            "items": items,
            "categories": [{"value": v, "label": label} for v, label in Evenement.CATEGORIES],
            "moderation_counts": {
                "published": sum(1 for e in events if e.statut_moderation == "published"),
                "pending": sum(1 for e in events if e.statut_moderation == "pending"),
                "rejected": sum(1 for e in events if e.statut_moderation == "rejected"),
            },
        }


@login_required
@require_POST
def approuver_evenement(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    e = get_object_or_404(Evenement, pk=pk)
    e.statut_moderation = "published"
    e.motif_refus = ""
    e.save(update_fields=["statut_moderation", "motif_refus"])
    notifier_validation_evenement(e, request=request)
    messages.success(request, f"« {e.titre} » approuvé et publié.")
    return redirect("evenements:admin")


@login_required
@require_POST
def refuser_evenement(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    e = get_object_or_404(Evenement, pk=pk)
    data = _extract_payload(request)
    motif = str(data.get("motif_refus") or "").strip()
    if len(motif) < 3:
        messages.error(request, "Un motif de refus est obligatoire (3 caractères minimum).")
        return redirect("evenements:admin")
    e.statut_moderation = "rejected"
    e.motif_refus = motif
    e.save(update_fields=["statut_moderation", "motif_refus"])
    notifier_validation_evenement(e, request=request)
    messages.success(request, f"« {e.titre} » refusé.")
    return redirect("evenements:admin")


@login_required
@require_POST
def retirer_participant_admin(request, pk, user_pk):
    if not request.user.is_staff:
        raise PermissionDenied
    with transaction.atomic():
        e = get_object_or_404(Evenement.objects.select_for_update(), pk=pk)
        e.participants.remove(user_pk)
        promouvoir_liste_attente(e, request=request)
    messages.success(request, "Participant retiré et liste d'attente mise à jour.")
    return redirect("evenements:admin")


@login_required
@require_POST
def retirer_attente_admin(request, pk, attente_pk):
    if not request.user.is_staff:
        raise PermissionDenied
    ListeAttenteEvenement.objects.filter(pk=attente_pk, evenement_id=pk).delete()
    messages.success(request, "Citoyen retiré de la liste d'attente.")
    return redirect("evenements:admin")
