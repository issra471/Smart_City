# ÉTAPE 1 : Construction de l'Infrastructure ✅ COMPLÉTÉE

## 🎯 Objectif
Mettre en place l'infrastructure complète pour le modèle de recommandation d'événements avec PyTorch.

---

## ✅ 1. Arborescence ml/e3_recommandation/

```
ml/e3_recommandation/
├── data/
│   ├── .gitkeep
│   └── haute_garonne/
│       └── lagenda-de-haute-garonne-environnement.csv  (sample data)
├── README.md                          (Documentation)
├── ETAPE_1_BIS.md                     (Workflow datasets)
├── ETAPE_1_RESUME.md                  (ce fichier)
├── preparer_catalogue.py              (Standalone script)
├── generer_synthetique.py             (Standalone script)
└── [À faire : e3_entrainement.ipynb]  (Entraînement - ÉTAPE 2)
```

✅ **Créé avec succès**

---

## ✅ 2. requirements-ml.txt

**Localisation** : `smartcity/requirements-ml.txt`

Dépendances ML :
- `torch==2.1.0` - Réseau de neurones
- `numpy==1.24.3` - Calculs matriciels
- `pandas==2.0.3` - Manipulation de données
- `scikit-learn==1.3.0` - Métriques d'évaluation
- `matplotlib==3.7.2` - Visualisations
- `jupyter==1.0.0` - Notebooks
- `ipykernel==6.25.0` - Support Jupyter

**Installation** :
```bash
pip install -r requirements-ml.txt
```

✅ **Créé avec succès**

---

## ✅ 3. Mise à jour de .gitignore

**Localisation** : `smartcity/.gitignore`

Ajouts :
```ignore
# ML - Modèles PyTorch
reco_model.pt
*.pt
lora_materiel/

# ML - Données (garder .gitkeep)
ml/e3_recommandation/data/**/*.csv

# Jupyter
.ipynb_checkpoints/
```

✅ **Mise à jour complétée**

---

## ✅ 4. App ia_evenements minimale

**Localisation** : `smartcity/ia_evenements/`

Structure :
```
ia_evenements/
├── __init__.py
├── apps.py                              (Config de l'app)
└── management/commands/
    ├── __init__.py
    ├── export_interactions.py           (Export base de données)
    ├── analyser_dataset.py              (Analyse CSV)
    ├── preparer_catalogue.py            (Nettoyage/catégorisation)
    └── generer_synthetique.py           (Données synthétiques)
```

**Enregistrement** : Ajoutée à `INSTALLED_APPS` dans `config/settings.py`

✅ **Créée avec succès**

---

## ✅ 5. Commande export_interactions.py

**Localisation** : `smartcity/ia_evenements/management/commands/export_interactions.py`

**Fonction** : Exporte les interactions (participations + favoris) depuis la base Django.

**Sortie** :
- `ml/e3_recommandation/data/interactions_reelles.csv`
  - Colonnes : `user_id, event_id, poids, source`
  - Poids : participation=1.0, favori=0.5, les deux=1.0
  
- `ml/e3_recommandation/data/evenements_reels.csv`
  - Colonnes : `event_id, categorie, titre`

**Usage** :
```bash
cd smartcity/
python manage.py export_interactions --statut published
```

**Vérification effectuée** :
- ✅ Import réels depuis `evenements/models.py`
- ✅ Champs utilisés : `Evenement.participants`, `Evenement.statut_moderation`, `FavoriEvenement`
- ✅ Catégories : modèle utilise `CharField` avec choices (culture, sport, nature, marche, atelier, autre)
- ✅ Aucune modification du modèle n'a été faite

✅ **Créée avec succès**

---

## 🔄 ÉTAPE 1 BIS : Datasets (À faire ensuite)

Trois commandes Django pour préparer les données :

### 1️⃣ analyser_dataset.py
Analyse le CSV Haute-Garonne brut.

```bash
python manage.py analyser_dataset
```

**Sortie** :
- Colonnes du CSV
- 5 lignes d'exemple
- Nombre total de lignes
- Séparateur et encodage détectés

### 2️⃣ preparer_catalogue.py
Prépare le catalogue d'événements (nettoyage + catégorisation).

```bash
python manage.py preparer_catalogue
```

**Nettoyage** :
- Suppression des doublons (titre)
- Suppression des titres vides

**Catégorisation** : 8 catégories
1. **Écologie** - environnement, déchets, biodiversité...
2. **Famille** - enfants, baignade, pique-nique...
3. **Culture** - musique, spectacle, festival...
4. **Sport & Nature** - vélo, randonnée, trail...
5. **Gastronomie** - marché, cuisine, bio...
6. **Sensibilisation** - atelier, conférence, diy...
7. **Patrimoine** - visite, patrimoine, histoire...
8. **Loisirs** - fêtes, animations (par défaut)

**Sortie** : `data/evenements_catalogue.csv`

### 3️⃣ generer_synthetique.py
Génère 300 utilisateurs avec profils variés (8-20 interactions chacun).

```bash
python manage.py generer_synthetique
```

**Profils** : sportif, écolo, culturel, famille, curieux

**Répartition interactions** : 60% participations / 40% favoris

**SEED** : 42 (reproductibilité avec random, numpy, torch)

**Sortie** :
- `data/interactions_synthetiques.csv` (entraînement)
- `data/utilisateurs_synthetiques.csv` (analyse)

📖 **Détails complets** : Voir `ETAPE_1_BIS.md`

---

## 📋 Résumé des fichiers créés

| Fichier | Type | Localisation | Statut |
|---------|------|--------------|--------|
| README.md | Documentation | `ml/e3_recommandation/` | ✅ |
| ETAPE_1_BIS.md | Documentation | `ml/e3_recommandation/` | ✅ |
| requirements-ml.txt | Dépendances | `smartcity/` | ✅ |
| .gitignore (mis à jour) | Config | `smartcity/` | ✅ |
| apps.py | Python | `smartcity/ia_evenements/` | ✅ |
| __init__.py | Python | `smartcity/ia_evenements/` | ✅ |
| export_interactions.py | Commande Django | `smartcity/ia_evenements/management/commands/` | ✅ |
| analyser_dataset.py | Commande Django | `smartcity/ia_evenements/management/commands/` | ✅ |
| preparer_catalogue.py | Commande Django | `smartcity/ia_evenements/management/commands/` | ✅ |
| generer_synthetique.py | Commande Django | `smartcity/ia_evenements/management/commands/` | ✅ |
| preparer_catalogue.py | Script standalone | `ml/e3_recommandation/` | ✅ |
| generer_synthetique.py | Script standalone | `ml/e3_recommandation/` | ✅ |

---

## 🚀 Prochaines étapes

**ÉTAPE 1 BIS** (Datasets - À faire après) :
1. Analyser le CSV Haute-Garonne
2. Préparer le catalogue d'événements
3. Générer les données synthétiques

**ÉTAPE 2** (Entraînement - Après ÉTAPE 1 BIS) :
1. Créer `ml/e3_recommandation/e3_entrainement.ipynb`
2. Charger interactions réelles + synthétiques
3. Entraîner le modèle de factorisation matricielle
4. Évaluer Recall@5 et NDCG@5
5. Comparer avec baselines
6. Sauvegarder `reco_model.pt`

---

## 📝 Notes

- ✅ **Aucun fichier existant modifié** (sauf `config/settings.py` pour `INSTALLED_APPS`)
- ✅ **Aucun modèle Django modifié**
- ✅ **Code commenté en français** pour rapport étudiant
- ✅ **SEED=42 partout** pour reproductibilité
- ✅ **Licence Ouverte 2.0** pour le dataset Haute-Garonne
- ✅ **Standalone scripts** (peuvent être exécutés en dehors de Django si nécessaire)

---

**ÉTAPE 1 COMPLÉTÉE ✅**

Passe à l'ÉTAPE 1 BIS quand tu es prêt.
