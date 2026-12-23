"""Déclaration de panne par photo (sprint 3) : Gemini regarde la photo du véhicule et prépare la déclaration.

Le citoyen garde la main : l'IA coche les problèmes reconnus, rédige une description et estime la gravité ;
il corrige si besoin puis valide. La gravité est calculée côté serveur (le navigateur ne peut pas la choisir)
et sert à l'administration pour réparer d'abord les véhicules dangereux.
"""

import io

from PIL import Image, ImageOps, UnidentifiedImageError

from . import rag, service

PHOTO_MAX = 10 * 1024 * 1024  # 10 Mo : une photo de téléphone récent
COTE_MAX = 1280  # pixels : assez pour voir un frein ou un pneu, et beaucoup moins de données à envoyer
GRAVITES = ["grave", "moyenne", "legere", "aucune"]
TYPES_VEHICULE = ["velo", "trottinette", "scooter", "bus", "autre", "aucun"]
NOMS = {"velo": "un vélo", "trottinette": "une trottinette électrique", "scooter": "un scooter électrique", "bus": "un bus électrique", "autre": "un autre véhicule"}


class PhotoInvalide(ValueError):
    pass


def preparer_photo(fichier):
    """Fichier envoyé -> JPEG redressé (orientation du téléphone) et réduit. Refuse ce qui n'est pas une image."""
    if fichier.size > PHOTO_MAX:
        raise PhotoInvalide("Photo trop lourde (10 Mo au maximum).")
    try:
        img = Image.open(fichier)
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise PhotoInvalide("Ce fichier n'est pas une photo lisible (JPEG, PNG, HEIC converti…).") from exc
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((COTE_MAX, COTE_MAX))
    sortie = io.BytesIO()
    img.save(sortie, "JPEG", quality=85, optimize=True)
    return sortie.getvalue()


def analyser_panne(photo_jpeg, type_attendu, problemes_permis, libelles):
    """Analyse la photo d'un véhicule en panne. Renvoie un dict prêt pour le formulaire du citoyen."""
    regles = rag.contexte("reconnaître les problèmes d'un véhicule en panne et leur gravité", k=3, sources=["pannes"])
    schema = {
        "type": "object",
        "properties": {
            "vehicule_visible": {"type": "boolean", "description": "Un véhicule (ou une partie de véhicule) est-il visible ?"},
            "type_detecte": {"type": "string", "enum": TYPES_VEHICULE},
            "problemes": {"type": "array", "items": {"type": "string", "enum": problemes_permis}},
            "gravite": {"type": "string", "enum": GRAVITES},
            "description": {"type": "string", "description": "Une ou deux phrases en français, ce qu'on voit sur la photo"},
            "confiance": {"type": "number", "description": "Entre 0 et 1"},
        },
        "required": ["vehicule_visible", "type_detecte", "problemes", "gravite", "description", "confiance"],
    }
    consigne = (
        f"Tu es le technicien de maintenance d'un service de mobilité partagée. Le citoyen déclare une panne sur {NOMS.get(type_attendu, type_attendu)}.\n"
        f"Regarde la photo et identifie les problèmes visibles parmi : {', '.join(f'{p} ({libelles[p]})' for p in problemes_permis)}.\n"
        "Règles :\n"
        "- Ne coche un problème que s'il est réellement visible ou très probable sur la photo. N'invente rien ; si rien n'est visible, laisse la liste vide.\n"
        "- « autre » couvre : guidon tordu, selle arrachée, béquille cassée, cadre fissuré, écran cassé.\n"
        "- Gravité : « grave » si le véhicule est dangereux, « moyenne » s'il roule mal, « legere » pour un défaut d'usage, « aucune » si aucun problème n'est visible.\n"
        "- type_detecte : le type de véhicule que montre la photo (« aucun » si ce n'est pas un véhicule).\n"
        "- description : factuelle, en français, sans formule de politesse, 200 caractères au maximum.\n\n"
        f"Documents de la ville :\n{regles}"
    )
    r = service.analyser_image(photo_jpeg, "image/jpeg", consigne, schema)

    problemes = [p for p in r.get("problemes", []) if p in problemes_permis]
    type_detecte = r.get("type_detecte") if r.get("type_detecte") in TYPES_VEHICULE else "autre"
    gravite = r.get("gravite") if r.get("gravite") in GRAVITES else "moyenne"
    try:
        confiance = max(0.0, min(1.0, float(r.get("confiance", 0.5))))
    except (TypeError, ValueError):
        confiance = 0.5
    visible = bool(r.get("vehicule_visible"))

    # Contrôles de cohérence côté ville : on prévient le citoyen au lieu de cocher n'importe quoi.
    avertissement = ""
    if not visible or type_detecte == "aucun":
        avertissement, problemes, gravite = "On ne voit pas de véhicule sur cette photo. Reprenez-la en cadrant le véhicule.", [], "aucune"
    elif type_detecte not in (type_attendu, "autre"):
        avertissement = f"La photo semble montrer {NOMS.get(type_detecte, type_detecte)}, pas {NOMS.get(type_attendu, type_attendu)}. Vérifiez avant d'envoyer."
    elif not problemes:
        avertissement = "Aucun problème visible sur la photo : cochez vous-même ce qui ne va pas, ou reprenez une photo plus proche."
    if problemes and gravite == "aucune":
        gravite = "legere"

    return {
        "problemes": problemes,
        "gravite": gravite,
        "description": str(r.get("description", "")).strip()[:300],
        "type_detecte": type_detecte,
        "confiance": round(confiance, 2),
        "avertissement": avertissement,
    }
