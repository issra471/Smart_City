# ✅ CHECKLIST ÉTAPE 1

## 1. Arborescence ml/e3_recommandation/

- [x] Dossier `ml/e3_recommandation/` créé
- [x] Dossier `data/` créé avec `.gitkeep`
- [x] Dossier `data/haute_garonne/` créé avec sample CSV
- [x] README.md créé
- [x] ETAPE_1_RESUME.md créé
- [x] ETAPE_1_BIS.md créé
- [x] preparer_catalogue.py créé
- [x] generer_synthetique.py créé

**Vérifier** :
```bash
ls -la ml/e3_recommandation/
# Doit afficher les 8 éléments ci-dessus
```

---

## 2. requirements-ml.txt

- [x] Fichier créé à `smartcity/requirements-ml.txt`
- [x] Contient torch==2.1.0
- [x] Contient numpy==1.24.3
- [x] Contient pandas==2.0.3
- [x] Contient scikit-learn==1.3.0
- [x] Contient matplotlib==3.7.2
- [x] Contient jupyter==1.0.0
- [x] Contient ipykernel==6.25.0

**Vérifier** :
```bash
cat smartcity/requirements-ml.txt
# Doit afficher 7 lignes avec les dépendances
```

---

## 3. .gitignore mis à jour

- [x] Fichier `smartcity/.gitignore` mis à jour
- [x] Contient `reco_model.pt`
- [x] Contient `*.pt`
- [x] Contient `lora_materiel/`
- [x] Contient `ml/e3_recommandation/data/**/*.csv`
- [x] Contient `.ipynb_checkpoints/`

**Vérifier** :
```bash
tail -n 15 smartcity/.gitignore
# Doit afficher les entrées ML
```

---

## 4. App ia_evenements

- [x] Dossier `smartcity/ia_evenements/` créé
- [x] Fichier `__init__.py` créé
- [x] Fichier `apps.py` créé
- [x] Dossier `management/` créé
- [x] Dossier `management/commands/` créé
- [x] Fichier `management/__init__.py` créé
- [x] Fichier `management/commands/__init__.py` créé

**Vérifier** :
```bash
ls -la smartcity/ia_evenements/
ls -la smartcity/ia_evenements/management/commands/
# Doit afficher les fichiers créés
```

---

## 5. Commandes Django

### 5.a export_interactions.py
- [x] Fichier créé à `smartcity/ia_evenements/management/commands/export_interactions.py`
- [x] Contient la classe `Command`
- [x] Exporte vers `ml/e3_recommandation/data/interactions_reelles.csv`
- [x] Exporte vers `ml/e3_recommandation/data/evenements_reels.csv`
- [x] Poids : participation=1.0, favori=0.5, les deux=1.0
- [x] Option `--statut` implémentée

**Vérifier** :
```bash
cd smartcity/
python manage.py export_interactions --help
# Doit afficher la commande et ses options
```

### 5.b analyser_dataset.py
- [x] Fichier créé
- [x] Contient la classe `Command`
- [x] Détecte le séparateur
- [x] Détecte l'encodage
- [x] Affiche les colonnes
- [x] Affiche 5 lignes d'exemple
- [x] Affiche le nombre de lignes

**Vérifier** :
```bash
python manage.py analyser_dataset
# Doit afficher l'analyse du CSV
```

### 5.c preparer_catalogue.py
- [x] Fichier créé
- [x] Contient la classe `Command`
- [x] Nettoie les doublons
- [x] Nettoie les titres vides
- [x] Catégorise en 8 catégories
- [x] Génère `evenements_catalogue.csv`
- [x] THEME_TO_CATEGORY défini

**Vérifier** :
```bash
python manage.py preparer_catalogue
# Doit générer evenements_catalogue.csv
```

### 5.d generer_synthetique.py
- [x] Fichier créé
- [x] Contient la classe `Command`
- [x] Génère 300 utilisateurs
- [x] 5 profils : sportif, écolo, culturel, famille, curieux
- [x] 8-20 interactions par utilisateur
- [x] 60% participations / 40% favoris
- [x] SEED=42 implémenté
- [x] Génère `interactions_synthetiques.csv`
- [x] Génère `utilisateurs_synthetiques.csv`

**Vérifier** :
```bash
python manage.py generer_synthetique
# Doit générer les fichiers CSV
```

---

## 6. Vérification des modèles Django

- [x] Modèle `Evenement.participants` : ManyToMany vérifié
- [x] Modèle `Evenement.statut_moderation` : CharField avec choices vérifié
- [x] Modèle `Evenement.categorie` : CharField avec 6 choices vérifié
- [x] Modèle `FavoriEvenement` : user + evenement vérifié
- [x] Aucune modification effectuée aux modèles

**Vérifier** :
```bash
python manage.py inspectdb evenements
# Affiche la structure des modèles
```

---

## 7. config/settings.py

- [x] `ia_evenements` ajoutée à `INSTALLED_APPS`
- [x] Ajoutée après `marketplace` (fin de la liste)
- [x] Pas d'autre modification

**Vérifier** :
```bash
grep -n "ia_evenements" smartcity/config/settings.py
# Doit trouver la ligne
```

---

## 8. Documentation

- [x] `GUIDE_EXECUTION.md` créé à la racine
- [x] `ml/e3_recommandation/README.md` créé
- [x] `ml/e3_recommandation/ETAPE_1_RESUME.md` créé
- [x] `ml/e3_recommandation/ETAPE_1_BIS.md` créé
- [x] `ETAPE_1_COMPLETE.txt` créé
- [x] `CHECKLIST_ETAPE_1.md` créé (ce fichier)

**Vérifier** :
```bash
# Vérifier que les fichiers existent
ls -la GUIDE_EXECUTION.md
ls -la ml/e3_recommandation/*.md
ls -la ETAPE_1_COMPLETE.txt
```

---

## 9. Standalone Scripts

- [x] `ml/e3_recommandation/preparer_catalogue.py` créé
- [x] `ml/e3_recommandation/generer_synthetique.py` créé
- [x] Scripts autonomes (pas de dépendance Django)
- [x] SEED=42 implémenté

**Vérifier** :
```bash
# Scripts peuvent être exécutés indépendamment
python ml/e3_recommandation/preparer_catalogue.py
python ml/e3_recommandation/generer_synthetique.py
```

---

## 10. Dataset de démonstration

- [x] Fichier `ml/e3_recommandation/data/haute_garonne/lagenda-de-haute-garonne-environnement.csv` créé
- [x] Contient 20 événements de démonstration
- [x] Colonnes : title, description, theme, tags
- [x] Format : CSV UTF-8 avec virgule comme séparateur
- [x] Couvre les 8 catégories

**Vérifier** :
```bash
head -n 5 ml/e3_recommandation/data/haute_garonne/lagenda-de-haute-garonne-environnement.csv
# Doit afficher les en-têtes et 5 événements
```

---

## 🎯 RÉSUMÉ

| Élément | Statut | Fichier |
|---------|--------|--------|
| Arborescence | ✅ | `ml/e3_recommandation/` |
| requirements-ml.txt | ✅ | `smartcity/requirements-ml.txt` |
| .gitignore | ✅ | `smartcity/.gitignore` |
| ia_evenements app | ✅ | `smartcity/ia_evenements/` |
| export_interactions.py | ✅ | `smartcity/ia_evenements/management/commands/` |
| analyser_dataset.py | ✅ | `smartcity/ia_evenements/management/commands/` |
| preparer_catalogue.py | ✅ | `smartcity/ia_evenements/management/commands/` |
| generer_synthetique.py | ✅ | `smartcity/ia_evenements/management/commands/` |
| Modèles vérifiés | ✅ | `smartcity/evenements/models.py` |
| INSTALLED_APPS | ✅ | `smartcity/config/settings.py` |
| Documentation | ✅ | 5 fichiers .md |
| Dataset démo | ✅ | `ml/e3_recommandation/data/haute_garonne/` |

**ÉTAPE 1 COMPLÉTÉE ✅**

---

## 🚀 PROCHAINE ÉTAPE

Exécuter ÉTAPE 1 BIS pour préparer les datasets :

```bash
cd smartcity/

# 1. Analyser le CSV Haute-Garonne
python manage.py analyser_dataset

# 2. Préparer le catalogue
python manage.py preparer_catalogue

# 3. Générer les données synthétiques
python manage.py generer_synthetique

# 4. (Optionnel) Exporter les interactions réelles
python manage.py export_interactions --statut published
```

📖 Workflow complet : `ml/e3_recommandation/ETAPE_1_BIS.md`
