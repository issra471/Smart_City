"""Endpoints JSON de l'IA (vues fines : toute la logique est dans services.py).

- POST /animaux/ia/predire-espece/ : photo -> top 3 espèces + niveau de confiance ;
- POST /animaux/ia/orienter/       : symptômes + espèce + âge + durée -> orientation ;
- GET  /animaux/ia/config/         : symptômes (libellés), espèces, âges, avertissement.

Authentification obligatoire (JSON 401 pour un anonyme), CSRF géré par le middleware Django (en-tête X-CSRFToken),
limite d'appels par minute et par utilisateur, jamais d'exception brute renvoyée au client.
"""
import json
import logging
from functools import wraps

from django.http import JsonResponse

from . import services
from .services import (
    EntreeInvalide,
    ErreurIA,
    ImageInvalide,
    ImageTropGrosse,
    TAILLE_MAX_PHOTO_MO,
)

logger = logging.getLogger("animaux.ia")

MARGE_ENVELOPPE_MULTIPART = 1024 * 1024  # un envoi multipart pèse un peu plus que le fichier
TAILLE_MAX_JSON = 20 * 1024


def _erreur(message, status, code="erreur"):
    return JsonResponse({"ok": False, "message": message, "erreur": message, "code": code}, status=status)


def endpoint_ia(methode, cle_limite=None):
    """Décorateur commun : connexion obligatoire, méthode, limite d'appels, erreurs en JSON français."""

    def decorateur(vue):
        @wraps(vue)
        def enveloppe(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return _erreur("Connectez-vous pour utiliser l'aide automatique.", 401, "non_connecte")
            if request.method != methode:
                response = _erreur("Méthode non autorisée.", 405)
                response["Allow"] = methode
                return response
            try:
                if cle_limite:
                    services.verifier_limite(request.user.pk, cle_limite)
                return vue(request, *args, **kwargs)
            except ErreurIA as exc:
                if exc.status >= 500:
                    logger.warning("IA indisponible (%s) : %s", request.path, exc.message)
                return _erreur(exc.message, exc.status, exc.code)
            except Exception:  # jamais d'exception brute côté client
                logger.exception("Erreur inattendue sur %s", request.path)
                return _erreur("Suggestion automatique indisponible", 503, "ia_indisponible")

        return enveloppe

    return decorateur


@endpoint_ia("POST", "espece")
def predire_espece_view(request):
    taille_annoncee = int(request.META.get("CONTENT_LENGTH") or 0)
    if taille_annoncee > TAILLE_MAX_PHOTO_MO * 1024 * 1024 + MARGE_ENVELOPPE_MULTIPART:
        raise ImageTropGrosse()  # refusé avant même de lire le corps de la requête
    fichier = request.FILES.get("image") or request.FILES.get("photo")
    if fichier is None:
        raise ImageInvalide("Aucune photo reçue.")
    resultat = services.predire_espece(fichier)  # lue en mémoire, rien n'est conservé
    return JsonResponse({"ok": True, **resultat})


def _donnees_orientation(request):
    """JSON ou formulaire classique -> dict (tout est revalidé par services.orienter)."""
    if "json" in (request.content_type or ""):
        if len(request.body) > TAILLE_MAX_JSON:
            raise EntreeInvalide("Requête trop volumineuse.")
        try:
            donnees = json.loads(request.body or b"{}")
        except ValueError:
            raise EntreeInvalide("Requête illisible (JSON attendu).") from None
        if not isinstance(donnees, dict):
            raise EntreeInvalide("Requête invalide.")
        return donnees
    return {
        "symptomes": request.POST.getlist("symptomes"),
        "espece": request.POST.get("espece"),
        "age": request.POST.get("age"),
        "duree_jours": request.POST.get("duree_jours", 0),
    }


@endpoint_ia("POST", "orienter")
def orienter_view(request):
    d = _donnees_orientation(request)
    resultat = services.orienter(
        d.get("symptomes"),
        d.get("espece"),
        d.get("age"),
        d.get("duree_jours", 0) if d.get("duree_jours") not in (None, "") else 0,
    )
    return JsonResponse({"ok": True, **resultat})


@endpoint_ia("GET")
def config_view(request):
    if request.GET.get("prechauffer") == "1":  # appelé à l'ouverture du formulaire : charge le modèle en tâche de fond
        services.prechauffer_en_arriere_plan()
    return JsonResponse({"ok": True, **services.config_publique()})
