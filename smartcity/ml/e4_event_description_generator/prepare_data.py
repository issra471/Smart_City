import hashlib
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

LOCATIONS = [
    "Cocody", "Yopougon", "Marcory", "Plateau", "Treichville",
    "Abobo", "Koumassi", "Bingerville", "Grand-Bassam",
]

EVENTS = [
    ("nettoyage de quartier", "Nettoyage citoyen", "des habitants sont invités à nettoyer les espaces publics"),
    ("nettoyage de plage", "Nettoyage de plage", "des volontaires ramasseront les déchets près du littoral"),
    ("plantation d'arbres", "Plantation participative", "des jeunes et des familles planteront des arbres urbains"),
    ("collecte de dons", "Collecte solidaire", "des dons utiles seront collectés pour les familles nécessiteuses"),
    ("atelier de recyclage", "Atelier de recyclage", "les participants apprendront à fabriquer des objets à partir de déchets"),
    ("marché local", "Marché de quartier", "les producteurs locaux présenteront leurs produits"),
    ("tournoi sportif", "Tournoi sportif", "plusieurs équipes locales s'affronteront dans une compétition ouverte"),
    ("concert", "Concert citoyen", "des artistes locaux présenteront une soirée musicale"),
    ("sensibilisation", "Campagne de sensibilisation", "des animateurs partageront des conseils avec les habitants"),
    ("vaccination ou dépistage", "Campagne de santé", "une équipe médicale proposera des dépistages gratuits"),
]


def _clean(text):
    return " ".join(text.split()).strip()


def record(instruction, source_text, output, category, source):
    return {
        "instruction": instruction,
        "input": _clean(source_text),
        "output": _clean(output),
        "category": category,
        "source": source,
    }


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)

    records = []
    for i, (category, title, activity) in enumerate(EVENTS):
        for j, location in enumerate(LOCATIONS):
            base = f"Une initiative {activity} à {location}."
            informal = f"on veut faire {category} a {location} avec les habitants"
            typo = f"projet de {category} a {location} pour aidez le quartier"
            incomplete = f"{title} à {location}"
            well_written = f"{title} à {location}. Cette activité citoyenne permettra aux habitants de participer à une initiative locale."

            records.extend([
                record("Améliore et professionnalise cette description d'événement citoyen.", informal, base, category, "synthetic"),
                record("Corrige les fautes d'orthographe et améliore la qualité rédactionnelle.", typo, base, category, "synthetic"),
                record("Reformule clairement cette description d'événement citoyen.", incomplete, base, category, "synthetic"),
                record("Génère un titre court pour cet événement.", base, title, category, "synthetic"),
                record("Résume cette description d'événement citoyen.", well_written + " " + base, base, category, "synthetic"),
                record("Enrichis légèrement cette description sans ajouter de date, heure, budget ou partenaire.", incomplete, base, category, "synthetic"),
            ])

    # Dédoublonnage exact sur le contenu visible des exemples.
    unique = {}
    for item in records:
        key = hashlib.sha256(
            json.dumps(item, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        unique[key] = item
    records = list(unique.values())

    random.Random(2026).shuffle(records)
    train_end = int(len(records) * 0.8)
    validation_end = int(len(records) * 0.9)
    splits = {
        "train.jsonl": records[:train_end],
        "validation.jsonl": records[train_end:validation_end],
        "test.jsonl": records[validation_end:],
    }

    for filename, split in splits.items():
        with (PROCESSED / filename).open("w", encoding="utf-8") as destination:
            for item in split:
                destination.write(json.dumps(item, ensure_ascii=False) + "\n")

    (RAW / "synthetic_event_descriptions.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps({
        "total": len(records),
        "train": len(splits["train.jsonl"]),
        "validation": len(splits["validation.jsonl"]),
        "test": len(splits["test.jsonl"]),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
