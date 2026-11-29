"""Mobilité.

- Une station est un lieu de la ville qui contient des transports. Seul un administrateur en ajoute,
  la modifie ou la supprime, et gère son stock (unités, maintenance, retrait d'un type).
- Un citoyen peut proposer des transports dans une station ; un administrateur approuve ou refuse (avec un motif).
- Une balade (réservation) part d'une station et arrive dans une AUTRE station. Seuls les citoyens réservent ;
  l'administration consulte toutes les réservations et peut en annuler une en donnant un motif.
- Chaque réservation a son QR, affiché dans « Mes réservations ». Il s'active à l'heure du départ :
  le citoyen le présente à la borne de la station, qui déverrouille le véhicule (trajet « en cours »).
  À l'arrivée, le citoyen termine le trajet dans l'app et les véhicules rejoignent le stock de la station d'arrivée.
"""
import csv
import socket
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DetailView, ListView, TemplateView, UpdateView

from accounts.admin_views import StaffRequiredMixin
from core.inertia_utils import InertiaFormMixin, InertiaMixin, display_name, iso
from core.views import ModuleCreateView
from .forms import ReservationForm, StationForm, TransportForm
from .models import Alerte, Panne, Reservation, Station, Transport
from .stats import PERIODES, bilan, bilan_csv_rows, statistiques

APPROUVES = Prefetch("transports", queryset=Transport.stock().order_by("type"), to_attr="approuves")


def staff_required(view):
    """Vue réservée à l'administration (403 pour un citoyen connecté)."""

    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def level(units):
    """Niveau de stock d'une station : vide, bas ou ok."""
    return "vide" if units == 0 else "bas" if units <= Station.SEUIL_BAS else "ok"


def station_payload(s):
    transports = [
        {"id": t.pk, "type": t.type, "type_label": t.get_type_display(), "units": t.unites_disponibles, "maintenance": t.en_maintenance}
        for t in s.approuves
    ]
    units = sum(t["units"] for t in transports)
    return {
        "id": s.pk,
        "name": s.nom,
        "address": s.adresse,
        "lat": s.latitude,
        "lng": s.longitude,
        "transports": transports,
        "units": units,
        "maintenance": sum(t["maintenance"] for t in transports),
        "level": level(units),
        "manage_url": reverse("mobilite:admin_station", args=[s.pk]),
    }


def proposal_payload(t):
    return {
        "id": t.pk,
        "station": t.station.nom,
        "type": t.type,
        "type_label": t.get_type_display(),
        "units": t.unites_disponibles,
        "status": t.statut,
        "status_label": t.get_statut_display(),
        "reason": t.motif_refus,
        "author": display_name(t.propose_par) if t.propose_par else "—",
        "date": iso(t.created_at),
    }


def reservation_payload(r, now, admin=False):
    data = {
        "id": r.pk,
        "from": r.depart.nom,
        "to": r.arrivee.nom,
        "type": r.transport.type,
        "type_label": r.transport.get_type_display(),
        "units": r.nombre,
        "date": iso(r.date_depart),
        "status": r.statut,
        "status_label": r.get_statut_display(),
        "reason": r.motif_annulation,
        "upcoming": r.statut == "confirmee" and r.fermeture() >= now,
        "editable": r.statut == "confirmee" and r.date_depart >= now,
        "ongoing": r.statut == "en_cours",
        "started": iso(r.debut),
        "ended": iso(r.fin),
        "duration": r.duree_minutes(),
        "opens": iso(r.ouverture()),
        "closes": iso(r.fermeture()),
    }
    if admin:
        data.update(
            {
                "user": display_name(r.user),
                "username": r.user.get_username(),
                "from_id": r.depart_id,
                "to_id": r.arrivee_id,
                "cancel_url": reverse("mobilite:admin_annuler", args=[r.pk]),
                "finish_url": reverse("mobilite:admin_terminer", args=[r.pk]),
            }
        )
    else:
        data["cancel_url"] = reverse("mobilite:annuler", args=[r.pk])
        data["edit_url"] = reverse("mobilite:modifier", args=[r.pk])
        data["finish_url"] = reverse("mobilite:terminer", args=[r.pk])
        data["code"] = r.code
        data["from_pos"] = [r.depart.latitude, r.depart.longitude]
        data["to_pos"] = [r.arrivee.latitude, r.arrivee.longitude]
        data["problem_options"] = Panne.options(r.transport.type)
        panne = getattr(r, "panne", None) if r.statut == "terminee" else None
        data["panne"] = panne.libelles() if panne else None
    return data


def panne_payload(p):
    return {
        "id": p.pk,
        "station": p.station.nom,
        "station_url": reverse("mobilite:admin_station", args=[p.station_id]),
        "type": p.type,
        "type_label": p.get_type_display(),
        "problems": p.libelles(),
        "comment": p.commentaire,
        "user": display_name(p.reservation.user),
        "date": iso(p.created_at),
        "repair_url": reverse("mobilite:panne_reparee", args=[p.pk]),
    }


def pannes_a_reparer():
    return Panne.objects.filter(statut="a_reparer").select_related("station", "reservation__user")


# ------------------------------------------------------------------ Alertes trafic

DUREES_ADMIN = [(60, "1 heure"), (360, "6 heures"), (1440, "24 heures"), (10080, "7 jours")]


def distance_m(lat1, lng1, lat2, lng2):
    from math import asin, cos, radians, sin, sqrt

    h = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lng2 - lng1) / 2) ** 2
    return 12742000 * asin(sqrt(h))


def alerte_payload(a, user):
    confirme = {u.pk for u in a.confirmee_par.all()}
    fini = {u.pk for u in a.finie_par.all()}
    return {
        "id": a.pk,
        "type": a.type,
        "type_label": a.get_type_display(),
        "level": a.niveau,
        "level_label": a.get_niveau_display(),
        "lat": a.latitude,
        "lng": a.longitude,
        "radius": a.rayon,
        "affects": Alerte.GENE[a.type],
        "delay": {mode: a.retard(mode) for mode, _ in Transport.TYPES},
        "date": iso(a.created_at),
        "expires": iso(a.expire_le),
        "confirmations": len(confirme),
        "by_admin": a.par_admin,
        "mine": user.is_authenticated and a.auteur_id == user.pk,
        "my_vote": "confirme" if user.pk in confirme else "fini" if user.pk in fini else None,
        "vote_url": reverse("mobilite:alerte_vote", args=[a.pk]),
        "delete_url": reverse("mobilite:alerte_supprimer", args=[a.pk]) if user.is_staff else None,
    }


def alertes_props(user):
    """Alertes en cours + de quoi en signaler une : partagé par la carte, « Mes réservations » et la gestion."""
    actives = Alerte.actives().prefetch_related("confirmee_par", "finie_par")
    return {
        "alertes": [alerte_payload(a, user) for a in actives],
        "alerte_url": reverse("mobilite:alerte_signaler"),
        "alert_types": [{"value": v, "label": label, "affects": Alerte.GENE[v]} for v, label in Alerte.TYPES],
        "alert_durations": [{"value": v, "label": label} for v, label in DUREES_ADMIN] if user.is_staff else [],
    }


def _suivant(request, defaut):
    nxt = request.POST.get("next", "")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else defaut


@login_required
@require_POST
def alerte_signaler(request):
    """Un citoyen (ou la ville) signale un problème de circulation à un endroit de la carte."""
    user, now = request.user, timezone.now()
    nxt = _suivant(request, reverse("mobilite:list"))
    type_ = request.POST.get("type")
    niveau = request.POST.get("niveau") if request.POST.get("niveau") in dict(Alerte.NIVEAUX) else "bloque"
    try:
        lat, lng = float(request.POST.get("lat")), float(request.POST.get("lng"))
    except (TypeError, ValueError):
        messages.error(request, "Touchez la carte pour placer le problème.")
        return redirect(nxt)
    if type_ not in dict(Alerte.TYPES) or not (-90 <= lat <= 90 and -180 <= lng <= 180):
        messages.error(request, "Choisissez le type de problème.")
        return redirect(nxt)
    if not user.is_staff and Alerte.objects.filter(auteur=user, created_at__gte=now - timedelta(seconds=60)).exists():
        messages.error(request, "Vous venez de signaler un problème. Patientez une minute avant le suivant.")
        return redirect(nxt)

    label = dict(Alerte.TYPES)[type_]
    with transaction.atomic():
        # Déjà signalé juste à côté : on confirme l'alerte existante au lieu de créer un doublon.
        proche = next((a for a in Alerte.actives().filter(type=type_) if distance_m(a.latitude, a.longitude, lat, lng) <= a.rayon), None)
        if proche:
            if type_ == "bouchon" and niveau == "bloque" and proche.niveau == "ralenti":
                proche.niveau = "bloque"
                proche.save(update_fields=["niveau"])
            proche.confirmer(user)
            messages.success(request, f"{label} déjà signalé ici : votre confirmation a été ajoutée.")
        else:
            duree = Alerte.DUREE[type_]
            if user.is_staff:
                choix = request.POST.get("duree", "")
                duree = int(choix) if choix.isdigit() and int(choix) in dict(DUREES_ADMIN) else duree
            Alerte.objects.create(
                type=type_,
                niveau=niveau if type_ == "bouchon" else "bloque",
                latitude=lat,
                longitude=lng,
                rayon=Alerte.RAYON[type_],
                auteur=user,
                par_admin=user.is_staff,
                expire_le=now + timedelta(minutes=duree),
            )
            messages.success(request, f"{label} signalé. Merci, les autres usagers sont prévenus.")
    return redirect(nxt)


@login_required
@require_POST
def alerte_vote(request, pk):
    """« Toujours là » prolonge l'alerte ; « C'est fini » la retire (auteur, ou deux citoyens)."""
    a = get_object_or_404(Alerte.actives(), pk=pk)
    if request.POST.get("vote") == "fini":
        a.voter_fin(request.user)
        messages.success(request, "Alerte retirée. Merci !" if not a.active else "Merci, c'est noté. Encore une confirmation et l'alerte disparaît.")
    else:
        a.confirmer(request.user)
        messages.success(request, "Merci : l'alerte reste affichée 30 minutes de plus.")
    return redirect(_suivant(request, reverse("mobilite:list")))


@require_POST
@staff_required
def alerte_supprimer(request, pk):
    a = get_object_or_404(Alerte, pk=pk)
    a.active = False
    a.save(update_fields=["active"])
    messages.success(request, f"Alerte « {a.get_type_display()} » retirée de la carte.")
    return redirect(_suivant(request, reverse("mobilite:admin")))


def stations_with_stock():
    return Station.objects.prefetch_related(APPROUVES)


# ------------------------------------------------------------------ Citoyens


class ItemList(InertiaFormMixin, CreateView):
    """Carte des stations + réservation d'une balade (frontend/pages/Mobilite/Stations.jsx).

    La page est publique ; il faut être connecté (et citoyen) pour réserver.
    """

    model = Reservation
    form_class = ReservationForm
    component = "Mobilite/Stations"
    success_url = reverse_lazy("mobilite:reservations")

    def post(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if request.user.is_staff:  # l'administration gère les balades, elle n'en réserve pas
            raise PermissionDenied
        return super().post(request, *args, **kwargs)

    def get_props(self, context):
        user = self.request.user
        mine = Transport.objects.filter(propose_par=user).select_related("station")[:6] if user.is_authenticated and not user.is_staff else []
        return {
            **super().get_props(context),
            "stations": [station_payload(s) for s in stations_with_stock()],
            "types": [{"value": v, "label": label} for v, label in Transport.TYPES],
            "proposals": [proposal_payload(t) for t in mine],
            "propose_url": reverse("mobilite:transport_create"),
            "pending": Transport.objects.filter(statut="en_attente").count() if user.is_staff else 0,
            "admin_url": reverse("mobilite:admin") if user.is_staff else None,
            **alertes_props(user),
        }

    def form_valid(self, form):
        with transaction.atomic():
            transport = Transport.objects.select_for_update().get(pk=form.cleaned_data["transport"].pk)
            n = form.cleaned_data["nombre"]
            if transport.statut != "approuve" or transport.fusionne or n > transport.unites_disponibles:
                form.add_error("nombre", f"Seulement {transport.unites_disponibles} unité(s) disponible(s).")
                return self.form_invalid(form)
            transport.unites_disponibles -= n
            transport.save()
            form.instance.user = self.request.user
            response = super().form_valid(form)
        messages.success(self.request, "Balade réservée. Bonne route !")
        return response


class TransportCreate(ModuleCreateView):
    """Un citoyen propose des transports (approbation nécessaire) ; un administrateur les ajoute directement."""

    model = Transport
    form_class = TransportForm
    app_ns = "mobilite"
    owner_field = "propose_par"

    @property
    def title(self):
        return "Ajouter un transport" if self.request.user.is_staff else "Proposer un transport"

    @property
    def intro(self):
        if self.request.user.is_staff:
            return "Les unités sont ajoutées tout de suite au stock de la station (aucune approbation nécessaire)."
        return "Choisissez la station, le type de transport et le nombre d'unités. Un administrateur validera votre proposition."

    def get_initial(self):
        return {"station": self.request.GET.get("station")}

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "user": self.request.user}

    def form_valid(self, form):
        if not self.request.user.is_staff:
            self.success_message = "Proposition envoyée. Un administrateur doit l'approuver."
            return super().form_valid(form)
        self.success_message = "Transport ajouté à la station."
        response = super().form_valid(form)
        self.object.approuver()
        return response

    def get_success_url(self):
        if self.request.user.is_staff:
            return reverse("mobilite:admin_station", args=[self.object.station_id])
        return super().get_success_url()

    def get_props(self, context):
        props = super().get_props(context)
        if self.request.user.is_staff:
            props["list_url"] = reverse("mobilite:admin")
        return props


class MesReservations(LoginRequiredMixin, InertiaMixin, ListView):
    component = "Mobilite/Reservations"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            return redirect("mobilite:admin_reservations")
        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        return Reservation.objects.filter(user=self.request.user).select_related("depart", "arrivee", "transport", "panne")

    def get_props(self, context):
        now, base = timezone.now(), adresse_telephone(self.request)
        rows = []
        for r in context["object_list"]:
            data = reservation_payload(r, now)
            data["qr_url"] = base + reverse("mobilite:deverrouiller", args=[r.code])  # contenu du QR
            rows.append(data)
        return {"reservations": rows, **alertes_props(self.request.user)}


@login_required
@require_POST
def annuler(request, pk):
    with transaction.atomic():
        r = get_object_or_404(Reservation.objects.select_for_update(), pk=pk, user=request.user)
        if r.annuler():
            messages.success(request, "Réservation annulée.")
    return redirect("mobilite:reservations")


@login_required
@require_POST
def modifier(request, pk):
    """Le citoyen change la date ou le nombre d'unités d'une réservation à venir."""
    with transaction.atomic():
        r = get_object_or_404(Reservation.objects.select_for_update(), pk=pk, user=request.user)
        if r.statut != "confirmee" or r.date_depart < timezone.now():
            messages.error(request, "Seule une réservation confirmée et à venir peut être modifiée.")
            return redirect("mobilite:reservations")
        try:
            date = ReservationForm.base_fields["date_depart"].clean(request.POST.get("date_depart"))
        except ValidationError:
            messages.error(request, "Date de départ invalide.")
            return redirect("mobilite:reservations")
        if date < timezone.now():
            messages.error(request, "La date de départ doit être dans le futur.")
            return redirect("mobilite:reservations")
        try:
            nombre = int(request.POST.get("nombre", ""))
        except ValueError:
            nombre = 0
        if nombre < 1:
            messages.error(request, "Minimum 1 unité.")
            return redirect("mobilite:reservations")
        stock = r.stock_actuel()
        ecart = nombre - r.nombre
        if stock:
            stock = Transport.objects.select_for_update().get(pk=stock.pk)
        if ecart > 0 and (not stock or stock.unites_disponibles < ecart):
            dispo = stock.unites_disponibles if stock else 0
            messages.error(request, f"Pas assez d'unités : vous pouvez en ajouter {dispo} au maximum.")
            return redirect("mobilite:reservations")
        if stock and ecart:
            stock.unites_disponibles -= ecart
            stock.save()
        r.date_depart, r.nombre = date, nombre
        r.save()
    messages.success(request, "Réservation modifiée.")
    return redirect("mobilite:reservations")


@login_required
@require_POST
def terminer(request, pk):
    """« Terminer mon trajet » : les véhicules rejoignent le stock de la station d'arrivée.
    Si le citoyen signale une panne, ce véhicule y passe en maintenance et l'administration le voit."""
    with transaction.atomic():
        r = get_object_or_404(Reservation.objects.select_for_update().select_related("arrivee", "transport"), pk=pk, user=request.user)
        if r.statut == "en_cours":
            permis = Panne.PAR_TYPE.get(r.transport.type, [])
            problemes = [p for p in request.POST.get("problemes", "").split(",") if p in permis]
            r.terminer(en_panne=1 if problemes else 0)
            if problemes:
                Panne.objects.create(reservation=r, station=r.arrivee, type=r.transport.type, problemes=problemes, commentaire=request.POST.get("commentaire", "").strip()[:300])
                messages.success(request, f"Trajet terminé en {r.duree_minutes()} min. Merci pour le signalement : le véhicule part en maintenance à {r.arrivee.nom}.")
            else:
                messages.success(request, f"Trajet terminé en {r.duree_minutes()} min, véhicule rangé à {r.arrivee.nom}. Merci d'avoir roulé vert !")
    return redirect("mobilite:reservations")


# ------------------------------------------------------------------ Administration


class AdminMobilite(StaffRequiredMixin, InertiaMixin, TemplateView):
    """Tableau de gestion de la mobilité (frontend/pages/Admin/Mobilite.jsx)."""

    component = "Admin/Mobilite"

    def get_props(self, context):
        now = timezone.localtime()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        stations = [station_payload(s) for s in stations_with_stock()]
        confirmed = Reservation.objects.filter(statut="confirmee").select_related("depart", "arrivee", "transport", "user")
        upcoming = confirmed.filter(date_depart__gte=now).order_by("date_depart")
        ongoing = Reservation.objects.filter(statut="en_cours").select_related("depart", "arrivee", "transport", "user").order_by("debut")
        return {
            "ongoing": [reservation_payload(r, now, admin=True) for r in ongoing],
            "pannes": [panne_payload(p) for p in pannes_a_reparer()],
            **alertes_props(self.request.user),
            "stations": sorted(stations, key=lambda s: ({"vide": 0, "bas": 1, "ok": 2}[s["level"]], s["units"])),
            "kpis": {
                "stations": len(stations),
                "units": sum(s["units"] for s in stations),
                "maintenance": sum(s["maintenance"] for s in stations),
                "empty": sum(s["level"] == "vide" for s in stations),
                "low": sum(s["level"] == "bas" for s in stations),
                "pending": Transport.objects.filter(statut="en_attente").count(),
                "today": confirmed.filter(date_depart__gte=start, date_depart__lt=start + timedelta(days=1)).count(),
                "upcoming": upcoming.count(),
            },
            "next": [reservation_payload(r, now, admin=True) for r in upcoming[:5]],
            "low_threshold": Station.SEUIL_BAS,
            "urls": {
                "station_create": reverse("mobilite:create"),
                "transport_create": reverse("mobilite:transport_create"),
                "reservations": reverse("mobilite:admin_reservations"),
                "proposals": reverse("mobilite:admin_transports"),
                "public": reverse("mobilite:list"),
                "stats": reverse("mobilite:admin_stats"),
                "bilan": reverse("mobilite:admin_bilan"),
            },
        }


class AdminStatistiques(StaffRequiredMixin, InertiaMixin, TemplateView):
    """Heures de pointe, stations, trajets fréquents, pannes, réservations non récupérées (frontend/pages/Admin/MobiliteStats.jsx)."""

    component = "Admin/MobiliteStats"

    def get_props(self, context):
        periode = self.request.GET.get("periode", "30")
        periode = periode if periode in dict(PERIODES) else "30"
        return {**statistiques(periode), "period": periode, "urls": {"back": reverse("mobilite:admin"), "bilan": reverse("mobilite:admin_bilan")}}


class AdminBilan(StaffRequiredMixin, InertiaMixin, TemplateView):
    """Bilan écologique mois par mois, à présenter au conseil municipal (frontend/pages/Admin/Bilan.jsx)."""

    component = "Admin/Bilan"

    def get_props(self, context):
        return {**bilan(self.request.GET.get("mois")), "urls": {"export": reverse("mobilite:admin_bilan_csv"), "stats": reverse("mobilite:admin_stats")}}


@staff_required
def bilan_csv(request):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="bilan-mobilite.csv"'
    response.write("﻿")  # Excel reconnaît alors l'UTF-8 (accents)
    writer = csv.writer(response, delimiter=";")
    for row in bilan_csv_rows():
        writer.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in row])
    return response


class StationFormMixin(StaffRequiredMixin, InertiaFormMixin):
    """Ajouter / modifier une station (frontend/pages/Mobilite/StationForm.jsx)."""

    model = Station
    form_class = StationForm
    component = "Mobilite/StationForm"

    def get_props(self, context):
        editing = bool(self.object and self.object.pk)
        return {
            **super().get_props(context),
            "editing": editing,
            "action": self.request.path,
            "back_url": reverse("mobilite:admin_station", args=[self.object.pk]) if editing else reverse("mobilite:admin"),
            "stations": [{"id": s.pk, "name": s.nom, "lat": s.latitude, "lng": s.longitude} for s in Station.objects.exclude(pk=getattr(self.object, "pk", None))],
        }

    def get_success_url(self):
        return reverse("mobilite:admin_station", args=[self.object.pk])


class ItemCreate(StationFormMixin, CreateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Station ajoutée. Ajoutez maintenant ses transports.")
        return response


class StationUpdate(StationFormMixin, UpdateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Station modifiée.")
        return response


class AdminStation(StaffRequiredMixin, InertiaMixin, DetailView):
    """Gestion d'une station : stock par type, maintenance, réservations à venir (frontend/pages/Admin/Station.jsx)."""

    model = Station
    component = "Admin/Station"

    def get_props(self, context):
        s, now = self.object, timezone.now()
        stock = Transport.stock().filter(station=s).order_by("type")
        upcoming = s.reservations_a_venir().select_related("depart", "arrivee", "transport", "user").order_by("date_depart")
        present = {t.type for t in stock}
        return {
            "station": {
                **station_payload(Station.objects.prefetch_related(APPROUVES).get(pk=s.pk)),
                "edit_url": reverse("mobilite:station_update", args=[s.pk]),
                "delete_url": reverse("mobilite:station_delete", args=[s.pk]),
                "borne_url": reverse("mobilite:borne", args=[s.pk]),
            },
            "stock": [
                {
                    "id": t.pk,
                    "type": t.type,
                    "type_label": t.get_type_display(),
                    "units": t.unites_disponibles,
                    "maintenance": t.en_maintenance,
                    "update_url": reverse("mobilite:stock_update", args=[t.pk]),
                    "upcoming": upcoming.filter(transport__station=s, transport__type=t.type).aggregate(n=Sum("nombre"))["n"] or 0,
                }
                for t in stock
            ],
            "missing_types": [{"value": v, "label": label} for v, label in Transport.TYPES if v not in present],
            "add_url": reverse("mobilite:transport_create") + f"?station={s.pk}",
            "upcoming": [reservation_payload(r, now, admin=True) for r in upcoming[:20]],
            "upcoming_count": upcoming.count(),
            "pending": [proposal_payload(t) for t in Transport.objects.filter(station=s, statut="en_attente").select_related("station", "propose_par")],
            "pannes": [panne_payload(p) for p in pannes_a_reparer().filter(station=s)],
            "urls": {"back": reverse("mobilite:admin"), "proposals": reverse("mobilite:admin_transports")},
        }


def lan_ip():
    """IP du PC sur le réseau local (aucun paquet n'est envoyé : connect() sur de l'UDP choisit juste l'interface)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return None


def _port(request):
    host = request.get_host()
    return host.rpartition(":")[2] if ":" in host else request.get_port()


def adresse_telephone(request):
    """Début d'URL joignable depuis un téléphone : 127.0.0.1 ne l'est pas, on prend l'IP du PC sur le Wi-Fi."""
    host = request.get_host()
    ip = lan_ip() if host.partition(":")[0] in ("localhost", "127.0.0.1") else None
    return f"{request.scheme}://{ip}:{_port(request)}" if ip else f"{request.scheme}://{host}"


class AdminBorne(StaffRequiredMixin, InertiaMixin, DetailView):
    """Borne de la station : la webcam lit le QR du citoyen et déverrouille le véhicule (frontend/pages/Admin/Borne.jsx)."""

    model = Station
    component = "Admin/Borne"

    def get_props(self, context):
        s = self.object
        return {
            "station": {"name": s.nom, "address": s.adresse},
            "scan_url": reverse("mobilite:borne_scan", args=[s.pk]),
            "back_url": reverse("mobilite:admin_station", args=[s.pk]),
            "phone_url": adresse_telephone(self.request) + reverse("mobilite:reservations"),
            "port": _port(self.request),
        }


def _quand(d, now):
    d = timezone.localtime(d)
    return f"à {d:%H:%M}" if d.date() == timezone.localtime(now).date() else f"le {d:%d/%m} à {d:%H:%M}"


DEVERROUILLE = {"velo": "Vélo déverrouillé", "trottinette": "Trottinette déverrouillée", "scooter": "Scooter déverrouillé", "bus": "Embarquement validé"}


def controle_depart(r, now):
    """(état, titre, texte) : le QR peut-il déverrouiller le véhicule maintenant ? état « pret » = oui."""
    if r.statut == "annulee":
        return "annulee", "Réservation annulée", "Cette réservation a été annulée."
    if r.statut == "en_cours":
        return "en_cours", "Déjà en route", f"Ce trajet a démarré {_quand(r.debut, now)}."
    if r.statut == "terminee":
        return "terminee", "Trajet terminé", "Ce QR a déjà servi."
    if now < r.ouverture():
        return "trop_tot", "Trop tôt", f"Ce QR s'active {_quand(r.ouverture(), now)} (départ prévu {_quand(r.date_depart, now)})."
    if now > r.fermeture():
        return "trop_tard", "Créneau dépassé", f"Le départ était prévu {_quand(r.date_depart, now)}. Il faut réserver un nouveau trajet."
    return "pret", "", ""


def titre_deverrouille(r):
    titre = DEVERROUILLE.get(r.transport.type, "Véhicule déverrouillé")
    return f"{r.nombre} × {titre}" if r.nombre > 1 else titre


def code_du_qr(texte):
    """Le QR contient un lien qui finit par le code ; à la main, on tape « ABCD-2345 »."""
    texte = texte.strip().rstrip("/")
    if "/" in texte:
        texte = texte.rsplit("/", 1)[1]
    return "".join(c for c in texte.upper() if c.isalnum())


@require_POST
@staff_required
def borne_scan(request, pk):
    """La borne a lu un QR : déverrouille le véhicule si la réservation part d'ici, maintenant. Répond en JSON."""
    station = get_object_or_404(Station, pk=pk)
    code = code_du_qr(request.POST.get("code", ""))

    def refus(title, text):
        return JsonResponse({"ok": False, "title": title, "text": text})

    with transaction.atomic():
        r = Reservation.objects.select_for_update().select_related("user", "depart", "arrivee", "transport").filter(code=code).first()
        if not r:
            return refus("QR inconnu", "Ce code ne correspond à aucune réservation.")
        if r.depart_id != station.pk:
            return refus("Mauvaise station", f"Cette réservation part de {r.depart.nom}, pas de {station.nom}.")
        etat, titre, texte = controle_depart(r, timezone.now())
        if etat != "pret":
            return refus(titre, texte)
        r.demarrer()

    nom = r.user.first_name or r.user.get_username()
    return JsonResponse({"ok": True, "title": titre_deverrouille(r), "text": f"Bon trajet {nom} ! Direction {r.arrivee.nom}.", "type": r.transport.type})


class Deverrouiller(InertiaMixin, TemplateView):
    """Page ouverte en scannant le QR d'une réservation avec un téléphone : le véhicule se déverrouille
    (frontend/pages/Mobilite/Deverrouiller.jsx). Le QR fait office de clé : pas besoin d'être connecté."""

    component = "Mobilite/Deverrouiller"

    def reservation(self):
        code = code_du_qr(self.kwargs["code"])
        return Reservation.objects.select_related("user", "depart", "arrivee", "transport").filter(code=code).first()

    def get_props(self, context):
        r, now = self.reservation(), timezone.now()
        if not r:
            return {"state": "inconnu", "title": "QR inconnu", "text": "Ce QR ne correspond à aucune réservation.", "reservation": None}
        etat, titre, texte = controle_depart(r, now)
        # Déverrouillé il y a quelques secondes : écran de succès plutôt que « déjà en route ».
        if etat == "en_cours" and r.debut and now - r.debut < timedelta(seconds=90):
            etat, titre, texte = "deverrouille", titre_deverrouille(r), f"Bon trajet {r.user.first_name or r.user.get_username()} ! Direction {r.arrivee.nom}."
        return {
            "state": etat,
            "title": titre,
            "text": texte,
            "reservation": {
                "from": r.depart.nom,
                "to": r.arrivee.nom,
                "type": r.transport.type,
                "type_label": r.transport.get_type_display(),
                "units": r.nombre,
                "date": iso(r.date_depart),
                "started": iso(r.debut),
                "code": r.code,
            },
        }

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            r = self.reservation()
            if r:
                r = Reservation.objects.select_for_update().select_related("transport").get(pk=r.pk)
                if controle_depart(r, timezone.now())[0] == "pret":
                    r.demarrer()
        return redirect(request.path)


@require_POST
@staff_required
def panne_reparee(request, pk):
    with transaction.atomic():
        p = get_object_or_404(Panne.objects.select_for_update().select_related("station"), pk=pk)
        if p.statut == "a_reparer":
            p.reparer()
            messages.success(request, f"{p.get_type_display()} réparé : il est de nouveau réservable à {p.station.nom}.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("mobilite:admin"))


@require_POST
@staff_required
def admin_terminer(request, pk):
    """Clôture un trajet que le citoyen a oublié de terminer dans l'app."""
    with transaction.atomic():
        r = get_object_or_404(Reservation.objects.select_for_update().select_related("arrivee", "user"), pk=pk)
        if r.statut == "en_cours":
            r.terminer()
            messages.success(request, f"Trajet de {display_name(r.user)} clôturé. Les véhicules sont rangés à {r.arrivee.nom}.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("mobilite:admin"))


@require_POST
@staff_required
def station_supprimer(request, pk):
    s = get_object_or_404(Station, pk=pk)
    n = s.reservations_a_venir().count()
    if n:
        messages.error(request, f"Impossible : {n} réservation(s) à venir utilisent cette station. Annulez-les d'abord.")
        return redirect("mobilite:admin_station", pk=pk)
    nom = s.nom
    s.delete()
    messages.success(request, f"Station « {nom} » supprimée.")
    return redirect("mobilite:admin")


def _entier(value, name):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} : un nombre entier est attendu.")
    if n < 0 or n > 9999:
        raise ValueError(f"{name} : entre 0 et 9999.")
    return n


@require_POST
@staff_required
def stock_update(request, pk):
    """Ajuste le stock d'un type dans une station, ou retire ce type (l'historique est gardé)."""
    with transaction.atomic():
        t = get_object_or_404(Transport.stock().select_for_update(), pk=pk)
        if request.POST.get("action") == "retirer":
            if Reservation.objects.filter(transport__station=t.station_id, transport__type=t.type, statut="confirmee", date_depart__gte=timezone.now()).exists():
                messages.error(request, f"Impossible de retirer « {t.get_type_display()} » : des réservations à venir l'utilisent.")
            else:
                t.statut = "retire"
                t.save()
                messages.success(request, f"« {t.get_type_display()} » retiré de la station.")
            return redirect("mobilite:admin_station", pk=t.station_id)
        try:
            units = _entier(request.POST.get("units"), "Disponibles")
            maintenance = _entier(request.POST.get("maintenance"), "En maintenance")
        except ValueError as e:
            messages.error(request, str(e))
            return redirect("mobilite:admin_station", pk=t.station_id)
        t.unites_disponibles, t.en_maintenance = units, maintenance
        t.save()
        messages.success(request, f"Stock « {t.get_type_display()} » mis à jour : {units} disponible(s), {maintenance} en maintenance.")
    return redirect("mobilite:admin_station", pk=t.station_id)


class AdminReservations(StaffRequiredMixin, InertiaMixin, ListView):
    """Toutes les réservations (frontend/pages/Admin/Reservations.jsx). Les filtres se font côté React."""

    component = "Admin/Reservations"

    def get_queryset(self):
        return Reservation.objects.select_related("depart", "arrivee", "transport", "user").order_by("-date_depart")[:500]

    def get_props(self, context):
        now = timezone.localtime()
        return {
            "reservations": [reservation_payload(r, now, admin=True) for r in context["object_list"]],
            "stations": [{"value": s.pk, "label": s.nom} for s in Station.objects.all()],
            "today": now.date().isoformat(),
            "back_url": reverse("mobilite:admin"),
        }


@require_POST
@staff_required
def admin_annuler(request, pk):
    motif = request.POST.get("motif", "").strip()
    if len(motif) < 3:
        messages.error(request, "Indiquez le motif de l'annulation : le citoyen le verra.")
    else:
        with transaction.atomic():
            r = get_object_or_404(Reservation.objects.select_for_update(), pk=pk)
            if r.annuler(motif[:500]):
                messages.success(request, f"Réservation de {display_name(r.user)} annulée. Les unités sont revenues en station.")
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else reverse("mobilite:admin_reservations"))


class AdminTransports(StaffRequiredMixin, InertiaMixin, ListView):
    """Propositions de transports à approuver (frontend/pages/Admin/Transports.jsx)."""

    component = "Admin/Transports"
    # Sans auteur = ligne de stock créée à l'arrivée d'un trajet, pas une proposition.
    queryset = Transport.objects.exclude(statut="retire").exclude(propose_par__is_staff=True).exclude(propose_par__isnull=True).select_related("station", "propose_par")

    def get_props(self, context):
        rows = [{**proposal_payload(t), "decide_url": reverse("mobilite:transport_decide", args=[t.pk])} for t in context["object_list"]]
        rows.sort(key=lambda r: r["status"] != "en_attente")  # en attente d'abord
        return {"rows": rows, "station_create_url": reverse("mobilite:create"), "back_url": reverse("mobilite:admin")}


@require_POST
@staff_required
def decider(request, pk):
    transport = get_object_or_404(Transport, pk=pk)
    decision = request.POST.get("decision")
    if transport.statut == "en_attente" and decision == "approuve":
        transport.approuver()
        messages.success(request, "Transport approuvé : il est maintenant réservable.")
    elif transport.statut == "en_attente" and decision == "refuse":
        motif = request.POST.get("motif", "").strip()
        if len(motif) < 3:
            messages.error(request, "Indiquez le motif du refus : le citoyen le verra.")
        else:
            transport.statut, transport.motif_refus = "refuse", motif[:500]
            transport.save()
            messages.success(request, "Proposition refusée. Le citoyen voit le motif.")
    return redirect("mobilite:admin_transports")
