# 📖 Guide d'Exécution - E3 Recommandation d'Événements

## 🚀 Lancer l'infrastructure complète

Cet document te guide à travers chaque étape pour construire le modèle de recommandation d'événements.

---

## ⚙️ Étape 0 : Installation des dépendances

```bash
cd smartcity/

# 1. Installer les dépendances Django (si nécessaire)
pip install -r requirements.txt

# 2. Installer les dépendances ML
pip install -r requirements-ml.txt
```

---

## 📦 ÉTAPE 1 : Infrastructure ✅ COMPLÉTÉE

**Fichier de résumé** : `ml/e3_recommandation/ETAPE_1_RESUME.md`

Qu'est-ce qui a été créé :
- ✅ Arborescence `ml/e3_recommandation/`
- ✅ `requirements-ml.txt` (dépendances PyTorch, pandas, etc.)
- ✅ `.gitignore` mis à jour (modèles et datasets)
- ✅ App Django `ia_evenements` minimale
- ✅ 4 commandes Django pour les datasets
- ✅ Documentation complète

---

## 📊 ÉTAPE 1 BIS : Datasets

**Workflow complet** : `ml/e3_recommandation/ETAPE_1_BIS.md`

### Commande 1 : Analyser le dataset Haute-Garonne

```bash
cd smartcity/
python manage.py analyser_dataset
```

**Sortie** :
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
    ...

📈 Total : 20 lignes
```

✅ **Fichier créé** : Aucun (commande d'analyse)

---

### Commande 2 : Préparer le catalogue

```bash
cd smartcity/
python manage.py preparer_catalogue
```

**Ce que ça fait** :
1. Charge le CSV Haute-Garonne brut
2. Nettoie (supprime doublons, titres vides)
3. Catégorise les 20 événements en 8 catégories
4. Exporte en CSV

**Sortie** :
```
✓ 20 événements nettoyés

Distribution des catégories :
  - Écologie: 4
  - Culture: 3
  - Sport & Nature: 3
  - Sensibilisation: 3
  - Gastronomie: 2
  - Famille: 2
  - Patrimoine: 2
  - Loisirs: 1

✓ Catalogue préparé : ml/e3_recommandation/data/evenements_catalogue.csv
```

✅ **Fichier créé** :
- `ml/e3_recommandation/data/evenements_catalogue.csv`

---

### Commande 3 : Générer les données synthétiques

```bash
cd smartcity/
python manage.py generer_synthetique
```

**Ce que ça fait** :
1. Charge le catalogue préparé
2. Génère 300 utilisateurs avec 5 profils (sportif, écolo, culturel, famille, curieux)
3. Chaque utilisateur : 8-20 interactions
4. Répartition : 60% participations (poids=1.0) / 40% favoris (poids=0.5)
5. SEED=42 pour reproductibilité

**Sortie** :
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

✅ **Fichiers créés** :
- `ml/e3_recommandation/data/interactions_synthetiques.csv`
- `ml/e3_recommandation/data/utilisateurs_synthetiques.csv`

---

### Commande 4 : Exporter les interactions réelles (optionnel)

```bash
cd smartcity/
python manage.py export_interactions --statut published
```

**Ce que ça fait** :
1. Exporte les participations et favoris de la base Django
2. Applique les poids (participation=1.0, favori=0.5, les deux=1.0)
3. Exporte le catalogue d'événements

**Sortie** :
```
✓ N interactions exportées
✓ M événements exportés
✓ Données prêtes pour l'entraînement
```

✅ **Fichiers créés** :
- `ml/e3_recommandation/data/interactions_reelles.csv`
- `ml/e3_recommandation/data/evenements_reels.csv`

**Options** :
- `--statut published` (défaut) → Événements publiés
- `--statut pending` → Événements en attente
- `--statut rejected` → Événements refusés

---

## 🤖 ÉTAPE 2 : Entraînement du modèle (À faire après ÉTAPE 1 BIS)

**Localisation** : `ml/e3_recommandation/e3_entrainement.ipynb` (À créer)

Le notebook fera :
1. Charger les interactions (réelles + synthétiques)
2. Entraîner le modèle de factorisation matricielle PyTorch
   - Embeddings utilisateur (dim=32)
   - Embeddings événement (dim=32)
   - Embeddings catégorie (dim=16)
   - Fusion simple (MLP)
3. Évaluer :
   - Recall@5
   - NDCG@5
4. Comparer avec baselines :
   - Aléatoire
   - Événements populaires
   - Même catégorie
5. Sauvegarder `reco_model.pt`

---

## 📂 Structure finale après ÉTAPE 1 BIS

```
Smart_City-sansia_integration/
├── ml/
│   └── e3_recommandation/
│       ├── data/
│       │   ├── .gitkeep
│       │   ├── haute_garonne/
│       │   │   └── lagenda-de-haute-garonne-environnement.csv
│       │   ├── evenements_catalogue.csv              ✅
│       │   ├── interactions_synthetiques.csv         ✅
│       │   ├── utilisateurs_synthetiques.csv         ✅
│       │   └── interactions_reelles.csv              (optionnel)
│       ├── README.md
│       ├── ETAPE_1_RESUME.md
│       ├── ETAPE_1_BIS.md
│       ├── preparer_catalogue.py
│       ├── generer_synthetique.py
│       └── e3_entrainement.ipynb                     (À créer)
│
└── smartcity/
    ├── ia_evenements/
    │   ├── __init__.py
    │   ├── apps.py
    │   └── management/commands/
    │       ├── __init__.py
    │       ├── export_interactions.py
    │       ├── analyser_dataset.py
    │       ├── preparer_catalogue.py
    │       └── generer_synthetique.py
    ├── requirements-ml.txt
    ├── requirements.txt
    ├── .gitignore (mis à jour)
    └── config/settings.py (INSTALLED_APPS mis à jour)
```

---

## 🔍 Vérification

Après ÉTAPE 1 BIS, vérifie que les fichiers suivants existent :

```bash
# Depuis la racine du projet
ls -la ml/e3_recommandation/data/

# Doit afficher :
# .gitkeep
# haute_garonne/lagenda-de-haute-garonne-environnement.csv
# evenements_catalogue.csv
# interactions_synthetiques.csv
# utilisateurs_synthetiques.csv
# [interactions_reelles.csv - si export_interactions a été exécutée]
```

---

## 📝 Paramètres importants

### SEED = 42
Partout (random, numpy, torch) pour **reproductibilité complète**.

### Poids des interactions
- **Participation** : 1.0
- **Favori** : 0.5
- **Les deux** : 1.0 (pas d'addition)

### Distribution synthétique
- **Nombre d'utilisateurs** : 300
- **Interactions/utilisateur** : 8-20
- **Répartition** : 60% participation / 40% favori
- **Profils** : 5 (sportif, écolo, culturel, famille, curieux)

### Catégories
8 catégories regroupées à partir des mots-clés du dataset Haute-Garonne :
1. Écologie
2. Famille
3. Culture
4. Sport & Nature
5. Gastronomie
6. Sensibilisation
7. Patrimoine
8. Loisirs

---

## ⚠️ Dépannage

### Python introuvable
```bash
# Windows avec WSL
wsl python manage.py analyser_dataset

# Linux/macOS
python3 manage.py analyser_dataset
```

### Fichier CSV introuvable
Vérifie que le fichier source existe :
```bash
ls -la ml/e3_recommandation/data/haute_garonne/
```

### Erreur d'encodage
Le script détecte automatiquement l'encodage (utf-8, latin-1, iso-8859-1).
Si ça ne marche pas, spécifie l'encodage dans le fichier source.

### Pandas/NumPy non installés
```bash
pip install pandas==2.0.3 numpy==1.24.3
```

---

## 📚 Documentation complète

- **ÉTAPE 1** : `ml/e3_recommandation/ETAPE_1_RESUME.md`
- **ÉTAPE 1 BIS** : `ml/e3_recommandation/ETAPE_1_BIS.md`
- **Architecture globale** : `ml/e3_recommandation/README.md`

---

**🚀 Bon courage pour l'implémentation !**
