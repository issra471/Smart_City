"""
Commande Django pour générer les données synthétiques d'entraînement.

Usage :
  python manage.py generer_synthetique

Génère :
  - 300 utilisateurs avec profils variés
  - 8 à 20 interactions par utilisateur
  - 60% participations / 40% favoris
"""

import csv
import random
import numpy as np
from pathlib import Path
from collections import defaultdict

from django.core.management.base import BaseCommand, CommandError


# SEED = 42 pour reproductibilité
SEED = 42
random.seed(SEED)
np.random.seed(SEED)

# Profils d'utilisateurs
PROFILS = {
    "sportif": {
        "poids": {"Sport & Nature": 0.6, "Famille": 0.2, "Loisirs": 0.2},
        "count": 60,
    },
    "écolo": {
        "poids": {"Écologie": 0.5, "Sensibilisation": 0.3, "Patrimoine": 0.2},
        "count": 60,
    },
    "culturel": {
        "poids": {"Culture": 0.6, "Patrimoine": 0.2, "Loisirs": 0.2},
        "count": 60,
    },
    "famille": {
        "poids": {"Famille": 0.5, "Loisirs": 0.3, "Gastronomie": 0.2},
        "count": 60,
    },
    "curieux": {
        "poids": {
            "Écologie": 0.15,
            "Culture": 0.15,
            "Sport & Nature": 0.15,
            "Gastronomie": 0.15,
            "Sensibilisation": 0.15,
            "Patrimoine": 0.15,
            "Famille": 0.1,
        },
        "count": 60,
    },
}


def charge_catalogue(data_dir):
    """Charge les événements du catalogue préparé."""
    catalogue_file = data_dir / "evenements_catalogue.csv"

    if not catalogue_file.exists():
        return []

    events = []
    with open(catalogue_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            events.append({
                'event_id': int(row['event_id']),
                'categorie': row['categorie'],
                'titre': row['titre'],
            })

    return events


def generer_interactions_pareto(events, poids_profil, nb_interactions):
    """Génère des interactions avec loi de Pareto."""
    if not events:
        return []

    # Regrouper par catégorie
    events_par_cat = defaultdict(list)
    for event in events:
        events_par_cat[event['categorie']].append(event)

    # Sélectionner selon préférences
    selected_events = []
    for categorie, poids in poids_profil.items():
        if categorie in events_par_cat:
            nb_events_cat = max(1, int(poids * nb_interactions))
            selected_events.extend(
                random.sample(
                    events_par_cat[categorie],
                    min(nb_events_cat, len(events_par_cat[categorie]))
                )
            )

    # Compléter si nécessaire
    if len(selected_events) < nb_interactions:
        remaining = nb_interactions - len(selected_events)
        selected_events.extend(random.sample(events, min(remaining, len(events))))

    selected_events = random.sample(selected_events, min(nb_interactions, len(selected_events)))

    interactions = []
    for event in selected_events:
        source = "participation" if random.random() < 0.6 else "favori"
        poids = 1.0 if source == "participation" else 0.5

        interactions.append({
            'event_id': event['event_id'],
            'poids': poids,
            'source': source,
        })

    return interactions


class Command(BaseCommand):
    help = "Génère les données synthétiques pour l'entraînement."

    def handle(self, *args, **options):
        project_root = Path(__file__).resolve().parent.parent.parent.parent.parent
        ml_dir = project_root / "ml" / "e3_recommandation"
        data_dir = ml_dir / "data"

        self.stdout.write("📊 Génération des données synthétiques...")

        # Charger le catalogue
        events = charge_catalogue(data_dir)
        if not events:
            raise CommandError(f"❌ Catalogue non trouvé. Exécute d'abord : python manage.py preparer_catalogue")

        self.stdout.write(self.style.SUCCESS(f"✓ {len(events)} événements chargés"))

        # Générer les utilisateurs
        interactions_list = []
        utilisateurs_list = []
        user_id = 1

        for profil_name, profil_config in PROFILS.items():
            for _ in range(profil_config["count"]):
                nb_interactions = random.randint(8, 20)

                interactions = generer_interactions_pareto(
                    events,
                    profil_config["poids"],
                    nb_interactions,
                )

                for interaction in interactions:
                    interactions_list.append({
                        'user_id': user_id,
                        'event_id': interaction['event_id'],
                        'poids': interaction['poids'],
                        'source': interaction['source'],
                    })

                utilisateurs_list.append({
                    'user_id': user_id,
                    'profil': profil_name,
                })

                user_id += 1

        # Écrire interactions_synthetiques.csv
        interactions_file = data_dir / "interactions_synthetiques.csv"
        with open(interactions_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['user_id', 'event_id', 'poids', 'source'])
            writer.writeheader()
            writer.writerows(interactions_list)

        self.stdout.write(self.style.SUCCESS(f"✓ {len(interactions_list)} interactions synthétiques générées"))

        # Écrire utilisateurs_synthetiques.csv
        utilisateurs_file = data_dir / "utilisateurs_synthetiques.csv"
        with open(utilisateurs_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['user_id', 'profil'])
            writer.writeheader()
            writer.writerows(utilisateurs_list)

        self.stdout.write(self.style.SUCCESS(f"✓ {len(utilisateurs_list)} utilisateurs synthétiques générés"))

        # Statistiques
        self.stdout.write("\n📈 Statistiques :")
        self.stdout.write(f"  - Utilisateurs total : {user_id - 1}")
        self.stdout.write(f"  - Interactions total : {len(interactions_list)}")
        self.stdout.write(f"  - Interactions moyennes/user : {len(interactions_list) / (user_id - 1):.1f}")

        nb_part = sum(1 for i in interactions_list if i['source'] == 'participation')
        nb_fav = sum(1 for i in interactions_list if i['source'] == 'favori')
        self.stdout.write(f"  - Participations : {nb_part} ({100*nb_part//len(interactions_list)}%)")
        self.stdout.write(f"  - Favoris : {nb_fav} ({100*nb_fav//len(interactions_list)}%)")

        self.stdout.write("\n  Par profil :")
        for profil_name, profil_config in PROFILS.items():
            count = profil_config["count"]
            self.stdout.write(f"    - {profil_name}: {count} utilisateurs")
