import mimetypes
import os
from pathlib import Path

# Windows associe parfois .js à "text/plain" dans le registre : les navigateurs
# refusent alors d'exécuter les modules JS (React). On force le bon type.
mimetypes.add_type("text/javascript", ".js", True)
mimetypes.add_type("text/css", ".css", True)

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = "change-me-in-production"
DEBUG = True
# En développement, le téléphone joint le serveur par l'IP du PC (scan des QR des stations).
ALLOWED_HOSTS = ["*"] if DEBUG else []
# Démonstration sur téléphone par un lien https temporaire (npm run demo, tunnel Cloudflare) :
# le https est indispensable pour que le navigateur autorise la localisation et le micro.
CSRF_TRUSTED_ORIGINS = ["https://*.trycloudflare.com"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Front React (Inertia + Vite)
    "django_vite",
    "inertia",
    # Apps Smart City
    "core",
    "accounts",
    "mobilite",
    "infrastructures",
    "evenements",
    "animaux",
    "marketplace",
    "ia_evenements",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "inertia.middleware.InertiaMiddleware",
    "core.middleware.inertia_shared_props",
    "core.middleware.accueil_quartier",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "Africa/Tunis"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static", ("dist", BASE_DIR / "frontend_dist")]

# --- Front React ---------------------------------------------------------
# `npm run dev`   -> VITE_DEV=1 : Django charge React depuis Vite (rechargement instantané)
# sinon           -> Django sert les fichiers compilés par `npm run build`
def _ip_wifi():
    """IP du PC sur le Wi-Fi (aucun paquet envoyé). Le téléphone qui scanne un QR charge React par cette adresse :
    « localhost » désignerait le téléphone lui-même."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "localhost"


DJANGO_VITE = {
    "default": {
        "dev_mode": os.environ.get("VITE_DEV") == "1",
        "dev_server_host": _ip_wifi(),
        "static_url_prefix": "dist",
        "manifest_path": BASE_DIR / "frontend_dist" / "manifest.json",
    }
}
INERTIA_LAYOUT = "inertia_layout.html"
if DEBUG and not DJANGO_VITE["default"]["dev_mode"]:
    # Après `npm run build`, pas besoin de redémarrer le serveur.
    MIDDLEWARE.insert(0, "core.middleware.vite_manifest_reload")
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _k, _v = _line.split("=", 1)
        os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

# --- Recommandation d'événements (RecoMF) ---
_reco_model_path = Path(os.environ.get(
    "RECO_MODEL_PATH",
    str(BASE_DIR.parent / "ml" / "e3_recommandation" / "reco_model_from_db.pt"),
))
RECO_MODEL_PATH = (
    _reco_model_path if _reco_model_path.is_absolute() else BASE_DIR / _reco_model_path
).resolve()

if os.environ.get("EMAIL_HOST_USER") and os.environ.get("EMAIL_HOST_PASSWORD"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.gmail.com")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", "0") == "1"
    EMAIL_USE_TLS = False if EMAIL_USE_SSL else os.environ.get("EMAIL_USE_TLS", "1") == "1"
    EMAIL_TIMEOUT = 15
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD")
    DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER)
elif DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    DEFAULT_FROM_EMAIL = "Smart City <noreply@smartcity.local>"

# ------------------------------------------------------------------ IA (sprint 3)
# Clés gratuites dans .env : GROQ_API_KEY (console.groq.com) et GEMINI_API_KEY (aistudio.google.com).
IA = {
    "GROQ_API_KEY": os.environ.get("GROQ_API_KEY", ""),
    "GEMINI_API_KEY": os.environ.get("GEMINI_API_KEY", ""),
    # Groq : dialogue, appels de fonctions, rédaction. Plusieurs modèles, chacun avec son quota gratuit (100 requêtes/jour) :
    # si le premier est épuisé, on passe au suivant.
    "MODELES_TEXTE": os.environ.get("IA_MODELES_TEXTE", "openai/gpt-oss-120b,qwen/qwen3.8-27b,openai/gpt-oss-20b"),
    # Gemini : si tous les modèles Groq sont épuisés (plusieurs modèles, chacun son quota ; surcharge -> suivant).
    "MODELES_SECOURS": os.environ.get("IA_MODELES_SECOURS", "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash"),
    "MODELE_IMAGE": os.environ.get("IA_MODELE_IMAGE", "gemini-3.5-flash-lite"),  # rapide (2 s) et fiable sur les photos de pannes  # Gemini : analyse de photos
    "MODELE_EMBEDDING": os.environ.get("IA_MODELE_EMBEDDING", "gemini-embedding-001"),  # Gemini : vecteurs du RAG
    "MODELE_VOIX": os.environ.get("IA_MODELE_VOIX", "whisper-large-v3,whisper-large-v3-turbo"),  # Groq : messages vocaux -> texte
}
