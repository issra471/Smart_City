import unicodedata
import re
from contextlib import nullcontext

from ai.model_loader import load_generator
from ai.prompts import build_prompt

MAX_INPUT_CHARS = 6000
ACTION_MAX_OUTPUT_TOKENS = {
    "description": 128,
    "title": 40,
    "summarize": 96,
    "improve": 128,
    "rephrase": 128,
    "rewrite": 128,
    "correct": 128,
}
CATEGORY_DESCRIPTIONS = {
    "culture": "un rendez-vous culturel ouvert aux habitants pour partager un moment convivial.",
    "sport": "un événement sportif et bien-être ouvert aux habitants pour partager un moment actif et convivial.",
    "nature": "une initiative citoyenne autour de la nature et de l'environnement ouverte aux habitants.",
    "marche": "un rendez-vous convivial dédié aux échanges et aux exposants locaux.",
    "atelier": "un atelier participatif ouvert aux habitants pour apprendre, échanger et pratiquer ensemble.",
    "famille": "un moment convivial et accessible pensé pour réunir petits et grands.",
    "gastronomie": "un rendez-vous gourmand et convivial ouvert aux habitants.",
    "loisirs": "un moment de détente et de loisirs ouvert aux habitants.",
    "patrimoine": "une rencontre dédiée à la découverte et à la valorisation du patrimoine local.",
    "sensibilisation": "une rencontre citoyenne de sensibilisation et d'échange ouverte aux habitants.",
    "sport_nature": "une activité sportive en plein air ouverte aux habitants pour profiter de la nature ensemble.",
    "ecologie": "une initiative écologique et citoyenne ouverte aux habitants.",
}
TITLE_KIND_DESCRIPTIONS = {
    "quartier": "les habitants se mobilisent ensemble pour nettoyer et valoriser les espaces publics du quartier.",
    "plage": "une action citoyenne de nettoyage du littoral réunissant les volontaires pour préserver cet espace naturel.",
    "arbres": "une initiative participative de plantation d'arbres ouverte aux habitants pour verdir l'espace local.",
    "dons": "une collecte solidaire ouverte aux habitants afin de rassembler des dons utiles pour la communauté.",
    "recyclage": "un temps d'échange et de pratique autour du recyclage et de la réduction des déchets ouvert aux habitants.",
    "marche": "un rendez-vous convivial mettant à l'honneur les acteurs, producteurs et commerçants locaux.",
    "sport": "un événement sportif convivial ouvert aux habitants pour partager un moment actif et collectif.",
    "spectacle": "un rendez-vous culturel et artistique ouvert aux habitants pour partager un moment convivial.",
    "sante": "une action de santé et de prévention de proximité proposée aux habitants.",
    "sensibilisation": "une rencontre citoyenne de sensibilisation et d'échange ouverte aux habitants.",
}
NUMBER_PATTERN = re.compile(r"\b\d+(?::\d+)?\b")
DATE_PATTERN = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|\d{4}-\d{2}-\d{2})\b"
)
PLACES = (
    "Cocody", "Yopougon", "Marcory", "Plateau", "Treichville",
    "Abobo", "Koumassi", "Bingerville", "Grand-Bassam",
)


def _normalize(text):
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _event_kind(text):
    normalized = _normalize(text)
    cleaning = any(word in normalized for word in ("nettoy", "ramass", "assain"))
    if cleaning and any(word in normalized for word in ("plage", "lagune", "littoral")):
        return "plage"
    if cleaning and any(word in normalized for word in ("quartier", "rue", "rues")):
        return "quartier"
    if any(word in normalized for word in ("plantation", "planter", "rebois")):
        return "arbres"
    if any(word in normalized for word in ("collecte de don", "collecter des don", "dons")):
        return "dons"
    if "recycl" in normalized or "tri des dechet" in normalized:
        return "recyclage"
    if any(word in normalized for word in ("marche", "foire", "producteur", "commercant")):
        return "marche"
    if any(word in normalized for word in ("tournoi", "match", "sportif")):
        return "sport"
    if any(word in normalized for word in ("concert", "spectacle", "artiste")):
        return "spectacle"
    if any(word in normalized for word in ("vaccin", "depist")):
        return "sante"
    if any(word in normalized for word in ("sensibilis", "campagne")):
        return "sensibilisation"
    return None


def _find_place(source, normalized_source):
    known_place = next(
        (place for place in PLACES if _normalize(place) in normalized_source),
        None,
    )
    if known_place:
        return known_place

    explicit_place = re.search(
        r"\b(?:à|a)\s+"
        r"([a-zà-öø-ÿ][a-zà-öø-ÿ'-]*(?:\s+[a-zà-öø-ÿ][a-zà-öø-ÿ'-]*){0,2})"
        r"\s*(?=[,;.!?]|$)",
        source,
        flags=re.IGNORECASE,
    )
    if explicit_place:
        return " ".join(
            word.capitalize() for word in explicit_place.group(1).split()
        )

    match = re.search(
        r"\bquartier(?:\s+(?:de|du|d['’]))?\s+"
        r"([a-zà-öø-ÿ][a-zà-öø-ÿ'-]*(?:\s+[a-zà-öø-ÿ][a-zà-öø-ÿ'-]*)?)\s*[.!?,;:]*$",
        source,
        flags=re.IGNORECASE,
    )
    if not match:
        return None

    place = match.group(1).strip()
    if _normalize(place).split()[0] in {
        "plus", "propre", "proprement", "pour", "avec", "dans", "de",
        "du", "des", "les", "la", "le", "qui", "afin", "et", "est",
        "propose", "organise", "organisee", "prevu", "prevue",
    }:
        return None
    return " ".join(word.capitalize() for word in place.split())


def _description_from_title_proposal(source, kind, category=""):
    clean_title = source.rstrip(".!?;: ").strip()
    if kind in TITLE_KIND_DESCRIPTIONS:
        detail = TITLE_KIND_DESCRIPTIONS[kind]
    else:
        detail = CATEGORY_DESCRIPTIONS.get(
            (category or "").strip().casefold(),
            "un événement citoyen ouvert aux habitants pour se retrouver et partager un moment convivial.",
        )
    return f"{clean_title} : {detail}"


def _structured_proposal(source, action, category=""):
    kind = _event_kind(source)
    if action == "description":
        return _description_from_title_proposal(source, kind, category=category)
    if kind is None:
        return None

    normalized_source = _normalize(source)
    place = _find_place(source, normalized_source)
    location = f" à {place}" if place else ""
    place_front = f"À {place}, " if place else ""
    mentions_people = any(
        word in normalized_source
        for word in ("habitant", "gens du coin", "riverain", "volontaire", "participant", "benevole")
    )
    activities = {
        "quartier": (
            "Nettoyage citoyen du quartier",
            "les habitants participent au nettoyage de leur quartier",
            "les habitants se mobilisent pour nettoyer le quartier",
            "Nettoyage du quartier avec les habitants",
        ),
        "plage": (
            "Nettoyage citoyen du littoral",
            "les volontaires participent au nettoyage du littoral",
            "les volontaires se mobilisent pour nettoyer le littoral",
            "Nettoyage du littoral avec les volontaires",
        ),
        "arbres": (
            "Plantation participative d'arbres",
            "les habitants participent à la plantation d'arbres",
            "les habitants se mobilisent pour planter des arbres",
            "Plantation d'arbres avec les habitants",
        ),
        "dons": (
            "Collecte solidaire de dons",
            "les habitants participent à une collecte de dons",
            "les habitants se mobilisent pour une collecte de dons",
            "Collecte de dons avec les habitants",
        ),
        "recyclage": (
            "Atelier citoyen de recyclage",
            "les habitants participent à une activité de recyclage",
            "les habitants découvrent le recyclage et le tri des déchets",
            "Activité de recyclage avec les habitants",
        ),
        "marche": (
            "Marché des acteurs locaux",
            "les acteurs locaux présentent leurs produits",
            "les commerçants et producteurs locaux font découvrir leurs produits",
            "Marché des acteurs locaux",
        ),
        "sport": (
            "Tournoi sportif citoyen",
            "les participants prennent part à un tournoi sportif",
            "les habitants se retrouvent autour d'un tournoi sportif",
            "Tournoi sportif avec les habitants",
        ),
        "spectacle": (
            "Spectacle des artistes locaux",
            "les artistes présentent un spectacle aux habitants",
            "les artistes locaux partagent leur spectacle avec les habitants",
            "Spectacle des artistes locaux",
        ),
        "sante": (
            "Campagne de santé de proximité",
            "une équipe de santé propose une action de vaccination ou de dépistage",
            "une équipe de santé mène une action de vaccination ou de dépistage",
            "Action de vaccination ou de dépistage",
        ),
        "sensibilisation": (
            "Campagne de sensibilisation citoyenne",
            "les animateurs sensibilisent les habitants",
            "les animateurs expliquent l'initiative aux habitants",
            "Sensibilisation des habitants",
        ),
    }
    title, improved, rephrased, summary = activities[kind]
    descriptions = {
        "quartier": "Une opération de nettoyage du quartier est proposée.",
        "plage": "Une opération de nettoyage du littoral est proposée.",
        "arbres": "Une plantation d'arbres est proposée.",
        "dons": "Une collecte de dons est proposée.",
        "recyclage": "Un atelier de recyclage est proposé.",
        "marche": "Un marché des acteurs locaux est proposé.",
        "sport": "Un tournoi sportif est proposé.",
        "spectacle": "Un spectacle des artistes locaux est proposé.",
        "sante": "Une action de vaccination ou de dépistage est proposée.",
        "sensibilisation": "Une campagne de sensibilisation est proposée.",
    }

    def located(sentence):
        if not place:
            return sentence
        return f"{place_front}{sentence[0].lower()}{sentence[1:]}"

    if action == "title":
        return f"{title}{location}"
    if action == "rephrase":
        if not mentions_people:
            return located(descriptions[kind])
        return f"{place_front}{rephrased}."
    if action == "summarize":
        if not mentions_people:
            return f"{title}{location}."
        return f"{summary}{location}."
    if action == "correct":
        if not mentions_people:
            return located(descriptions[kind])
        return f"{place_front}{improved}."
    if action == "improve":
        if not mentions_people:
            return located(descriptions[kind])
        return f"{place_front}{improved}."
    return None


def _is_low_quality(source, generated, action):
    normalized_source = _normalize(source)
    normalized_generated = _normalize(generated)
    if normalized_source == normalized_generated or "?" in generated:
        return True
    if any(phrase in normalized_generated for phrase in ("la nettoyage", "les habitants recyclage")):
        return True
    if action == "description":
        if normalized_source.strip(" .!?;:") == normalized_generated.strip(" .!?;:"):
            return True
        if len(generated.strip()) < 10 or generated.strip()[0].islower():
            return True
        if any(
            phrase in normalized_generated
            for phrase in (
                "mettent en oeuvre",
                "mettent en uvre",
                "en uvre",
                "une concert",
                "la marche",
                "noctifs",
                "donts",
                "la collectivite",
            )
        ):
            return True
    kind = _event_kind(source)
    if kind is None:
        return False
    if action == "title":
        if len(generated.split()) > 8:
            return True
    if kind in {"quartier", "plage"} and "nettoy" not in normalized_generated:
        return True
    if kind == "arbres" and not any(word in normalized_generated for word in ("plant", "rebois")):
        return True
    if kind == "dons" and not any(word in normalized_generated for word in ("don", "collecte")):
        return True
    if kind == "recyclage" and "recycl" not in normalized_generated:
        return True
    if kind == "marche" and not any(word in normalized_generated for word in ("marche", "foire", "produit")):
        return True
    return False


def _clean_output(text):
    text = re.sub(r"\s+", " ", text or "").strip()
    if "description :" in text.casefold():
        text = text.rsplit(":", 1)[-1].strip()
    text = re.sub(r"^(description|titre|résumé)\s*:\s*", "", text, flags=re.I)
    return text


def _invented_number_tokens(source, generated):
    source_tokens = set(NUMBER_PATTERN.findall(source))
    generated_tokens = set(NUMBER_PATTERN.findall(generated))
    return sorted(generated_tokens - source_tokens)


def generate_event_result(
    text,
    action="improve",
    category="",
    max_input_tokens=256,
    max_output_tokens=192,
):
    """Génère une proposition et indique les avertissements à vérifier."""
    text = " ".join((text or "").split()).strip()
    if not text:
        if action == "description":
            raise ValueError("Veuillez saisir un titre avant de demander une génération.")
        raise ValueError("Veuillez saisir une description avant de demander une génération.")
    was_truncated = len(text) > MAX_INPUT_CHARS
    text = text[:MAX_INPUT_CHARS]

    generator, _source = load_generator()
    tokenizer, model = generator
    prompt = build_prompt(action, text, category)
    inputs = tokenizer(
        prompt,
        return_tensors="pt",
        truncation=True,
        max_length=max_input_tokens,
    )
    output_limit = min(
        max_output_tokens,
        ACTION_MAX_OUTPUT_TOKENS.get(action, ACTION_MAX_OUTPUT_TOKENS["improve"]),
    )

    try:
        import torch
        inference_context = torch.inference_mode()
    except ModuleNotFoundError:
        inference_context = nullcontext()

    with inference_context:
        output_ids = model.generate(
            **inputs,
            max_new_tokens=output_limit,
            num_beams=1,
            repetition_penalty=1.12,
            no_repeat_ngram_size=3,
        )

    result = _clean_output(tokenizer.decode(output_ids[0], skip_special_tokens=True))
    if not result:
        raise RuntimeError("Le modèle n'a produit aucun texte.")
    if _is_low_quality(text, result, action):
        result = _structured_proposal(text, action, category=category) or result
    invented_numbers = _invented_number_tokens(text, result)
    warnings = []
    if was_truncated:
        warnings.append(
            "Le titre initial a été tronqué pour le modèle."
            if action == "description"
            else "La description initiale a été tronquée pour le modèle."
        )
    if invented_numbers or (DATE_PATTERN.search(result) and not DATE_PATTERN.search(text)):
        warnings.append(
            "Vérifiez les chiffres, dates ou heures proposés : certains n'apparaissent pas dans le texte initial."
        )
    return {"text": result, "warnings": warnings}


def generate_event_text(text, action="improve", category=""):
    """Compatibilité simple : retourne uniquement le texte proposé."""
    return generate_event_result(text, action=action, category=category)["text"]


def generate_description_from_title(title, event_type=None, mode="description"):
    return generate_event_text(title, action=mode, category=event_type or "")


def improve_description(description, event_type=None, mode="improve"):
    return generate_event_text(description, action=mode, category=event_type or "")


def rephrase(description, event_type=None, mode="rephrase"):
    return generate_event_text(description, action=mode, category=event_type or "")


def generate_title(description, event_type=None, mode="title"):
    return generate_event_text(description, action=mode, category=event_type or "")


def summarize(description, event_type=None, mode="summarize"):
    return generate_event_text(description, action=mode, category=event_type or "")


def correct(description, event_type=None, mode="correct"):
    return generate_event_text(description, action=mode, category=event_type or "")
