# 🚀 START HERE - E3 Recommandation d'Événements

## Qu'est-ce qui a été fait ? (ÉTAPE 1 ✅)

```
✅ Infrastructure ML complète créée
✅ App Django ia_evenements avec 4 commandes utiles
✅ Dataset de démonstration préparé (20 événements)
✅ Documentation complète (5+ fichiers)
✅ Dépendances PyTorch/ML spécifiées
```

---

## Prochaine étape ? (ÉTAPE 1 BIS - 15 min)

```bash
cd smartcity/

# 1. Analyser le dataset Haute-Garonne
python manage.py analyser_dataset

# 2. Préparer le catalogue
python manage.py preparer_catalogue

# 3. Générer les données synthétiques
python manage.py generer_synthetique

# 4. (Optionnel) Exporter les données réelles
python manage.py export_interactions --statut published
```

**Résultat** : 3 CSV avec ~5000 interactions + 300 utilisateurs synthétiques

---

## Documentation

📖 **Lecture rapide (5 min)**
- Ce fichier (START_HERE.md)
- `QUICKSTART.md` - 3 étapes simples
- `EXECUTIVE_SUMMARY_FR.md` - Vue d'ensemble

📖 **Lecture complète (20 min)**
- `GUIDE_EXECUTION.md` - Toutes les commandes
- `ml/e3_recommandation/ETAPE_1_BIS.md` - Workflow complet

📖 **Référence technique**
- `ml/e3_recommandation/README.md` - Architecture
- `ml/e3_recommandation/ETAPE_1_RESUME.md` - Ce qui a été créé
- `ETAPE_1_COMPLETE.txt` - Checklist complète

---

## Structure créée

```
Smart_City-sansia_integration/
├── ml/e3_recommandation/          ← DONNÉES & MODÈLE
│   ├── data/
│   │   └── haute_garonne/lagenda-de...csv
│   ├── README.md
│   ├── ETAPE_1_RESUME.md
│   ├── ETAPE_1_BIS.md
│   ├── preparer_catalogue.py
│   └── generer_synthetique.py
│
└── smartcity/
    ├── ia_evenements/             ← APP DJANGO
    │   └── management/commands/
    │       ├── export_interactions.py
    │       ├── analyser_dataset.py
    │       ├── preparer_catalogue.py
    │       └── generer_synthetique.py
    ├── requirements-ml.txt         ← DÉPENDANCES
    ├── .gitignore (mis à jour)
    └── config/settings.py (INSTALLED_APPS mis à jour)
```

---

## 3 choses à savoir

### 1. SEED = 42 partout
Reproductibilité garantie. Random, NumPy, PyTorch tous utilisent SEED=42.

### 2. Poids des interactions
- **Participation** = 1.0
- **Favori** = 0.5
- **Les deux** = 1.0 (pas d'addition)

### 3. 8 catégories
Écologie • Famille • Culture • Sport & Nature • Gastronomie • Sensibilisation • Patrimoine • Loisirs

---

## ⚡ 2 minutes pour démarrer

```bash
# 1. Installer les dépendances
cd smartcity/
pip install -r requirements-ml.txt

# 2. Lancer les 3 commandes
python manage.py analyser_dataset
python manage.py preparer_catalogue
python manage.py generer_synthetique

# 3. Vérifier les fichiers créés
ls -la ml/e3_recommandation/data/
```

**Résultat attendu** :
```
✓ evenements_catalogue.csv (20 events, catégorisés)
✓ interactions_synthetiques.csv (4500 interactions)
✓ utilisateurs_synthetiques.csv (300 users)
```

---

## Prochaines étapes après ÉTAPE 1 BIS

1. **ÉTAPE 2** : Entraîner le modèle PyTorch
   - Créer `e3_entrainement.ipynb`
   - Évaluer Recall@5 et NDCG@5

2. **ÉTAPE 3** : Créer les endpoints API
   - Vues Django pour recommandations
   - Intégrer le modèle sauvegardé

---

## Questions ?

📖 Lire : `GUIDE_EXECUTION.md` pour toutes les commandes
📖 Lire : `ETAPE_1_COMPLETE.txt` pour la checklist complète
📖 Lire : `VALIDATION.md` pour valider l'installation

---

**État** : ÉTAPE 1 ✅ COMPLÉTÉE

**Prochaine action** : Lancer les commandes ÉTAPE 1 BIS (ci-dessus)
