"""Persistance et affichage de l'aide IA d'un signalement : enregistrement sécurisé, détail par rôle, qualité de l'IA.

Règles :
- à l'enregistrement, tout est RECALCULÉ côté serveur (photo et symptômes reçus) : les valeurs d'IA venant du
  navigateur ne sont jamais crues ;
- si l'IA est indisponible, le signalement reste enregistré normalement (aucune PredictionIA, aucune erreur) ;
- un citoyen ne voit que SA propre évaluation (version simple), l'administration voit la carte complète.
"""
import json
import logging

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Count, F, Q
from django.urls import reverse

from ..models import Observation, PredictionIA
from . import services
from .services import ANIMAL_VERS_CLASSE, CLASSE_VERS_ANIMAL, ErreurIA

logger = logging.getLogger("animaux.ia")

TAILLE_MAX_CHAMP_SYMPTOMES = 4000  # le champ `ia_symptomes` reçu du navigateur reste petit
LIBELLES_ANIMAL = dict(Observation.ANIMAUX)


# ------------------------------------------------------------------ Enregistrement
def _lire_symptomes(brut):
    """Liste de symptômes envoyée par le navigateur (JSON dans un champ de formulaire) ; [] si illisible."""
    if not brut or len(brut) > TAILLE_MAX_CHAMP_SYMPTOMES:
        return []
    try:
        valeur = json.loads(brut)
    except ValueError:
        return []
    return valeur if isinstance(valeur, list) else []


def _analyser_photo_enregistree(observation):
    """Refait la prédiction d'espèce à partir de la photo ENREGISTRÉE du signalement (lue en mémoire)."""
    if not observation.photo:
        return None
    try:
        with observation.photo.open("rb") as f:
            contenu = services.lire_image(f)
        return services.predire_espece(contenu)
    except ErreurIA as exc:
        logger.info("Espèce non analysée à l'enregistrement du signalement #%s : %s", observation.pk, exc.message)
    except Exception:
        logger.exception("Analyse de la photo du signalement #%s impossible", observation.pk)
    return None


def enregistrer_prediction_ia(observation, donnees):
    """Crée la PredictionIA d'un nouveau signalement. Ne lève JAMAIS : l'IA ne bloque pas un signalement.

    `donnees` : champs du formulaire (`ia_symptomes` en JSON, `ia_age`, `ia_duree_jours`).
    """
    try:
        espece = _analyser_photo_enregistree(observation)

        orientation = None
        symptomes = _lire_symptomes(donnees.get("ia_symptomes"))
        classe = ANIMAL_VERS_CLASSE.get(observation.animal)  # l'espèce finale du formulaire (« autre » : aucune)
        if symptomes and classe:
            try:
                orientation = services.orienter(symptomes, classe, donnees.get("ia_age"), donnees.get("ia_duree_jours") or 0)
            except ErreurIA as exc:
                logger.info("Orientation non enregistrée pour le signalement #%s : %s", observation.pk, exc.message)

        if espece is None and orientation is None:
            return None

        champs = {"espece_finale": observation.animal}
        if espece is not None:
            champs.update(espece_predite=espece["animal"], confiance_espece=espece["confiance"], top3=espece["top3"])
        if orientation is not None:
            champs.update(
                symptomes=sorted(set(symptomes)),
                age=donnees.get("ia_age"),
                duree_jours=int(donnees.get("ia_duree_jours") or 0),
                urgence_ia=orientation["urgence"],
                prise_en_charge_ia=orientation["prise_en_charge"],
                pistes_ia=orientation["pistes"],
                regle_securite=orientation["regle_securite"],
                version_regles=orientation["version_regles"],
            )
        with transaction.atomic():
            return PredictionIA.objects.create(signalement=observation, **champs)
    except Exception:
        logger.exception("PredictionIA non enregistrée pour le signalement #%s", getattr(observation, "pk", None))
        return None


# ------------------------------------------------------------------ Lecture
def prediction_de(observation):
    """La PredictionIA du signalement, ou None (utilise le select_related s'il a été fait)."""
    try:
        return observation.prediction_ia
    except ObjectDoesNotExist:
        return None


def _peut_voir(observation, user):
    return bool(user.is_authenticated and (user.is_staff or observation.user_id == user.pk))


def resume_ia(observation, user):
    """Badge d'urgence IA des listes (administration et auteur uniquement)."""
    if not _peut_voir(observation, user):
        return None
    pred = prediction_de(observation)
    if pred is None or not pred.urgence_ia:
        return None
    return {"value": pred.urgence_ia, "label": services.LIBELLES_URGENCES.get(pred.urgence_ia, pred.urgence_ia)}


def detail_ia(observation, user):
    """Contenu de la carte « Orientation IA » : complet pour l'administration, simplifié pour l'auteur, rien pour les autres."""
    if not _peut_voir(observation, user):
        return None
    pred = prediction_de(observation)
    if pred is None:
        return None
    try:
        cfg = services.charger_config()
    except ErreurIA:
        cfg = {"libelles": {}, "avertissement": "Aide à la décision. Ne remplace pas un vétérinaire."}
    avertissement = cfg["avertissement"]

    orientation = None
    if pred.urgence_ia:
        orientation = {
            "urgence": pred.urgence_ia,
            "urgence_label": services.LIBELLES_URGENCES.get(pred.urgence_ia, pred.urgence_ia),
            "prise_en_charge": pred.prise_en_charge_ia,
            "prise_en_charge_label": services._libelle(services.LIBELLES_PRISE_EN_CHARGE, pred.prise_en_charge_ia),
            "regle_securite": bool(pred.regle_securite),
        }
    if not user.is_staff:  # l'auteur voit sa propre évaluation, en version simple
        if orientation is None:
            return None
        return {"complet": False, "orientation": orientation, "avertissement": avertissement}

    espece = None
    if pred.espece_predite:
        espece = {
            "animal": pred.espece_predite,
            "label": LIBELLES_ANIMAL.get(pred.espece_predite, pred.espece_predite),
            "confiance": round((pred.confiance_espece or 0) * 100),
            "niveau": services.niveau_confiance(pred.confiance_espece or 0),
        }
    return {
        "complet": True,
        "orientation": orientation,
        "pistes": [
            {"label": services._libelle(services.LIBELLES_PISTES, p["piste"]), "probabilite": round(p["probabilite"] * 100)}
            for p in (pred.pistes_ia or [])
        ],
        "symptomes": [cfg["libelles"].get(s, s) for s in (pred.symptomes or [])],
        "age": services.LIBELLES_AGES.get(pred.age, pred.age) if pred.age else None,
        "duree_jours": pred.duree_jours,
        "espece_ia": espece,
        "espece_finale": LIBELLES_ANIMAL.get(pred.espece_finale, pred.espece_finale),
        "concordance": (pred.espece_predite == pred.espece_finale) if pred.espece_predite else None,
        "top3": [
            {"label": t["libelle"], "probabilite": round(t["probabilite"] * 100)} for t in (pred.top3 or [])
        ],
        "version_regles": pred.version_regles,
        "avertissement": avertissement,
        "date": pred.date_creation.isoformat() if pred.date_creation else None,
    }


# ------------------------------------------------------------------ Page du formulaire
def contexte_formulaire():
    """Données IA transmises à la page « Signaler un animal » (sans charger TensorFlow)."""
    try:
        config = services.config_publique() if services.modeles_presents() else None
    except ErreurIA:
        config = None
    return {
        "actif": config is not None,
        "config": config,
        "urls": {
            "predire_espece": reverse("animaux:ia_predire_espece"),
            "orienter": reverse("animaux:ia_orienter"),
            "config": reverse("animaux:ia_config"),
        },
        "photo_max_mo": services.TAILLE_MAX_PHOTO_MO,
        "formats": list(services.TYPES_MIME_AUTORISES),
        "seuils": {"eleve": services.SEUIL_CONFIANCE_ELEVE, "moyen": services.SEUIL_CONFIANCE_MOYEN},
    }


# ------------------------------------------------------------------ Qualité de l'IA (administration)
def _pct(partie, total):
    return round(100 * partie / total, 1) if total else None


def stats_qualite_ia():
    """Qualité de l'IA par agrégations ORM (3 requêtes, pas de N+1)."""
    avec_espece = Q(espece_predite__isnull=False)
    concorde = avec_espece & Q(espece_predite=F("espece_finale"))
    sure = avec_espece & Q(confiance_espece__gte=services.SEUIL_CONFIANCE_ELEVE)
    g = PredictionIA.objects.aggregate(
        total=Count("pk"),
        especes=Count("pk", filter=avec_espece),
        concordantes=Count("pk", filter=concorde),
        sures=Count("pk", filter=sure),
        sures_concordantes=Count("pk", filter=sure & Q(espece_predite=F("espece_finale"))),
        orientations=Count("pk", filter=Q(urgence_ia__isnull=False)),
        regles_securite=Count("pk", filter=Q(regle_securite=True)),
    )
    par_espece = [
        {
            "animal": r["espece_predite"],
            "label": LIBELLES_ANIMAL.get(r["espece_predite"], r["espece_predite"]),
            "total": r["total"],
            "corrects": r["ok"],
            "taux": _pct(r["ok"], r["total"]),
        }
        for r in PredictionIA.objects.filter(avec_espece)
        .values("espece_predite")
        .annotate(total=Count("pk"), ok=Count("pk", filter=Q(espece_predite=F("espece_finale"))))
        .order_by("espece_predite")
    ]
    repartition = {r["urgence_ia"]: r["n"] for r in PredictionIA.objects.filter(urgence_ia__isnull=False).values("urgence_ia").annotate(n=Count("pk"))}
    return {
        "predictions": g["total"],
        "predictions_espece": g["especes"],
        "concordantes": g["concordantes"],
        "corrections": g["especes"] - g["concordantes"],
        "taux_global": _pct(g["concordantes"], g["especes"]),
        "taux_confiance_elevee": _pct(g["sures_concordantes"], g["sures"]),
        "nb_confiance_elevee": g["sures"],
        "par_espece": par_espece,
        "orientations": g["orientations"],
        "regles_securite": g["regles_securite"],
        "urgences": [
            {"value": u, "label": services.LIBELLES_URGENCES.get(u, u), "total": repartition.get(u, 0)}
            for u in ("surveiller", "consulter_48h", "urgence_immediate")
        ],
        "seuil_eleve": round(services.SEUIL_CONFIANCE_ELEVE * 100),
    }
