"""Construit un dataset synthétique d'événements sans fuite entre les splits."""

import json
import random
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
LOCATIONS = (
    "Cocody", "Yopougon", "Marcory", "Plateau", "Treichville",
    "Abobo", "Koumassi", "Bingerville", "Grand-Bassam",
)

EVENT_TYPES = (
    {
        "category": "nettoyage de quartier",
        "django_category": "ecologie",
        "title": "Nettoyage citoyen du quartier",
        "activity": "les habitants nettoient les espaces publics du quartier",
        "rephrased_activity": "les riverains assainissent les espaces publics du quartier",
        "object": "les espaces publics",
    },
    {
        "category": "nettoyage de plage ou de lagune",
        "django_category": "ecologie",
        "title": "Nettoyage citoyen du littoral",
        "activity": "les volontaires ramassent les déchets près de la plage ou de la lagune",
        "rephrased_activity": "les volontaires retirent les déchets des abords de la plage ou de la lagune",
        "object": "le littoral",
    },
    {
        "category": "plantation d'arbres",
        "django_category": "ecologie",
        "title": "Plantation participative d'arbres",
        "activity": "les habitants participent à la plantation d'arbres",
        "rephrased_activity": "les habitants contribuent au reboisement des espaces verts",
        "object": "les espaces verts",
    },
    {
        "category": "collecte de dons",
        "django_category": "famille",
        "title": "Collecte solidaire de dons",
        "activity": "les habitants organisent une collecte de dons",
        "rephrased_activity": "les habitants réunissent des dons pour les personnes qui en ont besoin",
        "object": "les personnes qui en ont besoin",
    },
    {
        "category": "atelier de recyclage",
        "django_category": "sensibilisation",
        "title": "Atelier citoyen de recyclage",
        "activity": "les participants découvrent des pratiques de recyclage",
        "rephrased_activity": "les participants apprennent à recycler et à réduire les déchets",
        "object": "la réduction des déchets",
    },
    {
        "category": "marché ou foire locale",
        "django_category": "marche",
        "title": "Marché des acteurs locaux",
        "activity": "les commerçants et producteurs locaux présentent leurs produits",
        "rephrased_activity": "les producteurs et commerçants locaux font découvrir leurs produits",
        "object": "les initiatives locales",
    },
    {
        "category": "tournoi sportif",
        "django_category": "sport",
        "title": "Tournoi sportif citoyen",
        "activity": "les habitants se retrouvent autour d'un tournoi sportif",
        "rephrased_activity": "les équipes prennent part à une rencontre sportive",
        "object": "la pratique sportive",
    },
    {
        "category": "concert ou spectacle",
        "django_category": "culture",
        "title": "Spectacle des artistes locaux",
        "activity": "les artistes locaux présentent un spectacle ouvert aux habitants",
        "rephrased_activity": "les artistes locaux partagent leur spectacle avec les habitants",
        "object": "la vie culturelle locale",
    },
    {
        "category": "campagne de sensibilisation",
        "django_category": "sensibilisation",
        "title": "Campagne de sensibilisation citoyenne",
        "activity": "les animateurs sensibilisent les habitants à une initiative citoyenne",
        "rephrased_activity": "les animateurs expliquent aux habitants l'importance de la participation citoyenne",
        "object": "la participation citoyenne",
    },
    {
        "category": "vaccination ou dépistage",
        "django_category": "sensibilisation",
        "title": "Campagne de santé de proximité",
        "activity": "une équipe de santé propose une action de vaccination ou de dépistage",
        "rephrased_activity": "une équipe de santé mène une action de vaccination ou de dépistage",
        "object": "la prévention en santé",
    },
)

INSTRUCTIONS = {
    "correct": "Corrige les fautes d'orthographe sans ajouter d'information.",
    "rephrase": "Reformule clairement cette description sans ajouter d'information.",
    "title": "Génère un titre court à partir de cette description.",
    "enrich": "Améliore légèrement cette description en conservant uniquement les informations fournies.",
    "summarize": "Résume cette description en une phrase sans ajouter d'information.",
    "improve": "Améliore la qualité rédactionnelle de cette description citoyenne sans ajouter de fait.",
}

OPENINGS = (
    "Une initiative citoyenne à {place} : {activity}.",
    "À {place}, les habitants se mobilisent : {activity}.",
    "Le quartier de {place} propose une activité où {activity}.",
    "Les habitants de {place} sont invités à participer : {activity}.",
)
INFORMAL = (
    "on fait {category} a {place} et les gens du coin participe",
    "y aura {category} a {place}, venez aider le quartier",
    "{category} {place} habitants ensemble pour faire bouger les choses",
    "les gens de {place} vont faire {activity} c est une bonne initiative",
)
TYPO_TRANSFORMS = (
    (("à", "a"), ("é", "e")),
    (("citoyenne", "citoyene"), ("habitants", "abitants")),
    (("participent", "participe"), ("proposée", "proposer")),
    (("soutien", "soutient"), ("recyclage", "recyclage")),
)


def _clean(text):
    return re.sub(r"\s+", " ", text).strip()


def _apply_typo(text, variant):
    substitutions = TYPO_TRANSFORMS[variant % len(TYPO_TRANSFORMS)]
    for correct, typo in substitutions:
        text = text.replace(correct, typo)
    return text


def _make_sources():
    sources = []
    for event_index, event in enumerate(EVENT_TYPES):
        for location_index, place in enumerate(LOCATIONS):
            for variant in range(2):
                opening = OPENINGS[(event_index + location_index + variant) % len(OPENINGS)]
                polished = opening.format(place=place, activity=event["activity"])
                if variant:
                    polished = (
                        f"Cette activité à {place} met en avant {event['object']} "
                        f"et encourage la mobilisation des habitants."
                    )
                informal = INFORMAL[
                    (event_index * 3 + location_index + variant) % len(INFORMAL)
                ].format(
                    category=event["category"],
                    place=place,
                    activity=event["activity"],
                )
                typo = _apply_typo(informal, event_index + location_index + variant)
                incomplete = f"{event['title']} à {place}"
                sources.append({
                    "group": f"{event_index}:{location_index}:{variant}",
                    "event": event,
                    "place": place,
                    "polished": polished,
                    "informal": informal,
                    "typo": typo,
                    "incomplete": (
                        incomplete
                        if variant == 0
                        else f"Initiative {event['category']} à {place}"
                    ),
                })
    return sources


def _variants(source):
    event = source["event"]
    place = source["place"]
    polished = source["polished"]
    activity = event["activity"]
    title = event["title"]
    formal_variants = (
        source["typo"],
        source["informal"],
        source["incomplete"],
        source["incomplete"],
        source["polished"],
        (
            f"À {place}, une activité citoyenne est proposée autour de {event['category']}."
            if source["group"].endswith(":0")
            else f"Les habitants de {place} se mobilisent autour de {event['category']}."
        ),
    )
    targets = (
        f"{activity.capitalize()} à {place}.",
        f"À {place}, {event['rephrased_activity']}.",
        f"{title} à {place}",
        f"{title} à {place} : {activity}.",
        f"{title} à {place}.",
        polished,
    )
    actions = ("correct", "rephrase", "title", "enrich", "summarize", "improve")
    for action, input_text, output in zip(actions, formal_variants, targets):
        yield {
            "instruction": (
                f"{INSTRUCTIONS[action]} "
                f"Catégorie : {event['django_category']}."
            ),
            "input": _clean(input_text),
            "output": _clean(output),
        }


def _sensitive_tokens(text):
    return set(re.findall(r"\b\d+(?::\d+)?\b", text))


def validate(records):
    seen = set()
    errors = []
    for index, record in enumerate(records, start=1):
        if not record["input"] or not record["output"]:
            errors.append(f"Ligne {index}: entrée ou sortie vide.")
        key = tuple(record[field] for field in ("instruction", "input", "output"))
        if key in seen:
            errors.append(f"Ligne {index}: doublon.")
        seen.add(key)
        invented = _sensitive_tokens(record["output"]) - _sensitive_tokens(record["input"])
        if invented:
            errors.append(f"Ligne {index}: chiffres absents de l'entrée: {sorted(invented)}")
    return errors


def main():
    sources = _make_sources()
    random.Random(2026).shuffle(sources)

    # La séparation se fait sur les événements sources avant de générer leurs variantes.
    train_end = int(len(sources) * 0.8)
    validation_end = int(len(sources) * 0.9)
    source_splits = {
        "train": sources[:train_end],
        "validation": sources[train_end:validation_end],
        "test": sources[validation_end:],
    }

    splits = {
        name: [variant for source in groups for variant in _variants(source)]
        for name, groups in source_splits.items()
    }
    all_records = [row for rows in splits.values() for row in rows]
    errors = validate(all_records)
    if errors:
        raise SystemExit("\n".join(errors[:30]))

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name, rows in splits.items():
        path = DATA_DIR / f"{name}.jsonl"
        with path.open("w", encoding="utf-8", newline="\n") as output:
            for row in rows:
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({name: len(rows) for name, rows in splits.items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
