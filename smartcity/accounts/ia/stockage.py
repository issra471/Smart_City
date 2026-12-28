"""Enregistrement et lecture des modèles entraînés sur ce PC (accounts/ia/modeles, ignoré par Git)."""
import logging
import threading
import warnings
from pathlib import Path

log = logging.getLogger(__name__)

DOSSIER = Path(__file__).resolve().parent / "modeles"
_verrou = threading.RLock()
_cache = {}


def _version_sklearn():
    import sklearn

    return sklearn.__version__


def enregistrer(nom, paquet):
    import joblib

    with _verrou:
        DOSSIER.mkdir(parents=True, exist_ok=True)
        joblib.dump({**paquet, "sklearn": _version_sklearn()}, DOSSIER / nom)
        _cache.pop(nom, None)


def charger(nom, entrainer):
    """Modèle en mémoire. Entraîné automatiquement s'il manque, est illisible ou vient d'une autre version de scikit-learn."""
    import joblib

    fichier = DOSSIER / nom
    with _verrou:
        for _ in range(2):
            if fichier.exists():
                mtime = fichier.stat().st_mtime
                if nom in _cache and _cache[nom][0] == mtime:
                    return _cache[nom][1]
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")  # l'écart de version est vérifié juste après
                        paquet = joblib.load(fichier)
                    if paquet["sklearn"] == _version_sklearn():
                        _cache[nom] = (mtime, paquet)
                        return paquet
                except Exception:
                    log.warning("Modèle %s illisible : réentraînement.", nom, exc_info=True)
            entrainer()
        raise RuntimeError(f"Modèle {nom} indisponible")
