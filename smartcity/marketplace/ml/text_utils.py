"""Utilitaires de normalisation texte (FR/AR), extraction quantité/unité et détection bio/famille."""
import re
import unicodedata

from .config import ARTISANAT_KEYWORDS, FAMILLE_RULES

# Caractères diacritiques arabes (tashkeel) et tatweel à supprimer pour normaliser l'arabe
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")
_ARABIC_ALEF_RE = re.compile(r"[إأآا]")
_ARABIC_CHARS_RE = re.compile(r"[\u0600-\u06FF]")

# Expression régulière pour extraire une quantité suivie d'une unité de mesure (FR + variantes)
# Exemples capturés : « 250g », « 1,5 L », « 2.5 kg », « 150gr », « 100 ml », « 50 cl », « 60 gélules », « 2x500ml »
_MULTIPACK_RE = re.compile(
    r"(?<!\w)(\d{1,2})\s*[x×]\s*(\d+(?:[.,]\d+)?)\s*"
    r"(kg|kilos?|kilo|g|gr|grammes?|mg|l|litres?|ml|cl)(?!\w)",
    re.IGNORECASE,
)

# IMPORTANT : (?<!\w) et (?!\w) (Unicode) empêchent de matcher « 30 g » dans « 30 gélules »
# ou « 4 l » dans « 4 légumes » !
_QTY_UNIT_RE = re.compile(
    r"(?<!\w)(\d+(?:[.,]\d+)?)\s*"
    r"(kg|kilos?|g|gr|grammes?|mg|l|litres?|ml|cl|"
    r"g[eé]lules?|capsules?|comprim[eé]s?|sachets?|ampoules?|pi[eè]ces?|lots?|unit[eé]s?|cubes?)(?!\w)",
    re.IGNORECASE,
)

# Expressions d'unité seule (ex. « au kg », « le litre », « 1 L »)
_SOLO_UNIT_RE = re.compile(r"\b(?:au|par|le|la|/)\s*(kg|kilo|l|litre|g|gramme|pi[eè]ce)\b", re.IGNORECASE)

# Mots-clés indiquant un produit bio / écologique certifié
_BIO_RE = re.compile(
    r"\b(bio|biologique|biologiques|organic|ecocert|ab\s+bio|agriculture\s+biologique|عضوي|بيو)\b",
    re.IGNORECASE,
)

# Mots vides / tokens de mesure / marques génériques à retirer pour construire la clé de groupe
_STOPWORDS_GROUPE = {
    "bio", "biologique", "biologiques", "organic", "naturel", "naturelle", "naturels",
    "de", "du", "des", "la", "le", "les", "d", "l", "a", "au", "aux", "en", "et", "ou",
    "pour", "avec", "sans", "par", "sur", "extra", "vierge", "pur", "pure", "premium",
    "artisanal", "artisanale", "fait", "main", "traditionnel", "traditionnelle",
    "elixir", "merci", "fit", "algovita", "algo", "vita", "phytokad", "purasana",
    "aromandise", "green", "charm", "bahia", "laboratoire", "terre", "symbiose",
    "semineraliser", "bubbly", "bloom", "g", "gr", "kg", "ml", "cl", "l", "mg",
    "cm", "mm", "m", "litre", "litres", "gramme", "grammes", "gelule", "gelules",
    "capsule", "capsules", "comprime", "comprimes", "sachet", "sachets", "piece", "pieces",
    "lot", "unite", "unites", "pot", "flacon", "bouteille", "paquet", "format", "taille",
}


def has_arabic(text: str) -> bool:
    """Indique si la chaîne contient des caractères arabes."""
    return bool(_ARABIC_CHARS_RE.search(text or ""))


def normalize_text(text: str) -> str:
    """Normalise un texte français/arabe : minuscules, sans accents latins ni diacritiques arabes."""
    if not text:
        return ""
    s = str(text).lower().strip()
    # Normalisation arabe légère (diacritiques, alef, ya/ta marbuta conservés pour lisibilité)
    s = _ARABIC_DIACRITICS_RE.sub("", s)
    s = _ARABIC_ALEF_RE.sub("ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه")
    # Décomposition Unicode NFD pour retirer les accents latins uniquement
    out_chars = []
    for ch in unicodedata.normalize("NFD", s):
        if unicodedata.category(ch) == "Mn":
            continue
        out_chars.append(ch)
    s = "".join(out_chars)
    # Conserver lettres latines, chiffres, caractères arabes et espaces
    s = re.sub(r"[^a-z0-9\u0600-\u06FF\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _to_float(val_str: str):
    try:
        return float(val_str.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def _convert_mass_or_vol(value: float, unit_raw: str):
    """Convertit une masse ou un volume vers (quantite_std, unite_std) : kg ou L."""
    u = normalize_text(unit_raw)
    if u in ("kg", "kilo", "kilos"):
        return round(value, 4), "kg"
    if u in ("g", "gr", "gramme", "grammes"):
        return round(value / 1000.0, 5), "kg"
    if u == "mg":
        return round(value / 1_000_000.0, 6), "kg"
    if u in ("l", "litre", "litres"):
        return round(value, 4), "L"
    if u == "cl":
        return round(value / 100.0, 4), "L"
    if u == "ml":
        return round(value / 1000.0, 5), "L"
    return None, None


def extract_quantity_unit(titre: str, description: str = "", fallback_unite_produit: str = None):
    """Extrait la quantité par article et son unité standardisée ('kg', 'L' ou 'piece').

    Ordre de priorité :
    1. Multipack dans le titre (ex. « 2x500ml » -> 1.0 L).
    2. Première mesure masse/volume fiable dans le titre (ex. « 250 g » -> 0.25 kg).
    3. Mesure masse/volume dans la description si rien dans le titre.
    4. Comptage de pièces dans le titre (ex. « 60 gélules », « 20 sachets » -> traité comme 1 conditionnement 'piece'
       sauf mention explicite de poids/volume, pour éviter des prix unitaires par gélule trompeurs).
    5. Repli sur `fallback_unite_produit` si le produit Marketplace est vendu au `kg`, `litre` ou `g` (1 unité).
    6. Défaut : (1.0, 'piece').

    Renvoie : (quantite_std, unite_std, source_extraction)
    """
    titre_str = str(titre or "")
    desc_str = str(description or "")

    for text, src_label in ((titre_str, "titre"), (desc_str, "description")):
        if not text:
            continue
        # 1. Multipack (ex. 2 x 250 ml)
        mp = _MULTIPACK_RE.search(text)
        if mp:
            n = _to_float(mp.group(1))
            v = _to_float(mp.group(2))
            if n and v and n > 0 and v > 0:
                q_std, u_std = _convert_mass_or_vol(n * v, mp.group(3))
                if q_std and q_std > 0:
                    return q_std, u_std, f"{src_label}_multipack"

        # 2. Masse ou volume explicite (ignorer mg isolés d'ingrédients actifs, ex. « Vitamine C 500mg »)
        best_mass_vol = None
        for m in _QTY_UNIT_RE.finditer(text):
            val = _to_float(m.group(1))
            unit_raw = m.group(2)
            u_norm = normalize_text(unit_raw)
            if val is None or val <= 0:
                continue
            # Éviter de confondre « Vitamine B6 200 mg » avec le poids du flacon
            if u_norm == "mg":
                continue
            # Éviter les valeurs manifestement absurdes (ex. « SPF 50 », « 2024 »)
            if u_norm in ("kg", "kilo", "kilos", "l", "litre", "litres") and val > 50:
                continue
            if u_norm in ("g", "gr", "gramme", "grammes", "ml") and val > 25000:
                continue
            q_std, u_std = _convert_mass_or_vol(val, unit_raw)
            if q_std is not None and q_std >= 0.005:  # au moins 5g ou 5ml
                best_mass_vol = (q_std, u_std, f"{src_label}_regex")
                break
        if best_mass_vol:
            return best_mass_vol

    # 3. Repli explicite sur l'unité du modèle Produit (1 unité de mesure, JAMAIS le stock)
    if fallback_unite_produit:
        fu = normalize_text(fallback_unite_produit)
        if fu == "kg":
            return 1.0, "kg", "unite_produit"
        if fu in ("litre", "l"):
            return 1.0, "L", "unite_produit"
        if fu == "g":
            # Si le vendeur vend « au gramme », le prix affiché est pour 1 g -> 0.001 kg
            return 0.001, "kg", "unite_produit"

    # 4. Mention « au kg » / « le litre »
    for text in (titre_str, desc_str):
        sm = _SOLO_UNIT_RE.search(text)
        if sm:
            q_std, u_std = _convert_mass_or_vol(1.0, sm.group(1))
            if q_std:
                return q_std, u_std, "mention_unitaire"

    return 1.0, "piece", "defaut_piece"


def detect_bio(titre: str, description: str = "", categorie_source: str = "") -> bool:
    """Détecte si un produit est bio à partir du texte."""
    combined = f"{titre or ''} {description or ''}"
    return bool(_BIO_RE.search(combined))


def _famille_match(norm_text: str, kw: str) -> bool:
    """Vérifie la présence d'un mot-clé en respectant strictement les frontières de mots."""
    kw_n = normalize_text(kw)
    if not kw_n:
        return False
    # Éviter de confondre l'article anglais « the » (ex. The Necessary, The Libra) avec le thé français
    if kw_n == "the" and ("the " in norm_text and not any(t in norm_text for t in ("the vert", "the noir", "the blanc", "the bio", "the matcha", "infusion", "tisane"))):
        return False
    return bool(re.search(rf"(?<!\w){re.escape(kw_n)}(?!\w)", norm_text))


def detect_famille(titre: str, description: str = "") -> str:
    """Assigne une famille de produit cohérente par règles lexicales (mots entiers)."""
    raw_t = str(titre or "")
    norm = normalize_text(raw_t)
    # Distinguer explicitement « thé » (avec accent) de « the » (anglais)
    has_accented_the = bool(re.search(r"\bth[eé]\b", raw_t, re.IGNORECASE) and re.search(r"thé", raw_t, re.IGNORECASE))
    for famille, keywords in FAMILLE_RULES:
        for kw in keywords:
            kw_n = normalize_text(kw)
            if famille == "tisane_the_cafe" and kw_n == "the":
                if has_accented_the:
                    return famille
                continue
            if _famille_match(norm, kw):
                return famille
    # Essai secondaire sur la description si rien trouvé dans le titre
    if description:
        norm_d = normalize_text(description)
        has_accented_the_d = bool(re.search(r"\bthé\b", str(description), re.IGNORECASE))
        for famille, keywords in FAMILLE_RULES:
            for kw in keywords:
                kw_n = normalize_text(kw)
                if famille == "tisane_the_cafe" and kw_n == "the":
                    if has_accented_the_d:
                        return famille
                    continue
                if _famille_match(norm_d, kw):
                    return famille
    return "autre_famille"


def is_artisanat_override(titre: str, categorie_source: str, source: str) -> bool:
    """Affinage ponctuel : certains objets artisanaux classés 'Maison saine' sur Sevellia."""
    if source == "sevellia" and categorie_source == "Maison saine":
        norm = normalize_text(titre)
        return any(kw in norm for kw in ARTISANAT_KEYWORDS)
    return False


def make_group_key(titre: str) -> str:
    """Construit une clé de regroupement sans quantité ni marque pour le découpage sans fuite.

    Deux déclinaisons du même produit (ex. « Miel de thym 250g » et « Miel de thym 500g »)
    partagent la même `cle_groupe` et restent dans le même sous-ensemble (train, val ou test).
    """
    norm = normalize_text(titre)
    tokens = [
        t for t in norm.split()
        if not t.isdigit() and t not in _STOPWORDS_GROUPE and len(t) > 1
    ]
    if not tokens:
        return norm or "inconnu"
    # Garder les 5 premiers tokens significatifs (capture le produit, ignore souvent les variantes finales)
    return " ".join(tokens[:5])
