# ÉTAPE 1 BIS : Préparation des Datasets

## 1️⃣ Analyser le CSV Haute-Garonne

Le dataset Haute-Garonne Environnement est open data (Licence Ouverte 2.0).

**Localisation** : `data/haute_garonne/lagenda-de-haute-garonne-environnement.csv`

### Commande pour analyser :
```bash
cd smartcity/
python manage.py analyser_dataset
```

### Résultat attendu :
```
✓ Séparateur détecté : ','
✓ Encodage détecté : utf-8

📊 Colonnes (4):
  - title
  - description
  - theme
  - tags

📋 Premières 5 lignes :
  Ligne 1:
    title: Nettoyage des berges du Lac de Chalette
    description: Rejoins-nous pour nettoyer les berges du lac...
    theme: Écologie
    tags: environnement;nettoyage;lac

📈 Total : 20 lignes
```

---

## 2️⃣ Préparer le catalogue d'événements

Le catalogue est **nettoyé** et **catégorisé** à partir du CSV brut.

### Nettoyage appliqué :
- ✓ Suppression des doublons (titre)
- ✓ Suppression des titres vides
- ✓ Regroupement en 8 catégories

### Regroupement des catégories :

| Catégorie | Mots-clés |
|-----------|-----------|
| **Écologie** | écologie, environnement, déchets, compostage, tri, nature, abeilles... |
| **Famille** | famille, enfants, baignade, pique-nique, yoga, bien-être... |
| **Culture** | musique, festival, artisanat, spectacle, concert, jazz... |
| **Sport & Nature** | sport, vélo, randonnée, trail, montagne, escalade... |
| **Gastronomie** | marché, cuisine, bio, local, producteurs, noël... |
| **Sensibilisation** | atelier, formation, conférence, diy, sensibilisation... |
| **Patrimoine** | visite, patrimoine, agriculture, histoire, ornithologie... |
| **Loisirs** | fêtes, animations, divertissement (catégorie par défaut) |

### Commande pour préparer :
```bash
cd smartcity/
python manage.py preparer_catalogue
```

### Sortie :
```
✓ 20 événements nettoyés (après doublons)

Distribution des catégories :
  - Écologie: 4
  - Culture: 3
  - Sport & Nature: 3
  - Sensibilisation: 3
  - ...

✓ Catalogue préparé : ml/e3_recommandation/data/evenements_catalogue.csv
```

**Fichier généré** : `data/evenements_catalogue.csv`
- Colonnes : `event_id, categorie, titre, description`
- Format : CSV (UTF-8, virgule)

---

## 3️⃣ Générer les données synthétiques

Les données synthétiques simulent **300 utilisateurs** avec des profils variés.

### Profils d'utilisateurs :

| Profil | Préférences | Nombre |
|--------|-------------|--------|
| **Sportif** | 60% Sport & Nature, 20% Famille, 20% Loisirs | 60 users |
| **Écolo** | 50% Écologie, 30% Sensibilisation, 20% Patrimoine | 60 users |
| **Culturel** | 60% Culture, 20% Patrimoine, 20% Loisirs | 60 users |
| **Famille** | 50% Famille, 30% Loisirs, 20% Gastronomie | 60 users |
| **Curieux** | Distribution uniforme (15% chaque) | 60 users |

**Total** : 300 utilisateurs, ~15 interactions/user en moyenne

### Répartition des interactions :
- **60% Participations** (poids = 1.0)
- **40% Favoris** (poids = 0.5)

### SEED = 42 :
Pour reproductibilité : random, numpy, torch utilisent SEED = 42 partout.

### Commande pour générer :
```bash
cd smartcity/
python manage.py generer_synthetique
```

### Sortie :
```
✓ 20 événements chargés

📊 Génération des données synthétiques...

✓ 4500 interactions synthétiques générées
✓ 300 utilisateurs synthétiques générés

📈 Statistiques :
  - Utilisateurs total : 300
  - Interactions total : 4500
  - Interactions moyennes/user : 15.0
  - Participations : 2700 (60%)
  - Favoris : 1800 (40%)

  Par profil :
    - sportif: 60 utilisateurs
    - écolo: 60 utilisateurs
    - culturel: 60 utilisateurs
    - famille: 60 utilisateurs
    - curieux: 60 utilisateurs
```

**Fichiers générés** :
- `data/interactions_synthetiques.csv` → Utilisé pour l'entraînement
- `data/utilisateurs_synthetiques.csv` → Analyse seulement

---

## 📋 Workflow complet

```bash
cd smartcity/

# 1. Analyser le dataset Haute-Garonne
python manage.py analyser_dataset

# 2. Préparer le catalogue
python manage.py preparer_catalogue

# 3. Générer les données synthétiques
python manage.py generer_synthetique

# Résultat : 4 fichiers CSV dans ml/e3_recommandation/data/
```

---

## 📂 Structure finale

```
ml/e3_recommandation/
├── data/
│   ├── .gitkeep
│   ├── haute_garonne/
│   │   └── lagenda-de-haute-garonne-environnement.csv  (source)
│   ├── evenements_catalogue.csv                         (généré)
│   ├── interactions_reelles.csv                         (export Django)
│   ├── interactions_synthetiques.csv                    (généré)
│   └── utilisateurs_synthetiques.csv                    (analyse)
├── preparer_catalogue.py                                (standalone)
├── generer_synthetique.py                               (standalone)
└── README.md
```

---

## 🚀 Prochaine étape

Une fois l'ÉTAPE 1 BIS complète, tu auras :
- ✅ Données réelles (via `export_interactions`)
- ✅ Catalogue nettoyé et catégorisé
- ✅ Données synthétiques pour l'entraînement

**Prochaine étape** : ÉTAPE 2 (Notebook d'entraînement)
- Charger les interactions (réelles + synthétiques)
- Entraîner le modèle de factorisation matricielle
- Évaluer Recall@5 et NDCG@5
- Comparer avec baselines
