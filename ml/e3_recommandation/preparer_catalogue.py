"""
Préparation du catalogue d'événements à partir de l'agenda open data Haute-Garonne.

Entrée : data/haute_garonne/lagenda-de-haute-garonne-environnement.csv
Sortie : data/evenements_catalogue.csv (event_id, categorie, titre, description)

Nettoyage :
  - Suppression des doublons (titre)
  - Suppression des titres vides
  - Regroupement des thèmes en 6-8 catégories

Regroupement des catégories :
  Les thèmes/tags du dataset original sont regroupés en 8 classes :
  
  1. ÉCOLOGIE
     - Mots-clés : écologie, environnement, déchets, compostage, tri-sélectif, 
       recyclage, zéro-déchet, biodiversité, nature, abeilles, apiculture
  
  2. FAMILLE
     - Mots-clés : enfants, famille, baignade, pique-nique, yoga, bien-être, 
       détente, jeux, loisirs jeunesse
  
  3. CULTURE
     - Mots-clés : musique, festival, artisanat, art, spectacle, concert, 
       jazz, cinéma, théâtre, exposition
  
  4. SPORT & NATURE
     - Mots-clés : sport, vélo, randonnée, trail, running, marche, montagne, 
       escalade, natation, fitness
  
  5. GASTRONOMIE
     - Mots-clés : marché, cuisine, nourriture, gastronomie, restaurant, 
       bio, local, producteurs
  
  6. SENSIBILISATION & ÉDUCATION
     - Mots-clés : atelier, formation, conférence, sensibilisation, 
       apprentissage, diy, construction
  
  7. PATRIMOINE & DÉCOUVERTE
     - Mots-clés : visite, patrimoine, agriculture, histoire, découverte, 
       patrimoine culturel, géologie
  
  8. LOISIRS & DIVERTISSEMENT
     - Mots-clés : jeux, divertissement, fêtes, célébrations, 
       animations générales

Stratégie : 
  - Chaque événement est traité pour détecter les mots-clés présents dans ses 
    thèmes, description et tags.
  - Le premier mot-clé détecté détermine la catégorie (priorité hiérarchique).
  - Par défaut : LOISIRS & DIVERTISSEMENT
"""

import csv
import re
from pathlib import Path
from collections import Counter

# Définir le répertoire de sortie
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# Mapping thème -> catégorie (priorité de haut en bas)
THEME_TO_CATEGORY = {
    # 1. ÉCOLOGIE (priorité haute)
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
    Retourne la première catégorie trouvée, sinon "Loisirs".
    """
    text = f"{title} {description} {tags_str}".lower()

    # Chercher chaque mot-clé dans le texte
    for keyword, category in THEME_TO_CATEGORY.items():
        if keyword.lower() in text:
            return category

    return "Loisirs"  # Catégorie par défaut


def prepare_catalogue():
    """
    Nettoie et prépare le catalogue d'événements.
    """
    input_file = DATA_DIR / "haute_garonne" / "lagenda-de-haute-garonne-environnement.csv"
    output_file = DATA_DIR / "evenements_catalogue.csv"

    if not input_file.exists():
        print(f"❌ Fichier non trouvé : {input_file}")
        return

    print(f"📖 Lecture de {input_file}...")

    # Charger le CSV
    events = []
    titles_seen = set()
    category_counts = Counter()

    with open(input_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, 1):
            title = row.get('title', '').strip()
            description = row.get('description', '').strip()
            theme = row.get('theme', '').strip()
            tags = row.get('tags', '').strip()

            # Vérifier les titres vides
            if not title:
                print(f"  ⚠️  Ligne {idx} : titre vide, ignoré")
                continue

            # Vérifier les doublons
            if title in titles_seen:
                print(f"  ⚠️  Doublon détecté : '{title}', ignoré")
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

    print(f"\n✓ {len(events)} événements chargés (après nettoyage)")
    print(f"\nDistribution des catégories :")
    for cat, count in sorted(category_counts.items(), key=lambda x: -x[1]):
        print(f"  - {cat}: {count}")

    # Écrire le CSV de sortie
    with open(output_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['event_id', 'categorie', 'titre', 'description'])
        writer.writeheader()
        writer.writerows(events)

    print(f"\n✓ Catalogue préparé : {output_file}")
    print(f"\nRègles de regroupement appliquées :")
    print(f"  1. ÉCOLOGIE : écologie, environnement, déchets, biodiversité, nature...")
    print(f"  2. FAMILLE : famille, enfants, baignade, pique-nique, yoga...")
    print(f"  3. CULTURE : musique, festival, artisanat, spectacle, concert...")
    print(f"  4. SPORT & NATURE : sport, vélo, randonnée, trail, montagne...")
    print(f"  5. GASTRONOMIE : marché, cuisine, bio, local, producteurs...")
    print(f"  6. SENSIBILISATION : atelier, formation, conférence, diy...")
    print(f"  7. PATRIMOINE : visite, patrimoine, agriculture, histoire...")
    print(f"  8. LOISIRS : fêtes, animations, divertissement...")


if __name__ == "__main__":
    prepare_catalogue()
