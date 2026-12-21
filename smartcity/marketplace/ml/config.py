"""Configuration centralisée du pipeline ML d'estimation de prix du Marché local."""
from pathlib import Path

# Graine aléatoire fixe pour garantir la reproductibilité complète
RANDOM_SEED = 42

# Version du modèle / pipeline (incrémenter à chaque évolution majeure)
MODEL_VERSION = "v1.0.0"

# Chemins internes au module marketplace/ml/
ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
ARTIFACTS_DIR = ML_DIR / "artifacts"
SMARTCITY_DIR = ML_DIR.parent.parent
DOCS_DIR = SMARTCITY_DIR / "docs"

# Fichiers CSV bruts (copies locales en lecture seule)
RAW_FILES = {
    "sevellia": RAW_DIR / "catalogue_sevellia_tnd.csv",
    "ileycom": RAW_DIR / "catalogue_ileycom.csv",
    "letsbebio": RAW_DIR / "catalogue_letsbebio.csv",
}

# Fichiers de sortie Phase 1
UNIFIED_CSV = PROCESSED_DIR / "catalogue_unifie.csv"
TRAIN_CSV = PROCESSED_DIR / "split_train.csv"
VAL_CSV = PROCESSED_DIR / "split_val.csv"
TEST_CSV = PROCESSED_DIR / "split_test.csv"
QUALITY_REPORT_JSON = PROCESSED_DIR / "rapport_qualite.json"
QUALITY_REPORT_MD = PROCESSED_DIR / "rapport_qualite.md"

# Artefacts Phase 2 / Phase 3
MODEL_ARTIFACT = ARTIFACTS_DIR / "price_model.joblib"
BASELINE_ARTIFACT = ARTIFACTS_DIR / "baseline_medians.json"
METADATA_ARTIFACT = ARTIFACTS_DIR / "model_metadata.json"
METRICS_REPORT_MD = DOCS_DIR / "rapport_modele_prix.md"

# Proportions du découpage groupé train / validation / test (aucune fuite de données)
TRAIN_RATIO = 0.70
VAL_RATIO = 0.15
TEST_RATIO = 0.15

# Règle de filtrage des valeurs extrêmes (IQR sur log du prix unitaire par groupe)
OUTLIER_IQR_FACTOR = 2.0
OUTLIER_MIN_GROUP_SIZE = 10

# Bornes absolues raisonnables de prix de vente (en DT) pour un marché local
MIN_PRICE_TND = 0.50
MAX_PRICE_TND = 1000.00

# Effectif minimal d'exemples d'entraînement requis pour émettre une estimation fiable
MIN_SAMPLES_FAMILY = 5
MIN_SAMPLES_CATEGORY_UNIT = 10

# Quantiles des résidus du log (sur l'ensemble de validation) pour construire la fourchette
INTERVAL_QUANTILE_LOW = 0.05
INTERVAL_QUANTILE_HIGH = 0.95

# Marges d'alerte appliquées à la fourchette [prix_bas, prix_haut]
# prix_saisi > prix_haut * MARGE_HAUTE -> alerte « prix élevé suspect »
# prix_saisi < prix_bas * MARGE_BASSE  -> alerte « prix anormalement bas »
# (Peuvent être affinées automatiquement lors de la calibration sur la validation)
MARGE_HAUTE_DEFAUT = 1.25
MARGE_BASSE_DEFAUT = 0.80

# Plafond et plancher de sécurité sur la longueur des textes reçus par l'API
MAX_TITRE_LEN = 200
MAX_DESCRIPTION_LEN = 2000

# Unités standardisées pour la variable cible (prix par unité standard)
UNITES_STD = ("kg", "L", "piece")

# Correspondance des catégories sources -> catégories Marketplace
# Les catégories Marketplace autorisées sont : alimentaire, artisanat, vetements, services, autre
CATEGORY_MAPPING = {
    # Sevellia
    ("sevellia", "Alimentation"): "alimentaire",
    ("sevellia", "Beauté"): "autre",
    ("sevellia", "Santé au naturel"): "autre",
    ("sevellia", "Loisirs"): "autre",
    ("sevellia", "Maison saine"): "autre",
    ("sevellia", "Mode éthique"): "vetements",
    ("sevellia", "Bébé"): "vetements",
    # Ileycom
    ("ileycom", "Gastronomie"): "alimentaire",
    ("ileycom", "Bijoux"): "artisanat",
    ("ileycom", "Maison & Décoration"): "artisanat",
    ("ileycom", "Cuisine"): "artisanat",
    ("ileycom", "Vêtements & Mode"): "vetements",
    ("ileycom", "Sacs & Accessoires"): "vetements",
    ("ileycom", "Beauté & Bien-être"): "autre",
    ("ileycom", "Cadeaux & Coffrets"): "autre",
    # LetsBeBio
    ("letsbebio", "Alimentation"): "alimentaire",
    ("letsbebio", "Compléments alimentaires"): "alimentaire",
    ("letsbebio", "Soin et beauté"): "autre",
    ("letsbebio", "Bien-être"): "autre",
    ("letsbebio", "Ecolo"): "autre",
    ("letsbebio", "Packs et coffrets"): "autre",
}

# Catégories Marketplace officielles
MARKETPLACE_CATEGORIES = ("alimentaire", "artisanat", "vetements", "services", "autre")

# Mots-clés indiquant un produit issu d'une catégorie artisanale dans « Maison saine » Sevellia
ARTISANAT_KEYWORDS = (
    "ceramique", "poterie", "bois", "olivier", "osier", "tapis", "kilim", "klim",
    "brode", "broderie", "tisse", "artisan", "artisanal", "fait main", "handmade",
    "bijou", "bague", "bracelet", "collier", "boucle", "macrame", "panier",
)

# Familles de produits reconnues (mots-clés normalisés sans accents, ordre prioritaire)
FAMILLE_RULES = [
    ("huile_olive", ("huile d olive", "huile olive", "huile vierge extra", "زيت زيتون")),
    ("huile_essentielle", ("huile essentielle", "huiles essentielles", "synergie aromatique")),
    ("huile_vegetale", ("huile vegetale", "huile de ricin", "huile d argan", "huile de coco", "huile de nigelle", "huile de pepins", "huile de sesame", "huile de jojoba", "huile d amande", "huile d avocat", "huile de roquette", "huile de noisette", "huile de carotte", "huile")),
    ("miel", ("miel", "gelee royale", "propolis", "pollen", "عسل")),
    ("bsissa", ("bsissa", "بسيسة")),
    ("harissa", ("harissa", "هريسة")),
    ("epices", ("epice", "epices", "curcuma", "cannelle", "cumin", "paprika", "poivre", "gingembre", "zaatar", "توابل", "خلطة")),
    ("tisane_the_cafe", ("tisane", "the ", "the vert", "the noir", "infusion", "cafe", "matcha", "rooibos", "mate", "guayusa", "chicoree", "verveine", "camomille", "tilleul", "armoise", "romarin", "lavande", "thym", "menthe")),
    ("hydrolat", ("hydrolat", "eau florale", "eau de rose", "eau de fleur", "fleurs d oranger")),
    ("complement_gelules", ("gelule", "gelules", "comprime", "comprimes", "capsule", "capsules", "ampoule", "ampoules", "spiruline", "collagene", "omega", "magnesium", "vitamine", "vitamines", "zinc", "probiotique", "biotine", "ginseng", "moringa", "ashwagandha", "curcumine")),
    ("beurre_pate", ("beurre d", "beurre de", "amlou", "pate a tartiner", "tahini", "puree d", "puree de", "praline")),
    ("farine_cereales", ("farine", "flocons", "avoine", "couscous", "semoule", "chorba", "pates", "riz", "quinoa", "graines", "chia", "lin", "sesame", "psyllium", "son d avoine")),
    ("fruits_secs", ("amande", "noix", "noisette", "pistache", "datte", "figue", "raisin sec", "abricot sec", "cajou", "cranberry", "cranberries", "ananas seche", "mangue sechee", "baie de goji", "fruits secs")),
    ("sucre_edulcorant", ("sucre", "sirop", "stevia", "erythritol", "allulose", "xylitol", "agave", "confiture", "marmelade")),
    ("chocolat_cacao", ("chocolat", "cacao", "caroube")),
    ("savon", ("savon", "savonnette", "savon noir", "shampoing solide", "shampooing solide")),
    ("soin_solaire", ("ecran solaire", "creme solaire", "spf", "solaire")),
    ("soin_visage", ("serum", "creme visage", "masque visage", "gommage", "nettoyant visage", "eau micellaire", "tonique", "contour des yeux", "baume a levres", "soin anti", "argile", "creme hydratante")),
    ("soin_cheveux", ("shampoing", "shampooing", "apres shampoing", "masque cheveux", "bain d huile", "keratine", "anti chute")),
    ("soin_corps", ("gel douche", "lait corps", "baume corps", "creme mains", "deodorant", "dentifrice", "bain de bouche", "galet de douche")),
    ("pack_coffret", ("pack", "coffret", "routine", "duo", "trio", "box", "kit")),
    ("bijou", ("bague", "bracelet", "collier", "boucle d oreille", "boucles d oreille", "pendentif", "chaine", "choker", "broche", "parure")),
    ("textile_mode", ("tunique", "robe", "kimono", "pull", "sweat", "t shirt", "pantalon", "chemise", "veste", "manteau", "fouta", "chale", "echarpe", "foulard", "bonnet", "chaussette", "body", "pyjama", "gigoteuse")),
    ("sac_accessoire", ("sac ", "cabas", "pochette", "portefeuille", "trousse", "banane", "tote")),
    ("tapis_deco", ("tapis", "kilim", "klim", "rideau", "coussin", "plaid", "bougie", "miroir", "vase", "tableau", "lanterne", "panier")),
    ("vaisselle_cuisine", ("bol", "assiette", "tasse", "mug", "carafe", "verre", "plat ", "planche", "mortier", "pilon", "cuillere", "spatule", "bouchon", "service aperitif", "theiere", "tajine")),
    ("livre_loisir", ("livre", "guide", "jeu ", "jeux ", "echecs", "puzzle", "peluche", "jouet")),
    ("entretien_maison", ("lessive", "liquide vaisselle", "vinaigre", "bicarbonate", "savon de marseille", "nettoyant", "desinfectant", "spray", "insecticide", "eponge", "brosse")),
]
