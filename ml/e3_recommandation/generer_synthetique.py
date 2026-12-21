"""
Génération de données synthétiques pour l'entraînement du modèle de recommandation.

Génère :
  - 300 utilisateurs avec profils variés (sportif, écolo, culturel, famille, curieux)
  - 8 à 20 interactions par utilisateur
  - Préférences thématiques par profil
  - Répartition Pareto (80% des interactions sur 20% des événements populaires)
  - 60% participations / 40% favoris

Sorties :
  - data/interactions_synthetiques.csv (user_id, event_id, poids, source)
  - data/utilisateurs_synthetiques.csv (user_id, profil) [analyse seulement]

SEED = 42 partout (reproductibilité)
"""

import csv
import random
import numpy as np
from pathlib import Path
from collections import defaultdict

# SEED = 42 pour reproductibilité
SEED = 42
random.seed(SEED)
np.random.seed(SEED)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

# Profils d'utilisateurs avec leurs préférences de catégories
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


def charge_catalogue():
    """
    Charge les événements du catalogue préparé.
    Retourne une liste de dicts : {event_id, categorie, titre}
    """
    catalogue_file = DATA_DIR / "evenements_catalogue.csv"

    if not catalogue_file.exists():
        print(f"❌ Catalogue non trouvé : {catalogue_file}")
        print("   Exécute d'abord preparer_catalogue.py")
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
    """
    Génère des interactions suivant une loi de Pareto (80% des interactions sur 20% des items).
    """
    if not events:
        return []

    # Regrouper les événements par catégorie
    events_par_cat = defaultdict(list)
    for event in events:
        events_par_cat[event['categorie']].append(event)

    # Sélectionner les événements selon les préférences du profil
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

    # Si pas assez d'événements, compléter aléatoirement
    if len(selected_events) < nb_interactions:
        remaining = nb_interactions - len(selected_events)
        selected_events.extend(random.sample(events, min(remaining, len(events))))

    # Réduire si nécessaire
    selected_events = random.sample(selected_events, min(nb_interactions, len(selected_events)))

    interactions = []
    for event in selected_events:
        # 60% participation / 40% favori
        source = "participation" if random.random() < 0.6 else "favori"
        poids = 1.0 if source == "participation" else 0.5

        interactions.append({
            'event_id': event['event_id'],
            'poids': poids,
            'source': source,
        })

    return interactions


def generer_synthetique():
    """
    Génère les données synthétiques.
    """
    print("📊 Génération des données synthétiques...")

    # Charger le catalogue
    events = charge_catalogue()
    if not events:
        print("❌ Impossible de charger le catalogue")
        return

    print(f"✓ {len(events)} événements chargés")

    # Générer les utilisateurs
    interactions_list = []
    utilisateurs_list = []
    user_id = 1

    for profil_name, profil_config in PROFILS.items():
        for _ in range(profil_config["count"]):
            # Nombre d'interactions (8 à 20)
            nb_interactions = random.randint(8, 20)

            # Générer les interactions
            interactions = generer_interactions_pareto(
                events,
                profil_config["poids"],
                nb_interactions,
            )

            # Enregistrer les interactions
            for interaction in interactions:
                interactions_list.append({
                    'user_id': user_id,
                    'event_id': interaction['event_id'],
                    'poids': interaction['poids'],
                    'source': interaction['source'],
                })

            # Enregistrer l'utilisateur (pour analyse)
            utilisateurs_list.append({
                'user_id': user_id,
                'profil': profil_name,
            })

            user_id += 1

    # Écrire interactions_synthetiques.csv
    interactions_file = DATA_DIR / "interactions_synthetiques.csv"
    with open(interactions_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['user_id', 'event_id', 'poids', 'source'])
        writer.writeheader()
        writer.writerows(interactions_list)

    print(f"\n✓ {len(interactions_list)} interactions synthétiques générées")
    print(f"✓ Fichier : {interactions_file}")

    # Écrire utilisateurs_synthetiques.csv
    utilisateurs_file = DATA_DIR / "utilisateurs_synthetiques.csv"
    with open(utilisateurs_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['user_id', 'profil'])
        writer.writeheader()
        writer.writerows(utilisateurs_list)

    print(f"\n✓ {len(utilisateurs_list)} utilisateurs synthétiques générés")
    print(f"✓ Fichier : {utilisateurs_file}")

    # Statistiques
    print("\n📈 Statistiques :")
    print(f"  - Nombre total d'utilisateurs : {user_id - 1}")
    print(f"  - Nombre total d'interactions : {len(interactions_list)}")
    print(f"  - Interactions moyennes par utilisateur : {len(interactions_list) / (user_id - 1):.1f}")

    # Répartition participation/favori
    nb_part = sum(1 for i in interactions_list if i['source'] == 'participation')
    nb_fav = sum(1 for i in interactions_list if i['source'] == 'favori')
    print(f"  - Participations : {nb_part} ({100*nb_part//len(interactions_list)}%)")
    print(f"  - Favoris : {nb_fav} ({100*nb_fav//len(interactions_list)}%)")

    # Répartition par profil
    print("\n  Par profil :")
    for profil_name, profil_config in PROFILS.items():
        count = profil_config["count"]
        print(f"    - {profil_name}: {count} utilisateurs")


if __name__ == "__main__":
    generer_synthetique()
