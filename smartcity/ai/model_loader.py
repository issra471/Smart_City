import logging
import threading

from ai.config import ADAPTER_DIR, BASE_MODEL

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_generator = None
_source = None


def load_generator():
    """Charge une seule fois le modèle de base et l'adaptateur LoRA en mémoire."""
    global _generator, _source
    if _generator is not None:
        return _generator, _source

    with _lock:
        if _generator is not None:
            return _generator, _source

        if not (ADAPTER_DIR / "adapter_config.json").is_file():
            raise FileNotFoundError(
                f"Adaptateur LoRA absent : {ADAPTER_DIR}. Lancez ml/train_lora.py."
            )

        try:
            from peft import PeftModel
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(str(ADAPTER_DIR), use_fast=True)
            model = AutoModelForSeq2SeqLM.from_pretrained(BASE_MODEL)
            model = PeftModel.from_pretrained(model, str(ADAPTER_DIR))
            model.to("cuda" if __import__("torch").cuda.is_available() else "cpu")
            model.eval()
            _source = "lora"
            _generator = (tokenizer, model)
            return _generator, _source
        except FileNotFoundError:
            raise
        except ModuleNotFoundError as exc:
            missing_module = exc.name or "paquet inconnu"
            logger.exception("Dépendance IA manquante : %s", missing_module)
            raise RuntimeError(
                f"Dépendance IA manquante ({missing_module}). Depuis le dossier smartcity, "
                "installez-la dans l'environnement actif avec "
                "`python -m pip install -r requirements-ml.txt`."
            ) from exc
        except Exception as exc:
            logger.exception("Impossible de charger FLAN-T5 ou ses adaptateurs LoRA")
            raise RuntimeError("Le modèle IA n'est pas disponible.") from exc
