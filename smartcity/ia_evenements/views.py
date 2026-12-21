"""
API de recommandation d'événements.
"""

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.http import require_POST
import json

from .service import recommander


@login_required
@require_http_methods(["GET"])
def recommandations(request):
    """
    GET /ia/recommandations/?k=5

    Retourne les k événements recommandés pour l'utilisateur authentifié.
    
    Paramètres:
        k: nombre de recommandations (1-20, défaut=5)
    
    Réponse:
        {
            "source": "model" | "popular",
            "results": [
                {
                    "id": int,
                    "titre": str,
                    "categorie": str,
                    "date": ISO 8601,
                    "score": float
                },
                ...
            ]
        }
    
    Codes:
        200: OK
        400: k invalide ou hors plage
        401: Non authentifié
        403: Interdit
    """
    try:
        k_str = request.GET.get("k", "5")
        k = int(k_str)
        
        if k < 1 or k > 20:
            return JsonResponse(
                {"error": "k doit être entre 1 et 20"},
                status=400
            )
    except (ValueError, TypeError):
        return JsonResponse(
            {"error": "k doit être un entier"},
            status=400
        )

    result = recommander(request.user, k=k)
    return JsonResponse(result)


@require_POST
def generate_event_description(request):
    """API locale du générateur de descriptions d'événements."""
    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "La requête JSON est invalide."}, status=400)

    if not isinstance(payload, dict):
        return JsonResponse({"error": "La requête doit être un objet JSON."}, status=400)
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Connectez-vous pour utiliser le générateur IA."}, status=401)

    action = str(payload.get("mode", payload.get("action", "improve")) or "").strip()
    raw_title = payload.get("title", payload.get("titre", ""))
    raw_description = payload.get("description", "")
    raw_category = payload.get("event_type", payload.get("category", ""))
    title = str("" if raw_title is None else raw_title).strip()
    description = str("" if raw_description is None else raw_description).strip()
    category = str("" if raw_category is None else raw_category).strip()
    if action not in {"description", "improve", "rephrase", "rewrite", "title", "summarize", "correct"}:
        return JsonResponse({"error": "Action IA non prise en charge."}, status=400)

    if action == "description" or (action == "improve" and not description and title):
        effective_action = "description"
        source_text = title
    else:
        effective_action = action
        source_text = description

    try:
        from ai.generator import generate_event_result
        from ai.model_loader import load_generator

        result = generate_event_result(text=source_text, action=effective_action, category=category)
        title_proposal = None
        title_warnings = []
        if effective_action == "improve":
            title_result = generate_event_result(text=source_text, action="title", category=category)
            title_proposal = title_result["text"]
            title_warnings = title_result["warnings"]
        _generator, source = load_generator()
        return JsonResponse({
            "proposal": result["text"],
            "warnings": result["warnings"],
            "title_proposal": title_proposal,
            "title_warnings": title_warnings,
            "action": effective_action,
            "source": source,
        })
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except FileNotFoundError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except RuntimeError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Erreur du générateur IA")
        return JsonResponse(
            {"error": "La génération IA est temporairement indisponible."},
            status=503,
        )
