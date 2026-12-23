"""Vues des métiers IA du module Transport (sprint 3). Les appels à l'IA sont dans mobilite/ia/."""
import json

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from .badges import bilan_coach
from .ia import assistant, coach, emplacements, maintenance, photos, prediction, rapport, reequilibrage
from .ia.service import IAIndisponible, transcrire
from .models import Panne, Reservation, Station

QUOTA = 20  # messages par citoyen et par fenêtre de 10 minutes : protège le quota gratuit des API
FENETRE = 10 * 60


def _quota_depasse(user):
    cle = f"mobilite:ia:quota:{user.pk}"
    n = cache.get_or_set(cle, 0, FENETRE)
    if n >= QUOTA:
        return True
    cache.incr(cle)
    return False


def _position(valeur):
    """Position du citoyen envoyée par le navigateur, gardée seulement si elle est plausible."""
    try:
        lat, lng = float(valeur["lat"]), float(valeur["lng"])
    except (TypeError, KeyError, ValueError):
        return None
    return {"lat": lat, "lng": lng} if -90 <= lat <= 90 and -180 <= lng <= 180 else None


@login_required
@require_POST
def assistant_mobilite(request):
    """POST JSON {"messages": [{"role", "content"}...], "position": {"lat", "lng"}?} -> réponse de l'assistant."""
    if request.user.is_staff:  # l'administration ne réserve pas de balade
        return JsonResponse({"erreur": "L'assistant de mobilité est réservé aux citoyens."}, status=403)
    try:
        data = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"erreur": "Requête invalide."}, status=400)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Vous avez envoyé beaucoup de messages. Réessayez dans quelques minutes."}, status=429)
    try:
        resultat = assistant.repondre(request.user, data.get("messages"), _position(data.get("position")))
    except IAIndisponible as exc:
        return JsonResponse({"erreur": str(exc)}, status=503)
    return JsonResponse(resultat)


AUDIO_MAX = 8 * 1024 * 1024  # environ 2 minutes de voix


@login_required
@require_POST
def assistant_transcrire(request):
    """POST multipart « audio » (enregistrement du navigateur) -> {"texte"}."""
    if request.user.is_staff:
        return JsonResponse({"erreur": "L'assistant de mobilité est réservé aux citoyens."}, status=403)
    audio = request.FILES.get("audio")
    if not audio:
        return JsonResponse({"erreur": "Aucun enregistrement reçu."}, status=400)
    if audio.size > AUDIO_MAX:
        return JsonResponse({"erreur": "Message vocal trop long (2 minutes maximum)."}, status=400)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Vous avez envoyé beaucoup de messages. Réessayez dans quelques minutes."}, status=429)
    try:
        texte = transcrire(audio.read(), audio.name or "message.webm")
    except IAIndisponible as exc:
        return JsonResponse({"erreur": str(exc)}, status=503)
    if not texte:
        return JsonResponse({"erreur": "Je n'ai rien entendu. Parlez plus près du micro."}, status=422)
    return JsonResponse({"texte": texte})


@require_GET
def disponibilite_prevue(request):
    """GET ?station=ID&quand=AAAA-MM-JJTHH:MM[&nombre=N] -> disponibilité prévue de chaque véhicule de la station.

    Consultable sans compte, comme la carte des stations.
    """
    station = Station.objects.filter(pk=request.GET.get("station") if str(request.GET.get("station", "")).isdigit() else None).first()
    quand = parse_datetime(request.GET.get("quand", "") or "")
    if not station or not quand:
        return JsonResponse({"erreur": "Station ou date invalide."}, status=400)
    if timezone.is_naive(quand):
        quand = timezone.make_aware(quand)
    try:
        nombre = max(1, min(50, int(request.GET.get("nombre", 1))))
    except ValueError:
        nombre = 1
    try:
        types = prediction.prevoir_station(station, quand, nombre)
    except ValueError as exc:
        return JsonResponse({"erreur": str(exc)}, status=400)
    return JsonResponse({"station": station.nom, "quand": timezone.localtime(quand).strftime("%Y-%m-%dT%H:%M"), "types": types})


def cle_analyse_panne(reservation_id):
    return f"mobilite:panne:analyse:{reservation_id}"


@login_required
@require_POST
def analyser_photo_panne(request, pk):
    """POST multipart « photo » pendant le trajet -> problèmes reconnus, gravité et description à vérifier par le citoyen.

    L'analyse est gardée côté serveur une heure : à la fin du trajet, la gravité enregistrée vient d'ici,
    pas du navigateur.
    """
    r = Reservation.objects.filter(pk=pk, user=request.user, statut="en_cours").select_related("transport").first()
    if not r:
        return JsonResponse({"erreur": "Aucun trajet en cours pour cette réservation."}, status=404)
    permis = Panne.PAR_TYPE.get(r.transport.type, [])
    if not permis:
        return JsonResponse({"erreur": "Ce véhicule est entretenu par la ville : pas de déclaration de panne."}, status=400)
    fichier = request.FILES.get("photo")
    if not fichier:
        return JsonResponse({"erreur": "Aucune photo reçue."}, status=400)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Trop de demandes d'un coup. Réessayez dans quelques minutes."}, status=429)
    try:
        jpeg = photos.preparer_photo(fichier)
        analyse = photos.analyser_panne(jpeg, r.transport.type, permis, dict(Panne.PROBLEMES))
    except photos.PhotoInvalide as exc:
        return JsonResponse({"erreur": str(exc)}, status=400)
    except IAIndisponible as exc:
        return JsonResponse({"erreur": str(exc)}, status=503)
    cache.set(cle_analyse_panne(r.pk), analyse, 3600)
    return JsonResponse({"analyse": analyse})


@login_required
@require_GET
def message_coach(request):
    """GET -> {"message", "ia"} : message personnel du coach éco (rédigé par l'IA, une fois par jour)."""
    if request.user.is_staff:
        return JsonResponse({"erreur": "Le coach éco est réservé aux citoyens."}, status=403)
    texte, par_ia = coach.message_du_coach(request.user, bilan_coach(request.user))
    return JsonResponse({"message": texte, "ia": par_ia})


@login_required
@require_GET
def feuille_reequilibrage(request):
    """GET ?horizon&garde -> {"texte", "ia"} : feuille de route de l'équipe terrain, rédigée par l'IA à partir du plan."""
    if not request.user.is_staff:
        return JsonResponse({"erreur": "Réservé à l'administration."}, status=403)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Beaucoup de demandes à l'IA. Réessayez dans quelques minutes."}, status=429)

    def choix(nom, permis, defaut):
        valeur = request.GET.get(nom, "")
        return int(valeur) if valeur.isdigit() and int(valeur) in permis else defaut

    plan = reequilibrage.plan(choix("horizon", reequilibrage.HORIZONS, reequilibrage.HORIZON_DEFAUT), choix("garde", reequilibrage.GARDES, reequilibrage.GARDE_DEFAUT))
    texte, par_ia = reequilibrage.feuille_de_route(plan)
    return JsonResponse({"texte": texte, "ia": par_ia})


@login_required
@require_GET
def ordre_maintenance(request):
    """GET -> {"texte", "ia"} : ordre de travail de l'équipe d'entretien, rédigé par l'IA à partir de la prévision des pannes."""
    if not request.user.is_staff:
        return JsonResponse({"erreur": "Réservé à l'administration."}, status=403)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Beaucoup de demandes à l'IA. Réessayez dans quelques minutes."}, status=429)
    texte, par_ia = maintenance.ordre_de_travail(maintenance.plan())
    return JsonResponse({"texte": texte, "ia": par_ia})


@login_required
@require_GET
def rapport_bilan(request):
    """GET ?mois=AAAA-MM -> {"texte", "ia"} : rapport du bilan écologique pour le conseil municipal, rédigé par l'IA."""
    if not request.user.is_staff:
        return JsonResponse({"erreur": "Réservé à l'administration."}, status=403)
    if _quota_depasse(request.user):
        return JsonResponse({"erreur": "Beaucoup de demandes à l'IA. Réessayez dans quelques minutes."}, status=429)
    from .stats import bilan

    texte, par_ia = rapport.rapport(bilan(request.GET.get("mois")), emplacements.analyse())
    return JsonResponse({"texte": texte, "ia": par_ia})
