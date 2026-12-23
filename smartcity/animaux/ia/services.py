"""Services IA du module Animaux : tout tourne en local dans Django, aucune API externe.

IA 1 : `predire_espece(image)`  -> espèce probable à partir d'une photo (réseau Keras).
IA 2 : `orienter(...)`          -> urgence, prise en charge et pistes à partir des symptômes (modèles scikit-learn
                                   exposés par `modeles/predire_orientation.py`, réutilisé tel quel).

Principes :
- chargement PARESSEUX et UNIQUE des modèles (verrou), jamais à l'import ni au démarrage du serveur ;
- l'IA ne doit JAMAIS empêcher un signalement : toute panne devient une `IAIndisponible` que les vues
  transforment en message discret.
"""
import importlib
import io
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

# Moins de bruit dans les logs TensorFlow (doit être défini AVANT le premier import de TensorFlow).
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

logger = logging.getLogger("animaux.ia")

# ============================================================================ CONSTANTES (un seul endroit)
SEUIL_CONFIANCE_ELEVE = 0.7      # >= : espèce pré-remplie
SEUIL_CONFIANCE_MOYEN = 0.5      # >= : simple suggestion à vérifier ; en dessous : « faible »
TAILLE_IMAGE = (224, 224)        # taille attendue par le modèle d'espèce
TAILLE_MAX_PHOTO_MO = 5          # photo acceptée par l'analyse IA (le signalement accepte 8 Mo, sans analyse au-delà)
FORMATS_AUTORISES = ("JPEG", "PNG", "WEBP")  # formats réels (détectés par Pillow, pas l'extension)
TYPES_MIME_AUTORISES = ("image/jpeg", "image/png", "image/webp")
LIMITE_APPELS_PAR_MINUTE = 20    # par utilisateur et par type d'appel
DUREE_MIN_JOURS, DUREE_MAX_JOURS = 0, 365
MAX_PIXELS = 40_000_000          # protège contre les images « bombes » (décompression énorme)
DELAI_NOUVEL_ESSAI_S = 60        # après un échec de chargement, on attend avant de réessayer

DOSSIER_MODELES = Path(__file__).resolve().parent / "modeles"
FICHIER_MODELE_ESPECE = DOSSIER_MODELES / "modele_espece.keras"
FICHIER_CLASSES = DOSSIER_MODELES / "classes_espece.json"
FICHIER_CONFIG = DOSSIER_MODELES / "config_symptomes.json"
MODULE_ORIENTATION = "animaux.ia.modeles.predire_orientation"

# Classes de l'IA 1 -> valeurs du champ `Observation.animal`. « autre » n'a pas de classe IA : jamais suggéré.
CLASSE_VERS_ANIMAL = {
    "chat": "chat",
    "chien": "chien",
    "oiseau": "oiseau",
    "tortue": "tortue",
    "petit_mammifere": "petit",
}
ANIMAL_VERS_CLASSE = {animal: classe for classe, animal in CLASSE_VERS_ANIMAL.items()}

LIBELLES_ESPECES = {
    "chien": "Chien",
    "chat": "Chat",
    "oiseau": "Oiseau",
    "tortue": "Tortue",
    "petit_mammifere": "Petit mammifère",
}
LIBELLES_AGES = {"jeune": "Jeune", "adulte": "Adulte", "age": "Âgé"}
LIBELLES_URGENCES = {
    "surveiller": "Surveiller",
    "consulter_48h": "Consulter sous 48 h",
    "urgence_immediate": "Urgence immédiate",
}
# Libellés d'affichage des sorties du modèle (les clés viennent des modèles entraînés).
LIBELLES_PRISE_EN_CHARGE = {
    "veterinaire": "Vétérinaire",
    "refuge": "Refuge",
    "association": "Association de protection animale",
    "controle_animalier": "Contrôle animalier",
}
LIBELLES_PISTES = {
    "autre": "Autre cause",
    "denutrition": "Dénutrition",
    "infection": "Infection",
    "intoxication": "Intoxication",
    "parasites": "Parasites",
    "traumatisme": "Traumatisme",
}


# ============================================================================ ERREURS
class ErreurIA(Exception):
    """Base des erreurs IA : porte un message lisible en français et un code HTTP."""

    status = 500
    code = "erreur"
    message_defaut = "Une erreur est survenue pendant l'analyse."

    def __init__(self, message=None):
        self.message = message or self.message_defaut
        super().__init__(self.message)


class IAIndisponible(ErreurIA):
    status = 503
    code = "ia_indisponible"
    message_defaut = "Suggestion automatique indisponible"


class ImageInvalide(ErreurIA):
    status = 400
    code = "image_invalide"
    message_defaut = "Ce fichier n'est pas une image valide (JPEG, PNG ou WebP)."


class ImageTropGrosse(ErreurIA):
    status = 413
    code = "image_trop_grosse"
    message_defaut = f"La photo est trop lourde pour l'analyse ({TAILLE_MAX_PHOTO_MO} Mo maximum)."


class EntreeInvalide(ErreurIA):
    status = 400
    code = "entree_invalide"
    message_defaut = "Les informations envoyées sont invalides."


class LimiteDepassee(ErreurIA):
    status = 429
    code = "limite"
    message_defaut = "Trop de demandes : patientez une minute avant de relancer l'analyse."


def _libelle(table, valeur):
    """Libellé d'une valeur ; à défaut, la valeur du modèle rendue lisible."""
    return table.get(valeur) or str(valeur).replace("_", " ").capitalize()


# ============================================================================ LIMITE D'APPELS
_verrou_limite = threading.Lock()
_appels = defaultdict(deque)  # (type d'appel, utilisateur) -> instants des appels de la dernière minute


def verifier_limite(utilisateur_id, cle):
    """Lève LimiteDepassee au-delà de LIMITE_APPELS_PAR_MINUTE appels par minute et par utilisateur."""
    maintenant = time.monotonic()
    with _verrou_limite:
        file = _appels[(cle, utilisateur_id)]
        while file and maintenant - file[0] > 60:
            file.popleft()
        if len(file) >= LIMITE_APPELS_PAR_MINUTE:
            raise LimiteDepassee()
        file.append(maintenant)


def reinitialiser_limites():
    """Remet les compteurs à zéro (tests)."""
    with _verrou_limite:
        _appels.clear()


# ============================================================================ CONFIGURATION (symptômes, espèces, âges)
_verrou_config = threading.Lock()
_config = None


def charger_config():
    """Lit config_symptomes.json (une seule fois). Ne charge AUCUN modèle."""
    global _config
    if _config is None:
        with _verrou_config:
            if _config is None:
                try:
                    with open(FICHIER_CONFIG, encoding="utf-8") as f:
                        _config = json.load(f)
                except (OSError, ValueError) as exc:
                    logger.error("Configuration des symptômes illisible : %s", exc)
                    raise IAIndisponible() from exc
    return _config


def config_publique():
    """Données pour construire le formulaire sans rien coder en dur côté React."""
    cfg = charger_config()
    critiques = set(cfg["critiques"])
    return {
        "symptomes": [
            {"value": s, "label": cfg["libelles"].get(s, s), "critique": s in critiques} for s in cfg["symptomes"]
        ],
        "especes": [
            {"value": e, "label": _libelle(LIBELLES_ESPECES, e), "animal": CLASSE_VERS_ANIMAL.get(e)}
            for e in cfg["especes"]
        ],
        "ages": [{"value": a, "label": _libelle(LIBELLES_AGES, a)} for a in cfg["ages"]],
        "urgences": [{"value": u, "label": _libelle(LIBELLES_URGENCES, u)} for u in cfg["urgences"]],
        "avertissement": cfg["avertissement"],
        "version_regles": cfg.get("version_regles", ""),
        "duree_max_jours": DUREE_MAX_JOURS,
    }


def modeles_presents():
    """Vérification légère (sans charger TensorFlow) : les fichiers livrés sont-ils là ?"""
    if os.environ.get("ANIMAUX_IA_DESACTIVEE") == "1":
        return False
    return FICHIER_MODELE_ESPECE.exists() and FICHIER_CLASSES.exists() and FICHIER_CONFIG.exists()


# ============================================================================ IA 1 : PHOTO -> ESPÈCE
_verrou_chargement = threading.Lock()   # un seul chargement, même avec des requêtes simultanées
_verrou_inference = threading.Lock()    # une prédiction à la fois (modèle partagé entre les threads)
_etat_espece = {"modele": None, "classes": None, "echec_a": None}


def _charger_modele_espece():
    """Singleton paresseux : charge TensorFlow + le modèle au premier appel, avec un passage à vide de préchauffage.

    Le serveur de développement Django lance un processus parent et un enfant qui recharge le code : comme rien
    n'est chargé avant la première requête, seul le processus qui sert les requêtes charge TensorFlow.
    """
    if _etat_espece["modele"] is not None:
        return _etat_espece["modele"], _etat_espece["classes"]
    with _verrou_chargement:
        if _etat_espece["modele"] is not None:  # un autre thread l'a chargé pendant l'attente
            return _etat_espece["modele"], _etat_espece["classes"]
        if not modeles_presents():
            raise IAIndisponible()
        echec = _etat_espece["echec_a"]
        if echec is not None and time.monotonic() - echec < DELAI_NOUVEL_ESSAI_S:
            raise IAIndisponible()
        try:
            debut = time.monotonic()
            with open(FICHIER_CLASSES, encoding="utf-8") as f:
                classes = list(json.load(f))  # l'ordre des classes vient du fichier, jamais du code
            import numpy as np
            import keras

            modele = keras.models.load_model(FICHIER_MODELE_ESPECE, compile=False)
            sortie = modele(np.zeros((1, *TAILLE_IMAGE, 3), dtype="float32"), training=False)  # préchauffage
            if int(sortie.shape[-1]) != len(classes):
                raise ValueError(f"Le modèle a {sortie.shape[-1]} sorties pour {len(classes)} classes.")
            _etat_espece.update(modele=modele, classes=classes, echec_a=None)
            logger.info("Modèle d'espèce chargé en %.1f s (classes : %s)", time.monotonic() - debut, classes)
        except Exception as exc:  # TensorFlow absent, fichier corrompu, mémoire insuffisante...
            _etat_espece["echec_a"] = time.monotonic()
            logger.exception("Chargement du modèle d'espèce impossible")
            raise IAIndisponible() from exc
    return _etat_espece["modele"], _etat_espece["classes"]


def reinitialiser_modele_espece():
    """Oublie le modèle chargé (tests)."""
    with _verrou_chargement:
        _etat_espece.update(modele=None, classes=None, echec_a=None)


def prechauffer_en_arriere_plan():
    """Lance le chargement du modèle dans un thread : la 1re analyse n'attend plus (le chargement dure ~30 s).

    Sans effet si le modèle est déjà chargé ; le verrou garantit un seul chargement même si plusieurs appels se croisent.
    """
    if _etat_espece["modele"] is not None or not modeles_presents():
        return False

    def charger():
        try:
            _charger_modele_espece()
        except ErreurIA:
            pass  # déjà journalisé : la suggestion restera simplement indisponible

    threading.Thread(target=charger, name="ia-prechauffage", daemon=True).start()
    return True


def niveau_confiance(probabilite):
    """« eleve » (>= 0,7), « moyen » (>= 0,5) ou « faible »."""
    if probabilite >= SEUIL_CONFIANCE_ELEVE:
        return "eleve"
    if probabilite >= SEUIL_CONFIANCE_MOYEN:
        return "moyen"
    return "faible"


def lire_image(fichier):
    """Lit l'image EN MÉMOIRE (aucun fichier temporaire conservé) en respectant la taille maximale."""
    maximum = TAILLE_MAX_PHOTO_MO * 1024 * 1024
    if isinstance(fichier, (bytes, bytearray)):
        contenu = bytes(fichier)
    else:
        taille = getattr(fichier, "size", None)
        if taille is not None and taille > maximum:
            raise ImageTropGrosse()
        try:
            if hasattr(fichier, "seek"):
                fichier.seek(0)
            contenu = fichier.read(maximum + 1)
        except (OSError, ValueError) as exc:
            raise ImageInvalide() from exc
    if len(contenu) > maximum:
        raise ImageTropGrosse()
    if not contenu:
        raise ImageInvalide("Le fichier envoyé est vide.")
    return contenu


def preparer_image(contenu):
    """Valide VRAIMENT l'image avec Pillow puis la met en tableau float32 (224, 224, 3), valeurs 0 à 255.

    Pas de division par 255 ni de preprocess_input : la mise à l'échelle est déjà DANS le modèle.
    """
    import numpy as np
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(contenu)) as image:
            if image.format not in FORMATS_AUTORISES:
                raise ImageInvalide("Format non autorisé : utilisez une photo JPEG, PNG ou WebP.")
            if image.width * image.height > MAX_PIXELS:
                raise ImageInvalide("L'image est trop grande (nombre de pixels excessif).")
            image.verify()  # contrôle l'intégrité du fichier (le contenu, pas l'extension)
        with Image.open(io.BytesIO(contenu)) as image:
            image = ImageOps.exif_transpose(image)  # respecte l'orientation des photos de téléphone
            image = image.convert("RGB")
            image = image.resize(TAILLE_IMAGE, Image.Resampling.BILINEAR)
            return np.asarray(image, dtype="float32")
    except ErreurIA:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        raise ImageInvalide() from exc


def _inferer(tableau):
    """Probabilités du modèle pour une image préparée (isolé pour pouvoir être simulé dans les tests)."""
    modele, classes = _charger_modele_espece()
    try:
        with _verrou_inference:
            sortie = modele(tableau[None, ...], training=False)
        probas = [float(p) for p in sortie.numpy()[0]]
    except Exception as exc:
        logger.exception("Prédiction d'espèce impossible")
        raise IAIndisponible() from exc
    return probas, classes


def interpreter_probabilites(probas, classes):
    """Top 3 + niveau de confiance à partir des probabilités (logique pure, testable sans modèle)."""
    classement = sorted(zip(classes, probas), key=lambda t: -t[1])[:3]
    top3 = [
        {
            "classe": classe,
            "animal": CLASSE_VERS_ANIMAL.get(classe),
            "libelle": _libelle(LIBELLES_ESPECES, classe),
            "probabilite": round(float(p), 4),
        }
        for classe, p in classement
    ]
    meilleur = top3[0]
    return {
        "top3": top3,
        "classe": meilleur["classe"],
        "animal": meilleur["animal"],
        "confiance": meilleur["probabilite"],
        "niveau": niveau_confiance(meilleur["probabilite"]),
    }


def predire_espece(fichier_image):
    """Photo -> top 3 [(classe, probabilité)] + niveau (« eleve » / « moyen » / « faible »)."""
    contenu = lire_image(fichier_image)
    tableau = preparer_image(contenu)
    probas, classes = _inferer(tableau)
    return interpreter_probabilites(probas, classes)


# ============================================================================ IA 2 : SYMPTÔMES -> ORIENTATION
_verrou_orientation = threading.Lock()
_module_orientation = None


def _charger_module_orientation():
    """Importe `predire_orientation.py` (livré, non modifié) au premier usage : ses 3 modèles joblib sont lus à l'import."""
    global _module_orientation
    if _module_orientation is not None:
        return _module_orientation
    with _verrou_orientation:
        if _module_orientation is None:
            if os.environ.get("ANIMAUX_IA_DESACTIVEE") == "1":
                raise IAIndisponible()
            try:
                _module_orientation = importlib.import_module(MODULE_ORIENTATION)
            except Exception as exc:  # joblib/scikit-learn absents ou versions différentes, fichier manquant...
                logger.exception("Chargement des modèles d'orientation impossible")
                raise IAIndisponible() from exc
    return _module_orientation


def reinitialiser_module_orientation():
    """Oublie le module chargé (tests)."""
    global _module_orientation
    with _verrou_orientation:
        _module_orientation = None


def normaliser_espece(valeur):
    """Accepte une classe IA (« petit_mammifere ») ou une valeur du formulaire (« petit »)."""
    valeur = (valeur or "").strip() if isinstance(valeur, str) else ""
    return ANIMAL_VERS_CLASSE.get(valeur, valeur)


def valider_entrees_orientation(symptomes, espece, age, duree_jours):
    """Validation côté serveur : renvoie (symptômes, espèce, âge, durée) propres ou lève EntreeInvalide."""
    cfg = charger_config()
    if not isinstance(symptomes, (list, tuple)):
        raise EntreeInvalide("La liste des symptômes est invalide.")
    propres = []
    for s in symptomes:
        if not isinstance(s, str) or s not in cfg["symptomes"]:
            raise EntreeInvalide("Symptôme inconnu : " + str(s)[:40])
        if s not in propres:
            propres.append(s)
    if not propres:
        raise EntreeInvalide("Cochez au moins un symptôme.")
    espece = normaliser_espece(espece)
    if espece not in cfg["especes"]:
        raise EntreeInvalide("Choisissez une espèce parmi : " + ", ".join(_libelle(LIBELLES_ESPECES, e) for e in cfg["especes"]) + ".")
    if age not in cfg["ages"]:
        raise EntreeInvalide("Âge approximatif invalide.")
    if isinstance(duree_jours, bool) or isinstance(duree_jours, float) and not duree_jours.is_integer():
        raise EntreeInvalide("La durée doit être un nombre entier de jours.")
    try:
        duree = int(str(duree_jours).strip()) if isinstance(duree_jours, str) else int(duree_jours)
    except (TypeError, ValueError):
        raise EntreeInvalide("La durée doit être un nombre entier de jours.") from None
    if not DUREE_MIN_JOURS <= duree <= DUREE_MAX_JOURS:
        raise EntreeInvalide(f"La durée doit être comprise entre {DUREE_MIN_JOURS} et {DUREE_MAX_JOURS} jours.")
    return propres, espece, age, duree


def orienter(symptomes, espece, age, duree_jours):
    """Urgence, prise en charge et pistes probables (aide à la décision) via `predire_orientation` du module livré.

    La règle de sécurité (convulsions, inconscient, ingestion toxique, respiration difficile => urgence immédiate
    sans passer par le modèle) est dans ce module : elle n'est pas réimplémentée ici.
    """
    symptomes, espece, age, duree = valider_entrees_orientation(symptomes, espece, age, duree_jours)
    module = _charger_module_orientation()
    try:
        brut = module.predire_orientation(symptomes, espece, age, duree)
    except ValueError as exc:  # filet de sécurité : le module revalide ses entrées
        raise EntreeInvalide(str(exc)) from exc
    except Exception as exc:
        logger.exception("Orientation impossible")
        raise IAIndisponible() from exc
    cfg = charger_config()
    return {
        "urgence": brut["urgence"],
        "urgence_libelle": _libelle(LIBELLES_URGENCES, brut["urgence"]),
        "regle_securite": bool(brut["regle_securite"]),
        "prise_en_charge": brut["prise_en_charge"],
        "prise_en_charge_libelle": _libelle(LIBELLES_PRISE_EN_CHARGE, brut["prise_en_charge"]),
        "pistes": [
            {"piste": p["piste"], "libelle": _libelle(LIBELLES_PISTES, p["piste"]), "probabilite": p["probabilite"]}
            for p in brut["pistes"]
        ],
        "avertissement": brut.get("avertissement") or cfg["avertissement"],
        "version_regles": cfg.get("version_regles", ""),
    }
