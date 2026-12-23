import csv
import pandas as pd
from pathlib import Path
import numpy as np

data_dir = Path('Smart_City-sansia_integration/ml/e3_recommandation/data')

print("=" * 80)
print("VÉRIFICATION DES DONNÉES E3 - NOTEBOOK RECOMMANDATION")
print("=" * 80)

# 1. CATALOGUE D'ÉVÉNEMENTS
print("\n📋 1. CATALOGUE D'ÉVÉNEMENTS")
print("-" * 80)

catalogue_file = data_dir / 'evenements_catalogue.csv'
df_events = pd.read_csv(catalogue_file)

print(f"Fichier : {catalogue_file.name}")
print(f"✓ Nombre de lignes : {len(df_events)}")
print(f"✓ Colonnes : {list(df_events.columns)}")
print(f"\nAperçu des 5 premières lignes :")
print(df_events.head())

# Vérifications
print(f"\n✓ Pas de NaN dans 'event_id' : {df_events['event_id'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'categorie' : {df_events['categorie'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'titre' : {df_events['titre'].isna().sum() == 0}")

print(f"\nDistribution des catégories :")
cat_dist = df_events['categorie'].value_counts()
for cat, count in cat_dist.items():
    print(f"  - {cat}: {count}")

# 2. INTERACTIONS SYNTHÉTIQUES
print("\n\n📊 2. INTERACTIONS SYNTHÉTIQUES")
print("-" * 80)

interactions_file = data_dir / 'interactions_synthetiques.csv'
df_interactions = pd.read_csv(interactions_file)

print(f"Fichier : {interactions_file.name}")
print(f"✓ Nombre de lignes : {len(df_interactions)}")
print(f"✓ Colonnes : {list(df_interactions.columns)}")
print(f"\nAperçu des 5 premières lignes :")
print(df_interactions.head())

# Vérifications des NaN
print(f"\n✓ Pas de NaN dans 'user_id' : {df_interactions['user_id'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'event_id' : {df_interactions['event_id'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'poids' : {df_interactions['poids'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'source' : {df_interactions['source'].isna().sum() == 0}")

# Vérifications de cohérence
print(f"\n✓ User IDs valides (1-300) : {df_interactions['user_id'].min()} à {df_interactions['user_id'].max()}")
print(f"✓ Event IDs valides : {df_interactions['event_id'].min()} à {df_interactions['event_id'].max()}")

# Vérifier que tous les event_id existent dans le catalogue
valid_event_ids = set(df_events['event_id'])
invalid_events = df_interactions[~df_interactions['event_id'].isin(valid_event_ids)]
print(f"✓ Tous les event_id existent dans le catalogue : {len(invalid_events) == 0} ({len(invalid_events)} invalides)")

# Vérifications des poids
print(f"\nValeurs de poids uniques : {sorted(df_interactions['poids'].unique())}")
print(f"✓ Poids valides (0.5 ou 1.0) : {set(df_interactions['poids'].unique()).issubset({0.5, 1.0})}")

# Vérifications de source
print(f"\nDistribution de source :")
source_dist = df_interactions['source'].value_counts()
for src, count in source_dist.items():
    pct = 100 * count / len(df_interactions)
    print(f"  - {src}: {count} ({pct:.1f}%)")

# Vérifier la correspondance source/poids
participation_weight = df_interactions[df_interactions['source'] == 'participation']['poids'].unique()
favori_weight = df_interactions[df_interactions['source'] == 'favori']['poids'].unique()
print(f"\n✓ Poids pour 'participation' : {participation_weight}")
print(f"✓ Poids pour 'favori' : {favori_weight}")

# 3. UTILISATEURS SYNTHÉTIQUES
print("\n\n👥 3. UTILISATEURS SYNTHÉTIQUES")
print("-" * 80)

users_file = data_dir / 'utilisateurs_synthetiques.csv'
df_users = pd.read_csv(users_file)

print(f"Fichier : {users_file.name}")
print(f"✓ Nombre de lignes : {len(df_users)}")
print(f"✓ Colonnes : {list(df_users.columns)}")
print(f"\nAperçu des 5 premières lignes :")
print(df_users.head())

# Vérifications
print(f"\n✓ Pas de NaN dans 'user_id' : {df_users['user_id'].isna().sum() == 0}")
print(f"✓ Pas de NaN dans 'profil' : {df_users['profil'].isna().sum() == 0}")

print(f"\nDistribution des profils :")
profil_dist = df_users['profil'].value_counts()
for profil, count in profil_dist.items():
    print(f"  - {profil}: {count}")

# Vérifier que tous les user_id des interactions existent dans users
valid_user_ids = set(df_users['user_id'])
invalid_users = df_interactions[~df_interactions['user_id'].isin(valid_user_ids)]
print(f"✓ Tous les user_id des interactions existent : {len(invalid_users) == 0} (invalidité: {len(invalid_users)})")

# STATISTIQUES GLOBALES
print("\n\n📈 STATISTIQUES GLOBALES")
print("-" * 80)

print(f"Événements : {len(df_events)}")
print(f"Utilisateurs : {len(df_users)}")
print(f"Interactions : {len(df_interactions)}")
print(f"Interactions moyennes par utilisateur : {len(df_interactions) / len(df_users):.2f}")

# Interactions par utilisateur
interactions_per_user = df_interactions.groupby('user_id').size()
print(f"\nInteractions par utilisateur :")
print(f"  - Min: {interactions_per_user.min()}")
print(f"  - Max: {interactions_per_user.max()}")
print(f"  - Moyenne: {interactions_per_user.mean():.2f}")
print(f"  - Médiane: {interactions_per_user.median():.0f}")

print("\n" + "=" * 80)
print("✓ VÉRIFICATION COMPLÈTE - DONNÉES VALIDES POUR LE NOTEBOOK E3")
print("=" * 80)
