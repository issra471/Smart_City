from pathlib import Path


BASE_MODEL = "google/flan-t5-base"
PROJECT_DIR = Path(__file__).resolve().parents[1]
EVENT_GENERATOR_DIR = PROJECT_DIR / "ml"
ADAPTER_DIR = EVENT_GENERATOR_DIR / "models" / "flan_t5_event_generator"
DEFAULT_MAX_INPUT_TOKENS = 256
DEFAULT_MAX_OUTPUT_TOKENS = 192
