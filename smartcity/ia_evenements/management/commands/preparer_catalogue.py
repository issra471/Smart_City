"""
Commande Django pour préparer le catalogue d'événements.

Usage :
  python manage.py preparer_catalogue
"""

import csv
from pathlib import Path
from collections import Counter

from django.core.management.base import BaseCommand, CommandError


# Mapping thème -> catégorie
THEME_TO_CATEGORY = {
    # 1. ÉCOLOGIE
    "écologie": "Écologie",
    "environnement": "Écologie",
    "déchets": "Écologie",
    "compostage": "Écologie",
    "tri-sélectif": "Écologie",
    "tri": "Écologie",
    "recyclage": "Écologie",
    "zéro-déchet": "Écologie",
    "biodiversité": "Écologie",
    "nature": "Écologie",
    "abeilles": "Écologie",
    "apiculture": "Écologie",
    "écolo": "Écologie",
    "nettoyage": "Écologie",

    # 2. FAMILLE
    "famille": "Famille",
    "enfants": "Famille",
    "baignade": "Famille",
    "pique-nique": "Famille",
    "yoga": "Famille",
    "bien-être": "Famille",
    "détente": "Famille",
    "jeux": "Famille",
    "loisirs": "Famille",
    "jeunesse": "Famille",

    # 3. CULTURE
    "musique": "Culture",
    "festival": "Culture",
    "artisanat": "Culture",
    "art": "Culture",
    "spectacle": "Culture",
    "concert": "Culture",
    "jazz": "Culture",
    "cinéma": "Culture",
    "théâtre": "Culture",
    "exposition": "Culture",

    # 4. SPORT & NATURE
    "sport": "Sport & Nature",
    "vélo": "Sport & Nature",
    "randonnée": "Sport & Nature",
    "trail": "Sport & Nature",
    "running": "Sport & Nature",
    "marche": "Sport & Nature",
    "montagne": "Sport & Nature",
    "escalade": "Sport & Nature",
    "natation": "Sport & Nature",
    "fitness": "Sport & Nature",
    "pyrénées": "Sport & Nature",

    # 5. GASTRONOMIE
    "marché": "Gastronomie",
    "bio": "Gastronomie",
    "cuisine": "Gastronomie",
    "nourriture": "Gastronomie",
    "gastronomie": "Gastronomie",
    "restaurant": "Gastronomie",
    "local": "Gastronomie",
    "producteurs": "Gastronomie",
    "noël": "Gastronomie",
    "artisanal": "Gastronomie",

    # 6. SENSIBILISATION & ÉDUCATION
    "atelier": "Sensibilisation",
    "formation": "Sensibilisation",
    "conférence": "Sensibilisation",
    "sensibilisation": "Sensibilisation",
    "apprentissage": "Sensibilisation",
    "diy": "Sensibilisation",
    "construction": "Sensibilisation",
    "science": "Sensibilisation",
    "climat": "Sensibilisation",

    # 7. PATRIMOINE & DÉCOUVERTE
    "visite": "Patrimoine",
    "patrimoine": "Patrimoine",
    "agriculture": "Patrimoine",
    "histoire": "Patrimoine",
    "découverte": "Patrimoine",
    "observation": "Patrimoine",
    "ornithologie": "Patrimoine",
    "oiseaux": "Patrimoine",

    # 8. LOISIRS & DIVERTISSEMENT
    "fêtes": "Loisirs",
    "celebrations": "Loisirs",
    "animations": "Loisirs",
}


def detect_category(title, description, tags_str):
    """
    Détecte la catégorie d'un événement en cherchant des mots-clés.
    """
    text = f"{title} {description} {tags_str}".lower()

    for keyword, category in THEME_TO_CATEGORY.items():
        if keyword.lower() in text:
            return category

    return "Loisirs"


class Command(BaseCommand):
    help = "Prépare le catalogue d'événements (nettoyage et catégorisation)."

    def handle(self, *args, **options):
        # Répertoires
        project_root = Path(__file__).resolve().parent.parent.parent.parent.parent
        ml_dir = project_root / "ml" / "e3_recommandation"
        data_dir = ml_dir / "data"

        input_file = data_dir / "haute_garonne" / "lagenda-de-haute-garonne-environnement.csv"
        output_file = data_dir / "evenements_catalogue.csv"

        if not input_file.exists():
            raise CommandError(f"❌ Fichier source non trouvé : {input_file}")

        self.stdout.write(f"📖 Lecture de {input_file}...")

        # Charger et nettoyer
        events = []
        titles_seen = set()
        category_counts = Counter()

        with open(input_file, 'r', encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f, delimiter=';')
            for idx, row in enumerate(reader, 1):
                title = row.get('Titre', '').strip()
                description = row.get('Description longue', '').strip()
                theme = row.get('Mots clés', '').strip()
                tags = row.get('Tags du lieu', '').strip()

                # Vérifier les titres vides
                if not title:
                    self.stdout.write(f"  ⚠️  Ligne {idx} : titre vide")
                    continue

                # Vérifier les doublons
                if title in titles_seen:
                    self.stdout.write(f"  ⚠️  Doublon : '{title}'")
                    continue

                titles_seen.add(title)

                # Détecter la catégorie
                category = detect_category(title, description, f"{theme} {tags}")
                category_counts[category] += 1

                events.append({
                    'event_id': len(events) + 1,
                    'categorie': category,
                    'titre': title,
                    'description': description,
                })

        self.stdout.write(self.style.SUCCESS(f"\n✓ {len(events)} événements nettoyés"))
        self.stdout.write("\nDistribution des catégories :")
        for cat, count in sorted(category_counts.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  - {cat}: {count}")

        # Écrire le CSV de sortie
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['event_id', 'categorie', 'titre', 'description'])
            writer.writeheader()
            writer.writerows(events)

        self.stdout.write(self.style.SUCCESS(f"\n✓ Catalogue préparé : {output_file}"))
