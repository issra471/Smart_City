"""Animaux : les citoyens placent un animal sur la carte.

- Animal en difficulté (blessé, errant, en danger, mort) : confié automatiquement à un partenaire
  (vétérinaire, association...) et suivi jusqu'au résultat.
- Observation : simplement partagée sur la carte, sans suivi.

Droits : les citoyens signalent et confirment (« Je l'ai vu aussi ») ; l'auteur modifie ou supprime tant que ce
n'est pas pris en charge (toujours pour une observation) ; l'administration ne signale pas : elle gère, rejette
avec un motif, supprime et gère les partenaires.
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Avg, Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView, UpdateView
from inertia import render as inertia_render

from accounts.admin_views import StaffRequiredMixin
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso, serialize_form
from .badges import (
    bilan_citoyen_animaux,
    niveaux_badges_utilisateur,
    verifier_nouveaux_badges,
)
from .forms import GestionForm, ObservationForm, PartenaireForm
from .geo import RAYONS_AUTORISES, valider_parametres_geo
from .ia.persistance import contexte_formulaire, detail_ia, enregistrer_prediction_ia, resume_ia, stats_qualite_ia
from .models import CommentaireAnimal, EngagementVolontaire, NotePartenaire, Observation, Partenaire, SuiviAnimal
from .services import (
    MAX_VOLONTAIRES_ACTIFS,
    STATUTS_ACTIFS,
    ajouter_commentaire,
    appliquer_bbox_proximite,
    construire_stepper,
    engager_volontaire,
    enregistrer_note_partenaire,
    enregistrer_observation,
    format_duree,
    libelle_statut,
    role_commentaire,
    supprimer_commentaire,
    supprimer_note_partenaire,
    terminer_engagement,
    trier_et_filtrer_proximite,
)


def seen_ids(user):
    return set(user.animaux_vus_aussi.values_list("pk", flat=True)) if user.is_authenticated else set()


def _engagement_payload(e, user, include_finished=False):
    if not include_finished and e.statut != "en_route":
        return None
    can_finish = user.is_authenticated and (user.is_staff or e.citoyen_id == user.pk) and e.statut == "en_route"
    return {
        "id": e.pk,
        "name": display_name(e.citoyen),
        "status": e.statut,
        "status_label": e.get_statut_display(),
        "message": e.message,
        "since": iso(e.date_engagement),
        "duration": format_duree(timezone.now() - e.date_engagement) if e.statut == "en_route" else format_duree((e.date_fin or timezone.now()) - e.date_engagement),
        "ended_at": iso(e.date_fin),
        "mine": user.is_authenticated and e.citoyen_id == user.pk,
        "can_finish": can_finish,
        "finish_url": reverse("animaux:terminer_engagement", args=[e.pk]) if can_finish else None,
    }


def payload(o, user, seen=None, include_finished_volunteers=False, distance_m=None):
    if seen is None:
        seen = seen_ids(user)
    engagements = list(o.engagements.all())
    actifs = [e for e in engagements if e.statut == "en_route"]
    mon_engagement = next((e for e in actifs if user.is_authenticated and e.citoyen_id == user.pk), None)
    volunteers = [
        item
        for item in (_engagement_payload(e, user, include_finished=include_finished_volunteers) for e in engagements)
        if item is not None
    ]
    return {
        "id": o.pk,
        "title": o.titre,
        "species": o.espece,
        "case": o.cas,
        "case_label": o.get_cas_display(),
        "urgent": o.urgence,
        "animal": o.animal,
        "animal_label": o.get_animal_display(),
        "count": o.nombre,
        "seen_at": iso(o.vu_le),
        "status": o.statut,
        "status_label": libelle_statut(o),
        "priority": o.priorite,
        "priority_label": o.get_priorite_display(),
        "result": o.resultat,
        "result_label": o.get_resultat_display() if o.resultat else "",
        "partner": o.partenaire.nom if o.partenaire else None,
        "partner_id": o.partenaire_id,
        "late": o.en_retard,
        "description": o.description,
        "address": o.lieu,
        "lat": o.latitude,
        "lng": o.longitude,
        "photo": o.photo.url if o.photo else None,
        "author": display_name(o.user),
        "mine": user.is_authenticated and o.user_id == user.pk,
        "supports": o.nb_soutiens if hasattr(o, "nb_soutiens") else o.soutiens.count(),
        "supported": o.pk in seen,
        "date": iso(o.created_at),
        "url": reverse("animaux:detail", args=[o.pk]),
        "support_url": reverse("animaux:soutenir", args=[o.pk]),
        "stepper": construire_stepper(o),
        "volunteer_count": o.nb_volontaires_actifs if hasattr(o, "nb_volontaires_actifs") else len(actifs),
        "volunteer_max": MAX_VOLONTAIRES_ACTIFS,
        "can_volunteer": bool(user.is_authenticated and not user.is_staff and o.urgence and not o.termine),
        "my_engagement": _engagement_payload(mon_engagement, user) if mon_engagement else None,
        "volunteer_url": reverse("animaux:engager", args=[o.pk]),
        "volunteers": volunteers,
        "distance_m": distance_m,
        "comments_count": o.nb_commentaires if hasattr(o, "nb_commentaires") else o.commentaires.filter(supprime=False).count(),
        # Urgence suggérée par l'IA : visible seulement par l'administration et par l'auteur du signalement.
        "ia_urgency": resume_ia(o, user),
    }


def _initiales(nom):
    return "".join(part[0] for part in nom.split()[:2]).upper() or "?"


def _comment_payload(c, observation, user):
    auteur_nom = display_name(c.auteur)
    role_key, role_label = role_commentaire(observation, c.auteur)
    can_delete = bool(user.is_authenticated and (user.is_staff or c.auteur_id == user.pk))
    return {
        "id": c.pk,
        "author": auteur_nom,
        "initials": _initiales(auteur_nom),
        "role": role_key,
        "role_label": role_label,
        "content": c.contenu,
        "date": iso(c.date_creation),
        "mine": user.is_authenticated and c.auteur_id == user.pk,
        "can_delete": can_delete,
        "delete_url": reverse("animaux:supprimer_commentaire", args=[c.pk]) if can_delete else None,
    }


def options():
    return {
        "cases": [{"value": v, "label": label, "urgent": v in Observation.URGENCES} for v, label in Observation.CAS],
        "animals": [{"value": v, "label": label} for v, label in Observation.ANIMAUX],
        "statuses": [{"value": v, "label": label} for v, label in Observation.STATUTS],
    }


def qs():
    return (
        Observation.objects.select_related("user", "partenaire", "prediction_ia")
        .prefetch_related(
            "historiques_statut",
            Prefetch("engagements", queryset=EngagementVolontaire.objects.select_related("citoyen").order_by("-date_engagement", "-pk")),
        )
        .annotate(
            nb_soutiens=Count("soutiens", distinct=True),
            nb_volontaires_actifs=Count("engagements", filter=Q(engagements__statut="en_route"), distinct=True),
            nb_commentaires=Count("commentaires", filter=Q(commentaires__supprime=False), distinct=True),
        )
    )


def note_gestion(o, avant, user, commentaire=""):
    """Note dans le suivi du citoyen un changement de statut, de partenaire ou un message."""
    statut_change = o.statut != avant["statut"]
    partenaire_change = o.partenaire_id != avant["partenaire_id"] and o.partenaire_id is not None
    if statut_change or partenaire_change or commentaire:
        SuiviAnimal.objects.create(observation=o, statut=o.statut, commentaire=commentaire, partenaire=o.partenaire if partenaire_change else None, auteur=user)


def safe_next(request, fallback):
    nxt = request.POST.get("next", "")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else fallback


# ------------------------------------------------------------------ Citoyens


class ItemList(InertiaMixin, ListView):
    """Carte + liste (frontend/pages/Animal/List.jsx)."""

    component = "Animal/List"

    def _geo_params(self):
        if not hasattr(self, "_cached_geo"):
            self._cached_geo = valider_parametres_geo(self.request.GET)
        return self._cached_geo

    def get_queryset(self):
        queryset = qs()
        params = self.request.GET
        kind = params.get("kind", "")
        if kind == "urgent":
            queryset = queryset.filter(cas__in=Observation.URGENCES)
        elif kind == "observation":
            queryset = queryset.exclude(cas__in=Observation.URGENCES)

        status = params.get("status", "")
        if status in dict(Observation.STATUTS):
            queryset = queryset.filter(cas__in=Observation.URGENCES, statut=status)

        animal = params.get("animal", "")
        if animal in dict(Observation.ANIMAUX):
            queryset = queryset.filter(animal=animal)

        if params.get("mine") == "1" and self.request.user.is_authenticated:
            queryset = queryset.filter(user=self.request.user)

        query = (params.get("q") or "").strip()
        if query:
            queryset = queryset.filter(
                Q(espece__icontains=query)
                | Q(lieu__icontains=query)
                | Q(description__icontains=query)
            )

        lat, lng, rayon = self._geo_params()
        return appliquer_bbox_proximite(queryset, lat, lng, rayon)

    def get_props(self, context):
        user = self.request.user
        seen = seen_ids(user)
        lat, lng, rayon = self._geo_params()
        paires = trier_et_filtrer_proximite(context["object_list"], lat, lng, rayon)
        return {
            "items": [payload(o, user, seen, distance_m=d) for o, d in paires],
            **options(),
            "geo": {
                "active": lat is not None and lng is not None,
                "lat": lat,
                "lng": lng,
                "rayon": rayon,
                "radii": list(RAYONS_AUTORISES),
            },
            "create_url": None if user.is_staff else reverse("animaux:create"),
            "manage_url": reverse("animaux:admin") if user.is_staff else None,
            "badges_summary": bilan_citoyen_animaux(user) if (user.is_authenticated and not user.is_staff) else None,
        }


class CitizenOnlyMixin:
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            raise PermissionDenied  # l'administration gère, elle ne signale pas
        return super().dispatch(request, *args, **kwargs)


class FormPageMixin(InertiaFormMixin):
    """Formulaire en 3 étapes (frontend/pages/Animal/Form.jsx)."""

    component = "Animal/Form"

    def get_initial(self):
        return {"vu_le": timezone.localtime().replace(second=0, microsecond=0)}

    def get_props(self, context):
        user = self.request.user
        editing = bool(self.object and self.object.pk)
        # Animaux en difficulté non résolus : la page propose « Je l'ai vu aussi » au lieu d'un doublon.
        nearby = qs().filter(cas__in=Observation.URGENCES, statut__in=STATUTS_ACTIFS).exclude(latitude=None).exclude(pk=getattr(self.object, "pk", None))
        seen = seen_ids(user)
        return {
            **super().get_props(context),
            **options(),
            "nearby": [payload(o, user, seen) for o in nearby],
            "editing": editing,
            "current_photo": self.object.photo.url if editing and self.object.photo else None,
            # Aide automatique (photo -> espèce, symptômes -> orientation) : seulement à la création.
            "ia": None if editing else contexte_formulaire(),
            "action": self.request.path,
            "cancel_url": reverse("animaux:detail", args=[self.object.pk]) if editing else reverse("animaux:list"),
        }


class ItemCreate(LoginRequiredMixin, CitizenOnlyMixin, FormPageMixin, CreateView):
    model = Observation
    form_class = ObservationForm

    def form_valid(self, form):
        niveaux_avant = niveaux_badges_utilisateur(self.request.user)
        o = form.instance
        o.user = self.request.user
        o._statut_auteur = self.request.user
        if o.urgence:
            o.priorite = o.priorite_initiale()
            o.partenaire = Partenaire.pour_cas(o.cas)
        response = super().form_valid(form)
        # IA : recalculée côté serveur (photo enregistrée + symptômes reçus). Ne lève jamais : le signalement est déjà créé.
        enregistrer_prediction_ia(self.object, self.request.POST)
        if self.object.urgence:
            SuiviAnimal.objects.create(observation=self.object, statut="ouvert", partenaire=self.object.partenaire, auteur=self.request.user)
            messages.success(self.request, "Signalement envoyé. Merci, la ville prévient un partenaire.")
        else:
            messages.success(self.request, "Observation partagée. Merci !")
        verifier_nouveaux_badges(self.request, self.request.user, niveaux_avant)
        return response

    def get_success_url(self):
        return reverse("animaux:detail", args=[self.object.pk])


class ItemUpdate(LoginRequiredMixin, FormPageMixin, UpdateView):
    model = Observation
    form_class = ObservationForm

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not obj.modifiable_par(self.request.user):
            raise PermissionDenied
        return obj

    def form_valid(self, form):
        o = form.instance
        # Le type de cas a changé (pas encore pris en charge) : priorité et partenaire suivent le nouveau cas.
        if "cas" in form.changed_data:
            o.priorite = o.priorite_initiale() if o.urgence else "moyenne"
            o.partenaire = Partenaire.pour_cas(o.cas) if o.urgence else None
        response = super().form_valid(form)
        if o.urgence and not o.suivis.exists():  # une observation devenue « animal en difficulté »
            SuiviAnimal.objects.create(observation=o, statut="ouvert", partenaire=o.partenaire, auteur=self.request.user)
        messages.success(self.request, "Signalement modifié.")
        return response

    def get_success_url(self):
        return reverse("animaux:detail", args=[self.object.pk])


class ItemDetail(InertiaMixin, DetailView):
    """Page d'un animal (frontend/pages/Animal/Detail.jsx)."""

    model = Observation
    component = "Animal/Detail"

    def get_queryset(self):
        return qs().select_related("note_partenaire", "note_partenaire__citoyen", "note_partenaire__partenaire").prefetch_related(
            Prefetch(
                "commentaires",
                queryset=CommentaireAnimal.objects.filter(supprime=False).select_related("auteur").order_by("date_creation", "pk"),
            )
        )

    def get_props(self, context, gestion_form=None):
        o, user = self.object, self.request.user
        suivis = list(o.suivis.select_related("partenaire"))
        reached = {}
        for s in suivis:
            reached.setdefault(s.statut, iso(s.created_at))
        reached.setdefault("ouvert", iso(o.created_at))
        events = []
        for s in suivis:
            label_s = "Signalé" if s.statut == "sans_partenaire" else s.get_statut_display()
            if s.partenaire and s.statut != "ouvert":
                events.append({"id": f"p{s.pk}", "kind": "team", "text": f"Confié à {s.partenaire.nom}.", "date": iso(s.created_at), "status_label": label_s})
            if s.commentaire:
                events.append({"id": s.pk, "kind": "message", "text": s.commentaire, "date": iso(s.created_at), "status_label": label_s})
        comments = [_comment_payload(c, o, user) for c in o.commentaires.all() if not c.supprime]
        can_comment = bool(user.is_authenticated and o.statut != "rejete")
        comment_disabled_reason = (
            "Les commentaires sont désactivés sur un signalement rejeté."
            if o.statut == "rejete"
            else ("Connectez-vous pour participer à la discussion." if not user.is_authenticated else "")
        )
        try:
            note_obj = o.note_partenaire
        except NotePartenaire.DoesNotExist:
            note_obj = None
        can_rate = bool(user.is_authenticated and not user.is_staff and o.user_id == user.pk and o.statut == "resolu" and o.partenaire_id)
        rating = {
            "eligible": bool(o.statut == "resolu" and o.partenaire_id),
            "can_rate": can_rate,
            "partner": o.partenaire.nom if o.partenaire else None,
            "url": reverse("animaux:noter", args=[o.pk]),
            "existing": (
                {
                    "id": note_obj.pk,
                    "note": note_obj.note,
                    "comment": note_obj.commentaire,
                    "author": display_name(note_obj.citoyen),
                    "date": iso(note_obj.date_modification),
                    "can_delete": bool(user.is_authenticated and user.is_staff),
                    "delete_url": reverse("animaux:supprimer_note", args=[note_obj.pk]) if (user.is_authenticated and user.is_staff) else None,
                }
                if note_obj
                else None
            ),
        }
        props = {
            "item": {**payload(o, user, include_finished_volunteers=user.is_staff), "updated": iso(o.updated_at)},
            "steps": [{"key": k, "label": label, "date": reached.get(k)} for k, label in Observation.STATUTS if k != "rejete"],
            "messages": events,
            "comments": comments,
            "can_comment": can_comment,
            "comment_disabled_reason": comment_disabled_reason,
            "comment_url": reverse("animaux:commenter", args=[o.pk]),
            "rating": rating,
            "can_edit": o.modifiable_par(user),
            "can_delete": o.supprimable_par(user),
            "can_support": user.is_authenticated and not user.is_staff and o.user_id != user.pk and o.urgence and not o.termine,
            "ia": detail_ia(o, user),  # carte « Orientation IA » : complète (admin) ou simple (auteur)
            "edit_url": reverse("animaux:update", args=[o.pk]),
            "delete_url": reverse("animaux:delete", args=[o.pk]),
            "list_url": reverse("animaux:admin") if user.is_staff else reverse("animaux:list"),
            "manage": None,
        }
        if user.is_staff and o.urgence:
            form = gestion_form or GestionForm(instance=o)
            props["manage"] = {"form": serialize_form(form), "url": reverse("animaux:gerer", args=[o.pk])}
        return props


class ItemManage(LoginRequiredMixin, ItemDetail):
    http_method_names = ["get", "post"]

    def get(self, request, *args, **kwargs):
        # Après une erreur, le navigateur affiche cette adresse : l'actualiser ramène à la page détail.
        return redirect("animaux:detail", pk=kwargs["pk"])

    def post(self, request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        self.object = self.get_object()
        if not self.object.urgence:
            raise PermissionDenied  # une observation n'a pas de suivi
        avant = {"statut": self.object.statut, "partenaire_id": self.object.partenaire_id}
        form = GestionForm(request.POST, instance=self.object)
        if not form.is_valid():
            return inertia_render(request, self.component, self.get_props(self.get_context_data(), form))
        form.instance._statut_auteur = request.user
        o = form.save()
        note_gestion(o, avant, request.user, form.cleaned_data["commentaire"].strip())
        messages.success(request, "Signalement mis à jour. Le citoyen voit le suivi sur sa page.")
        return redirect("animaux:detail", pk=o.pk)


@login_required
@require_POST
def supprimer(request, pk):
    o = get_object_or_404(Observation, pk=pk)
    if not o.supprimable_par(request.user):
        raise PermissionDenied
    o.delete()
    messages.success(request, "Supprimé.")
    return redirect("animaux:admin" if request.user.is_staff else "animaux:list")


@login_required
@require_POST
def soutenir(request, pk):
    """« Je l'ai vu aussi » sur un animal en difficulté."""
    o = get_object_or_404(Observation, pk=pk)
    if request.user.is_staff or not o.urgence:
        raise PermissionDenied
    if o.user_id == request.user.pk:
        messages.info(request, "C'est votre propre signalement.")
    elif o.soutiens.filter(pk=request.user.pk).exists():
        o.soutiens.remove(request.user)
        messages.info(request, "Confirmation retirée.")
    else:
        niveaux_avant = niveaux_badges_utilisateur(request.user)
        o.soutiens.add(request.user)
        messages.success(request, "Merci ! Votre confirmation aide les partenaires à intervenir.")
        verifier_nouveaux_badges(request, request.user, niveaux_avant)
    return redirect(safe_next(request, reverse("animaux:detail", args=[pk])))


@login_required
@require_POST
def engager_volontaire_view(request, pk):
    """Un citoyen s'engage comme volontaire sur un signalement ouvert (« Je m'en occupe » / « Je suis sur place »)."""
    o = get_object_or_404(Observation, pk=pk)
    fallback = reverse("animaux:detail", args=[pk])
    try:
        _, created = engager_volontaire(o, request.user, request.POST.get("message", ""))
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
    else:
        if created:
            messages.success(request, "Merci ! Vous êtes enregistré comme volontaire sur ce signalement.")
        else:
            messages.info(request, "Vous êtes déjà engagé sur ce signalement.")
    return redirect(safe_next(request, fallback))


@login_required
@require_POST
def terminer_engagement_view(request, engagement_id):
    """Le volontaire clique sur « J'ai terminé » ou l'administration retire un engagement."""
    engagement = get_object_or_404(EngagementVolontaire.objects.select_related("signalement", "citoyen"), pk=engagement_id)
    niveaux_avant = niveaux_badges_utilisateur(request.user) if engagement.citoyen_id == request.user.pk else {}
    terminer_engagement(engagement, request.user)
    if request.user.is_staff and engagement.citoyen_id != request.user.pk:
        messages.success(request, f"Engagement de {display_name(engagement.citoyen)} retiré.")
    else:
        messages.success(request, "Engagement terminé. Merci pour votre aide !")
        verifier_nouveaux_badges(request, request.user, niveaux_avant)
    fallback = reverse("animaux:admin" if request.user.is_staff else "animaux:detail", args=[] if request.user.is_staff else [engagement.signalement_id])
    return redirect(safe_next(request, fallback))


@login_required
@require_POST
def commenter_view(request, pk):
    """Ajoute un commentaire dans le fil de discussion d'un signalement animal."""
    o = get_object_or_404(Observation.objects.select_related("user", "partenaire"), pk=pk)
    fallback = reverse("animaux:detail", args=[pk])
    niveaux_avant = niveaux_badges_utilisateur(request.user)
    try:
        ajouter_commentaire(o, request.user, request.POST.get("contenu", ""))
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
    else:
        messages.success(request, "Commentaire publié.")
        verifier_nouveaux_badges(request, request.user, niveaux_avant)
    return redirect(safe_next(request, fallback))


@login_required
@require_POST
def supprimer_commentaire_view(request, comment_id):
    """Supprime (soft delete) un commentaire : auteur ou administration uniquement."""
    commentaire = get_object_or_404(CommentaireAnimal, pk=comment_id, supprime=False)
    supprimer_commentaire(commentaire, request.user)
    messages.success(request, "Commentaire supprimé.")
    return redirect(safe_next(request, reverse("animaux:detail", args=[commentaire.signalement_id])))


@login_required
@require_POST
def noter_partenaire_view(request, pk):
    """Permet à l'auteur du signalement de noter l'intervention du partenaire (cas résolu)."""
    o = get_object_or_404(Observation.objects.select_related("partenaire"), pk=pk)
    fallback = reverse("animaux:detail", args=[pk])
    try:
        _, created = enregistrer_note_partenaire(
            o,
            request.user,
            request.POST.get("note"),
            request.POST.get("commentaire", ""),
        )
    except ValidationError as exc:
        messages.error(request, exc.messages[0] if getattr(exc, "messages", None) else str(exc))
    else:
        messages.success(
            request,
            "Merci pour votre avis !" if created else "Votre note a été mise à jour.",
        )
    return redirect(safe_next(request, fallback))


@login_required
@require_POST
def supprimer_note_view(request, note_id):
    """Supprime une note partenaire (administration uniquement)."""
    note_obj = get_object_or_404(NotePartenaire, pk=note_id)
    sig_id = note_obj.signalement_id
    supprimer_note_partenaire(note_obj, request.user)
    messages.success(request, "Avis supprimé.")
    return redirect(safe_next(request, reverse("animaux:detail", args=[sig_id])))


# ------------------------------------------------------------------ Administration

IA_URGENCES = [("urgence_immediate", "Urgence immédiate"), ("consulter_48h", "Consulter sous 48 h"), ("surveiller", "Surveiller")]
PRIORITE_ORDRE = {"urgente": 0, "moyenne": 1, "basse": 2}
STATUT_ORDRE = {"ouvert": 0, "sans_partenaire": 0, "en_cours": 1, "en_soins": 2, "resolu": 3, "rejete": 4}


class AdminAnimaux(StaffRequiredMixin, InertiaMixin, ListView):
    """Tableau de gestion (frontend/pages/Admin/Animaux.jsx) : urgents d'abord, puis les plus confirmés, puis les plus anciens."""

    component = "Admin/Animaux"

    def get_queryset(self):
        return qs()

    def get_props(self, context):
        user = self.request.user
        rows = [{**payload(o, user, set(), include_finished_volunteers=True), "quick_url": reverse("animaux:rapide", args=[o.pk]), "ts": o.created_at.timestamp()} for o in context["object_list"]]
        rows.sort(key=lambda r: (not r["urgent"], STATUT_ORDRE.get(r["status"], 9), PRIORITE_ORDRE[r["priority"]], -r["supports"], r["ts"]))
        partners = Partenaire.objects.annotate(actifs=Count("cas_confies", filter=Q(cas_confies__statut__in=STATUTS_ACTIFS)))
        return {
            "items": rows,
            **options(),
            "priorities": [{"value": v, "label": label} for v, label in Observation.PRIORITES],
            "results": [{"value": v, "label": label} for v, label in Observation.RESULTATS],
            "partners": [{"value": p.pk, "label": p.nom, "active": p.actifs} for p in partners],
            "partners_url": reverse("animaux:partenaires"),
            "active_volunteers_total": EngagementVolontaire.objects.filter(statut="en_route").count(),
            "ia_quality": stats_qualite_ia(),
            "ia_urgencies": [{"value": v, "label": label} for v, label in IA_URGENCES],
        }


@require_POST
@login_required
def rapide(request, pk):
    """Action rapide (un seul champ). Rejeter demande un motif : se fait depuis la page détail."""
    if not request.user.is_staff:
        raise PermissionDenied
    o = get_object_or_404(Observation, pk=pk, cas__in=Observation.URGENCES)
    avant = {"statut": o.statut, "partenaire_id": o.partenaire_id}
    statut, priorite, partenaire, resultat = (request.POST.get(k) for k in ("statut", "priorite", "partenaire", "resultat"))
    if statut in ("ouvert", "en_cours", "en_soins", "resolu"):
        o.statut = statut
        if statut != "resolu":
            o.resultat = ""
    if priorite in dict(Observation.PRIORITES):
        o.priorite = priorite
    if partenaire is not None:
        o.partenaire = Partenaire.objects.filter(pk=partenaire).first() if partenaire else None
    if resultat in dict(Observation.RESULTATS) and o.statut == "resolu":
        o.resultat = resultat
    enregistrer_observation(o, auteur=request.user)
    note_gestion(o, avant, request.user)
    messages.success(request, f"« {o.titre} » mis à jour.")
    return redirect(safe_next(request, reverse("animaux:admin")))


def partenaire_payload(p):
    labels = dict(Observation.CAS)
    moy = getattr(p, "note_moyenne", None)
    notes = list(p.notes.all()) if hasattr(p, "notes") else []
    reviews = [
        {
            "id": n.pk,
            "note": n.note,
            "comment": n.commentaire,
            "author": display_name(n.citoyen),
            "case_title": n.signalement.titre,
            "case_url": reverse("animaux:detail", args=[n.signalement_id]),
            "date": iso(n.date_modification),
            "delete_url": reverse("animaux:supprimer_note", args=[n.pk]),
        }
        for n in notes[:10]
    ]
    return {
        "id": p.pk,
        "name": p.nom,
        "manager": p.responsable,
        "phone": p.telephone,
        "categories": [{"value": c, "label": labels.get(c, c)} for c in p.categories],
        "active": p.actifs,
        "done": p.resolus,
        "rating_avg": round(float(moy), 1) if moy is not None else None,
        "rating_count": getattr(p, "nb_avis", 0) or 0,
        "reviews": reviews,
        "edit_url": reverse("animaux:partenaire_update", args=[p.pk]),
        "delete_url": reverse("animaux:partenaire_delete", args=[p.pk]),
    }


URGENCE_CHOICES = [{"value": v, "label": label} for v, label in Observation.CAS if v in Observation.URGENCES]

PARTNER_TEXTS = {
    "title": "Partenaires",
    "subtitle": "Vétérinaires, associations, services de la ville : chaque nouveau cas est confié automatiquement au partenaire qui le traite.",
    "new": "Nouveau partenaire",
    "create": "Créer le partenaire",
    "edit": "Modifier le partenaire",
    "name": "Nom du partenaire",
    "name_placeholder": "Ex. Vétérinaire de garde",
    "categories": "Cas traités",
    "categories_help": "Les nouveaux signalements de ces cas seront confiés à ce partenaire.",
    "empty": "Aucun partenaire",
    "empty_text": "Ajoutez un vétérinaire, une association de protection animale…",
    "uncovered": "Aucun partenaire ne traite",
    "uncovered_end": "Ces cas arriveront « sans partenaire » et devront être confiés à la main.",
    "delete": "Supprimer le partenaire",
    "back": "Partenaires",
    "reports": "Animaux",
    "aside_title": "Affectation",
    "aside_text": "Quand un citoyen signale un animal en difficulté, il est confié au partenaire qui traite ce cas. Vous pouvez toujours changer depuis le tableau de gestion.",
    "icon": "paw",
}


class PartenaireList(StaffRequiredMixin, InertiaMixin, ListView):
    """Réutilise la page des équipes (frontend/pages/Admin/Equipes.jsx) avec d'autres textes."""

    component = "Admin/Equipes"

    def get_queryset(self):
        return Partenaire.objects.annotate(
            actifs=Count("cas_confies", filter=Q(cas_confies__statut__in=STATUTS_ACTIFS), distinct=True),
            resolus=Count("cas_confies", filter=Q(cas_confies__statut="resolu"), distinct=True),
            note_moyenne=Avg("notes__note"),
            nb_avis=Count("notes", distinct=True),
        ).prefetch_related(
            Prefetch(
                "notes",
                queryset=NotePartenaire.objects.select_related("citoyen", "signalement").order_by("-date_modification", "-pk"),
            )
        )

    def get_props(self, context):
        teams = [partenaire_payload(p) for p in context["object_list"]]
        covered = {c["value"] for t in teams for c in t["categories"]}
        ranking = sorted(
            teams,
            key=lambda t: (t["rating_avg"] is None, -(t["rating_avg"] or 0), -t["rating_count"], t["name"].lower()),
        )
        return {
            "teams": teams,
            "ranking": ranking,
            "show_ratings": True,
            "uncovered": [c for c in URGENCE_CHOICES if c["value"] not in covered],
            "create_url": reverse("animaux:partenaire_create"),
            "reports_url": reverse("animaux:admin"),
            "texts": PARTNER_TEXTS,
        }


class PartenaireFormMixin(StaffRequiredMixin, InertiaFormMixin):
    model = Partenaire
    form_class = PartenaireForm
    component = "Admin/EquipeForm"

    def get_success_url(self):
        return reverse("animaux:partenaires")

    def get_props(self, context):
        editing = bool(self.object and self.object.pk)
        form = context["form"]
        selected = form.data.get("categories", "").split(",") if form.is_bound else (self.object.categories if editing else [])
        return {
            **super().get_props(context),
            "editing": editing,
            "categories": URGENCE_CHOICES,
            "selected": [c for c in selected if c],
            "list_url": reverse("animaux:partenaires"),
            "action": self.request.path,
            "texts": PARTNER_TEXTS,
        }


class PartenaireCreate(PartenaireFormMixin, CreateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Partenaire « {self.object.nom} » créé.")
        return response


class PartenaireUpdate(PartenaireFormMixin, UpdateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Partenaire « {self.object.nom} » modifié.")
        return response


@require_POST
@login_required
def partenaire_supprimer(request, pk):
    if not request.user.is_staff:
        raise PermissionDenied
    p = get_object_or_404(Partenaire, pk=pk)
    n = p.cas_confies.filter(statut__in=STATUTS_ACTIFS).count()
    p.delete()
    messages.success(request, f"Partenaire « {p.nom} » supprimé." + (f" {n} cas en cours sont à confier à un autre partenaire." if n else ""))
    return redirect("animaux:partenaires")
