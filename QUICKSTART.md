# ⚡ QUICKSTART - E3 Recommandation

## Lancer en 3 étapes

### 1️⃣ Installer les dépendances
```bash
cd smartcity/
pip install -r requirements-ml.txt
```

### 2️⃣ Préparer les données (ÉTAPE 1 BIS)
```bash
# Analyser le CSV
python manage.py analyser_dataset

# Préparer le catalogue
python manage.py preparer_catalogue

# Générer les données synthétiques
python manage.py generer_synthetique

# (Optionnel) Exporter les données réelles
python manage.py export_interactions --statut published
```

### 3️⃣ Vérifier que les fichiers ont été créés
```bash
# Doit afficher :
# - evenements_catalogue.csv
# - interactions_synthetiques.csv
# - utilisateurs_synthetiques.csv
# - interactions_reelles.csv (si export_interactions exécutée)
ls -la ml/e3_recommandation/data/
```

## Fichiers créés

```
✅ ml/e3_recommandation/
   ├── data/
   │   ├── evenements_catalogue.csv (20 events, catégorisés)
   │   ├── interactions_synthetiques.csv (4500 interactions, 300 users)
   │   ├── utilisateurs_synthetiques.csv (300 users + profils)
   │   └── interactions_reelles.csv (optionnel)
   ├── README.md
   ├── ETAPE_1_RESUME.md
   ├── ETAPE_1_BIS.md
   ├── preparer_catalogue.py
   └── generer_synthetique.py

✅ smartcity/ia_evenements/
   ├── apps.py
   ├── __init__.py
   └── management/commands/
       ├── export_interactions.py
       ├── analyser_dataset.py
       ├── preparer_catalogue.py
       └── generer_synthetique.py

✅ smartcity/
   ├── requirements-ml.txt (nouveau)
   ├── .gitignore (mis à jour)
   └── config/settings.py (INSTALLED_APPS mis à jour)
```

## Résultat attendu après ÉTAPE 1 BIS

```
✓ 20 événements nettoyés et catégorisés
✓ 4500 interactions synthétiques générées
✓ 300 utilisateurs synthétiques créés

Statistiques :
  - Interactions moyennes/user : 15.0
  - Participations : 2700 (60%)
  - Favoris : 1800 (40%)
  - Profils : sportif, écolo, culturel, famille, curieux
```

## Prochaine étape

📖 **ÉTAPE 2** (après ÉTAPE 1 BIS) :
- Créer `ml/e3_recommandation/e3_entrainement.ipynb`
- Entraîner le modèle de factorisation matricielle
- Évaluer Recall@5 et NDCG@5
- Comparer avec baselines

## Documentation complète

- `GUIDE_EXECUTION.md` - Toutes les commandes
- `ml/e3_recommandation/ETAPE_1_BIS.md` - Workflow complet
- `ETAPE_1_COMPLETE.txt` - Checklist détaillée
