"""Module de prédiction paresseux et tolérant aux pannes pour le Marché local.

Garanties :
- Aucun appel réseau ni API externe : uniquement les artefacts locaux dans `ml/artifacts/`.
- Chargement paresseux (une seule fois par processus) lors du premier appel.
- Aucune exception ne sort de `estimer_prix(...)`.
- Repli automatique sur `baseline_medians.json` (statut `mode_degrade`) si le modèle principal
  est absent, corrompu ou si une dépendance ML manque.
- Aucune donnée personnelle n'est écrite dans les logs.
"""
import json
import logging
import math
import threading

from .config import (
    BASELINE_ARTIFACT,
    MARGE_BASSE_DEFAUT,
    MARGE_HAUTE_DEFAUT,
    MARKETPLACE_CATEGORIES,
    MAX_DESCRIPTION_LEN,
    MAX_TITRE_LEN,
    MIN_SAMPLES_CATEGORY_UNIT,
    MIN_SAMPLES_FAMILY,
    MODEL_ARTIFACT,
)
from .text_utils import detect_bio, detect_famille, extract_quantity_unit, normalize_text

logger = logging.getLogger(__name__)

_LOCK = threading.Lock()
_CACHE = {
    "model_loaded": False,
    "model_bundle": None,
    "model_error": None,
    "baseline_loaded": False,
    "baseline_data": None,
}


def reset_predictor_cache():
    """Réinitialise le cache en mémoire (utile pour les tests unitaires)."""
    with _LOCK:
        _CACHE["model_loaded"] = False
        _CACHE["model_bundle"] = None
        _CACHE["model_error"] = None
        _CACHE["baseline_loaded"] = False
        _CACHE["baseline_data"] = None


def _load_model_bundle():
    """Charge paresseusement le modèle principal (joblib + scikit-learn) une seule fois."""
    with _LOCK:
        if _CACHE["model_loaded"]:
            return _CACHE["model_bundle"]
        _CACHE["model_loaded"] = True
        try:
            if not MODEL_ARTIFACT.exists():
                logger.warning("Modèle de prix principal introuvable : %s", MODEL_ARTIFACT.name)
                _CACHE["model_error"] = "fichier_absent"
                return None
            import joblib  # Import paresseux pour ne pas alourdir le démarrage Django

            bundle = joblib.load(MODEL_ARTIFACT)
            if not isinstance(bundle, dict) or "estimator" not in bundle:
                logger.warning("Artefact de modèle de prix invalide.")
                _CACHE["model_error"] = "artefact_invalide"
                return None
            _CACHE["model_bundle"] = bundle
            logger.info("Modèle de prix chargé (version=%s, type=%s).", bundle.get("version"), bundle.get("model_key"))
            return bundle
        except Exception as exc:
            logger.error("Impossible de charger le modèle de prix principal : %s", exc.__class__.__name__)
            _CACHE["model_error"] = exc.__class__.__name__
            return None


def _load_baseline_data():
    """Charge paresseusement le fichier JSON léger de repli (bibliothèque standard uniquement)."""
    with _LOCK:
        if _CACHE["baseline_loaded"]:
            return _CACHE["baseline_data"]
        _CACHE["baseline_loaded"] = True
        try:
            if not BASELINE_ARTIFACT.exists():
                logger.warning("Fichier baseline de repli introuvable : %s", BASELINE_ARTIFACT.name)
                return None
            data = json.loads(BASELINE_ARTIFACT.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return None
            _CACHE["baseline_data"] = data
            return data
        except Exception as exc:
            logger.error("Impossible de charger la baseline de repli : %s", exc.__class__.__name__)
            return None


def _has_enough_support(counts: dict, famille: str, categorie: str, unite_std: str, min_fam: int, min_cat: int) -> bool:
    """Vérifie que la famille ou la catégorie+unité dispose d'assez d'exemples d'entraînement."""
    fk = f"{famille}__{unite_std}"
    ck = f"{categorie}__{unite_std}"
    fam_cnt = (counts.get("family_unit_counts") or {}).get(fk, 0)
    cat_cnt = (counts.get("category_unit_counts") or {}).get(ck, 0)
    if famille != "autre_famille" and fam_cnt >= min_fam:
        return True
    if cat_cnt >= min_cat:
        return True
    return False


def _predict_from_baseline(baseline: dict, famille: str, categorie: str, unite_std: str):
    """Calcule une estimation médiane en mode dégradé (sans sklearn ni joblib)."""
    fk = f"{famille}__{unite_std}"
    ck = f"{categorie}__{unite_std}"
    min_fam = int((baseline.get("seuils_effectif") or {}).get("min_samples_family", MIN_SAMPLES_FAMILY))
    min_cat = int((baseline.get("seuils_effectif") or {}).get("min_samples_category_unit", MIN_SAMPLES_CATEGORY_UNIT))

    fam_med = baseline.get("family_unit_log_median") or {}
    cat_med = baseline.get("category_unit_log_median") or {}
    fam_cnt = baseline.get("family_unit_counts") or {}
    cat_cnt = baseline.get("category_unit_counts") or {}

    if famille != "autre_famille" and fk in fam_med and fam_cnt.get(fk, 0) >= min_fam:
        return float(fam_med[fk])
    if ck in cat_med and cat_cnt.get(ck, 0) >= min_cat:
        return float(cat_med[ck])
    return None


def _unavailable_response(quantite_est: float = 1.0, unite_est: str = "piece", extraction_src: str = "defaut_piece", famille: str = "autre_famille", version: str = ""):
    return {
        "statut": "indisponible",
        "prix_estime": None,
        "prix_bas": None,
        "prix_haut": None,
        "quantite_estimee": quantite_est,
        "unite_estimee": unite_est,
        "extraction_source": extraction_src,
        "famille_produit": famille,
        "marge_basse": MARGE_BASSE_DEFAUT,
        "marge_haute": MARGE_HAUTE_DEFAUT,
        "version_modele": version,
    }


def estimer_prix(titre, description="", categorie="autre", quantite=None, unite=None, bio=False):
    """Estime la fourchette de prix raisonnable (en DT) d'un produit du Marché local.

    Note importante sur `quantite` (Option 1 validée à l'Étape 0) :
    Le champ `Produit.quantite` du projet représente le STOCK disponible en vente, et non
    la contenance d'un article. On extrait donc la quantité/unité par article depuis `titre`
    et `description` par regex, avec repli sur `unite` (si `kg`, `litre` ou `g` pour 1 unité).

    Ne lève JAMAIS d'exception.
    """
    try:
        titre_s = str(titre or "").strip()[:MAX_TITRE_LEN]
        desc_s = str(description or "").strip()[:MAX_DESCRIPTION_LEN]
        cat_s = str(categorie or "autre").strip().lower()
        if cat_s not in MARKETPLACE_CATEGORIES:
            cat_s = "autre"

        # Extraction quantité/unité PAR ARTICLE (sans jamais multiplier par le stock)
        qty_est, unite_est, extraction_src = extract_quantity_unit(
            titre_s, desc_s, fallback_unite_produit=unite
        )
        qty_est = max(float(qty_est), 1e-4)
        famille = detect_famille(titre_s, desc_s)
        est_bio = 1.0 if (bio or detect_bio(titre_s, desc_s)) else 0.0
        nom_norm = normalize_text(titre_s)

        if not nom_norm:
            return {
                "statut": "pas_assez_de_donnees",
                "prix_estime": None,
                "prix_bas": None,
                "prix_haut": None,
                "quantite_estimee": qty_est,
                "unite_estimee": unite_est,
                "extraction_source": extraction_src,
                "famille_produit": famille,
                "marge_basse": MARGE_BASSE_DEFAUT,
                "marge_haute": MARGE_HAUTE_DEFAUT,
                "version_modele": "",
            }

        # 1. Tentative avec le modèle principal
        bundle = _load_model_bundle()
        if bundle is not None:
            try:
                version = str(bundle.get("version") or "")
                counts = bundle.get("counts") or {}
                seuils_eff = bundle.get("seuils_effectif") or {}
                min_fam = int(seuils_eff.get("min_samples_family", MIN_SAMPLES_FAMILY))
                min_cat = int(seuils_eff.get("min_samples_category_unit", MIN_SAMPLES_CATEGORY_UNIT))
                q_log = bundle.get("quantiles_log") or {}
                q_low = float(q_log.get("q_low", -0.85))
                q_high = float(q_log.get("q_high", 1.00))
                s_al = bundle.get("seuils_alerte") or {}
                marge_basse = float(s_al.get("marge_basse", MARGE_BASSE_DEFAUT))
                marge_haute = float(s_al.get("marge_haute", MARGE_HAUTE_DEFAUT))

                if not _has_enough_support(counts, famille, cat_s, unite_est, min_fam, min_cat):
                    return {
                        "statut": "pas_assez_de_donnees",
                        "prix_estime": None,
                        "prix_bas": None,
                        "prix_haut": None,
                        "quantite_estimee": qty_est,
                        "unite_estimee": unite_est,
                        "extraction_source": extraction_src,
                        "famille_produit": famille,
                        "marge_basse": marge_basse,
                        "marge_haute": marge_haute,
                        "version_modele": version,
                    }

                import pandas as pd  # Import paresseux uniquement quand le modèle principal est prêt

                X_row = pd.DataFrame([{
                    "nom_normalise": nom_norm,
                    "categorie_marketplace": cat_s,
                    "unite_std": unite_est,
                    "log_quantite": math.log(qty_est),
                    "est_bio": est_bio,
                }])
                log_pred_unit = float(bundle["estimator"].predict(X_row)[0])
                prix_est = math.exp(log_pred_unit) * qty_est
                prix_bas = prix_est * math.exp(q_low)
                prix_haut = prix_est * math.exp(q_high)

                return {
                    "statut": "ok",
                    "prix_estime": round(max(prix_est, 0.1), 2),
                    "prix_bas": round(max(prix_bas, 0.1), 2),
                    "prix_haut": round(max(prix_haut, prix_est, 0.1), 2),
                    "quantite_estimee": round(qty_est, 4),
                    "unite_estimee": unite_est,
                    "extraction_source": extraction_src,
                    "famille_produit": famille,
                    "marge_basse": marge_basse,
                    "marge_haute": marge_haute,
                    "version_modele": version,
                }
            except Exception as exc:
                logger.error("Erreur lors de la prédiction principale (bascule mode dégradé) : %s", exc.__class__.__name__)

        # 2. Repli sur la baseline JSON légère (mode_degrade)
        baseline = _load_baseline_data()
        if baseline is not None:
            version = str(baseline.get("version") or "")
            q_log = baseline.get("quantiles_log") or {}
            q_low = float(q_log.get("q_low", -0.85))
            q_high = float(q_log.get("q_high", 1.00))
            s_al = baseline.get("seuils_alerte") or {}
            marge_basse = float(s_al.get("marge_basse", MARGE_BASSE_DEFAUT))
            marge_haute = float(s_al.get("marge_haute", MARGE_HAUTE_DEFAUT))

            log_pred_unit = _predict_from_baseline(baseline, famille, cat_s, unite_est)
            if log_pred_unit is None:
                return {
                    "statut": "pas_assez_de_donnees",
                    "prix_estime": None,
                    "prix_bas": None,
                    "prix_haut": None,
                    "quantite_estimee": qty_est,
                    "unite_estimee": unite_est,
                    "extraction_source": extraction_src,
                    "famille_produit": famille,
                    "marge_basse": marge_basse,
                    "marge_haute": marge_haute,
                    "version_modele": version,
                }

            prix_est = math.exp(log_pred_unit) * qty_est
            prix_bas = prix_est * math.exp(q_low)
            prix_haut = prix_est * math.exp(q_high)
            return {
                "statut": "mode_degrade",
                "prix_estime": round(max(prix_est, 0.1), 2),
                "prix_bas": round(max(prix_bas, 0.1), 2),
                "prix_haut": round(max(prix_haut, prix_est, 0.1), 2),
                "quantite_estimee": round(qty_est, 4),
                "unite_estimee": unite_est,
                "extraction_source": extraction_src,
                "famille_produit": famille,
                "marge_basse": marge_basse,
                "marge_haute": marge_haute,
                "version_modele": version,
            }

        # 3. Ni modèle ni baseline disponibles
        return _unavailable_response(qty_est, unite_est, extraction_src, famille)
    except Exception as exc:
        logger.error("Erreur inattendue dans estimer_prix : %s", exc.__class__.__name__)
        return _unavailable_response()


def evaluer_alerte_prix(prix_saisi, estimation: dict):
    """Compare `prix_saisi` à la fourchette estimée et retourne `(statut_alerte, ecart_pct)`.

    statut_alerte ∈ {'aucune', 'eleve', 'bas'}
    """
    try:
        if not estimation or estimation.get("statut") not in ("ok", "mode_degrade"):
            return "aucune", None
        prix = float(prix_saisi)
        if prix <= 0:
            return "aucune", None
        prix_est = estimation.get("prix_estime")
        prix_bas = estimation.get("prix_bas")
        prix_haut = estimation.get("prix_haut")
        if not prix_est or prix_bas is None or prix_haut is None:
            return "aucune", None

        marge_basse = float(estimation.get("marge_basse", MARGE_BASSE_DEFAUT))
        marge_haute = float(estimation.get("marge_haute", MARGE_HAUTE_DEFAUT))
        ecart_pct = round(((prix - float(prix_est)) / float(prix_est)) * 100.0, 1)

        if prix > float(prix_haut) * marge_haute:
            return "eleve", ecart_pct
        if prix < float(prix_bas) * marge_basse:
            return "bas", ecart_pct
        return "aucune", ecart_pct
    except (TypeError, ValueError):
        return "aucune", None
