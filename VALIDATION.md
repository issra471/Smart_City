# ✅ VALIDATION - ÉTAPE 1

## Vérifications complètes

### 1. Vérifier la structure des répertoires

```bash
# Doit afficher la structure
ls -la ml/e3_recommandation/
ls -la smartcity/ia_evenements/
ls -la smartcity/ia_evenements/management/commands/
```

### 2. Vérifier les fichiers créés

```bash
# Dossiers
test -d ml/e3_recommandation && echo "✓ ml/e3_recommandation existe"
test -d ml/e3_recommandation/data && echo "✓ ml/e3_recommandation/data existe"
test -d smartcity/ia_evenements && echo "✓ ia_evenements existe"

# Fichiers
test -f smartcity/requirements-ml.txt && echo "✓ requirements-ml.txt existe"
test -f ml/e3_recommandation/README.md && echo "✓ README.md existe"
test -f smartcity/ia_evenements/apps.py && echo "✓ apps.py existe"
test -f smartcity/ia_evenements/management/commands/export_interactions.py && echo "✓ export_interactions.py existe"
test -f smartcity/ia_evenements/management/commands/analyser_dataset.py && echo "✓ analyser_dataset.py existe"
test -f smartcity/ia_evenements/management/commands/preparer_catalogue.py && echo "✓ preparer_catalogue.py existe"
test -f smartcity/ia_evenements/management/commands/generer_synthetique.py && echo "✓ generer_synthetique.py existe"
```

### 3. Vérifier INSTALLED_APPS

```bash
grep -n "ia_evenements" smartcity/config/settings.py
# Doit afficher la ligne avec "ia_evenements"
```

### 4. Vérifier .gitignore

```bash
grep -c "reco_model.pt" smartcity/.gitignore && echo "✓ reco_model.pt dans .gitignore"
grep -c ".ipynb_checkpoints" smartcity/.gitignore && echo "✓ .ipynb_checkpoints dans .gitignore"
```

### 5. Vérifier les imports Django

```bash
cd smartcity/
python -c "from ia_evenements.apps import IaEvenementsConfig; print('✓ ia_evenements importable')"
```

### 6. Vérifier que les commandes Django sont enregistrées

```bash
cd smartcity/
python manage.py help | grep -E "analyser_dataset|export_interactions|preparer_catalogue|generer_synthetique"
# Doit afficher les 4 commandes
```

### 7. Tester la commande analyser_dataset

```bash
cd smartcity/
python manage.py analyser_dataset
```

**Résultat attendu** :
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

### 8. Tester la commande preparer_catalogue

```bash
cd smartcity/
python manage.py preparer_catalogue
```

**Résultat attendu** :
```
✓ 20 événements nettoyés

Distribution des catégories :
  - Écologie: 4
  - Culture: 3
  - Sport & Nature: 3
  ...

✓ Catalogue préparé : ml/e3_recommandation/data/evenements_catalogue.csv
```

**Vérifier que le fichier a été créé** :
```bash
test -f ml/e3_recommandation/data/evenements_catalogue.csv && echo "✓ evenements_catalogue.csv créé"
```

### 9. Tester la commande generer_synthetique

```bash
cd smartcity/
python manage.py generer_synthetique
```

**Résultat attendu** :
```
✓ 20 événements chargés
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

**Vérifier que les fichiers ont été créés** :
```bash
test -f ml/e3_recommandation/data/interactions_synthetiques.csv && echo "✓ interactions_synthetiques.csv créé"
test -f ml/e3_recommandation/data/utilisateurs_synthetiques.csv && echo "✓ utilisateurs_synthetiques.csv créé"
```

### 10. Vérifier le contenu des CSV

```bash
# Première ligne du catalogue
head -n 2 ml/e3_recommandation/data/evenements_catalogue.csv
# Doit afficher : event_id,categorie,titre,description

# Nombre de lignes
wc -l ml/e3_recommandation/data/interactions_synthetiques.csv
# Doit afficher ~4502 (4500 interactions + header + blank lines)
```

---

## Checklist de validation complète

- [ ] **Structure des répertoires** : Tous les dossiers existent
- [ ] **Fichiers créés** : Tous les 15+ fichiers existent
- [ ] **INSTALLED_APPS** : "ia_evenements" présent dans settings.py
- [ ] **.gitignore** : Entrées ML ajoutées
- [ ] **Imports Django** : ia_evenements importable
- [ ] **Commandes enregistrées** : Les 4 commandes visibles dans `manage.py help`
- [ ] **analyser_dataset** : S'exécute sans erreur
- [ ] **preparer_catalogue** : S'exécute et crée evenements_catalogue.csv
- [ ] **generer_synthetique** : S'exécute et crée les 2 CSV synthétiques
- [ ] **Contenu CSV** : Les fichiers CSV contiennent les bonnes données
- [ ] **Documentation** : Tous les fichiers .md existent
- [ ] **Modèles Django** : Aucune modification à evenements/models.py

---

## 🎯 Si tout est ✅

**L'ÉTAPE 1 est complètement validée !**

Passe à l'**ÉTAPE 1 BIS** pour préparer les datasets :

```bash
cd smartcity/

# 1. Analyser
python manage.py analyser_dataset

# 2. Préparer
python manage.py preparer_catalogue

# 3. Générer
python manage.py generer_synthetique

# 4. (Optionnel) Exporter
python manage.py export_interactions --statut published
```

---

## 🔧 Dépannage

### Erreur : "No module named 'ia_evenements'"
```bash
# Vérifier que INSTALLED_APPS contient "ia_evenements"
grep ia_evenements smartcity/config/settings.py
```

### Erreur : "Command 'analyser_dataset' not found"
```bash
# Vérifier que les fichiers commands existent
ls -la smartcity/ia_evenements/management/commands/
```

### Erreur : "FileNotFoundError: lagenda-de-haute-garonne-environnement.csv"
```bash
# Vérifier le fichier existe
test -f ml/e3_recommandation/data/haute_garonne/lagenda-de-haute-garonne-environnement.csv
```

### Erreur d'encodage CSV
```bash
# Les scripts détectent automatiquement l'encodage
# Si ça échoue, vérifier l'encoding du fichier source
file ml/e3_recommandation/data/haute_garonne/lagenda-de-haute-garonne-environnement.csv
```

---

## 📊 Résultat final attendu

Après validation complète, le projet doit avoir :

```
✅ Infrastructure ML complètement configurée
✅ 4 commandes Django utiles et testées
✅ 3 fichiers CSV générés (catalog + synthetic data)
✅ Documentation complète et claire
✅ Dépendances PyTorch/Pandas installables
✅ Aucun fichier existant modifié (sauf config/settings.py)
```

**État** : PRÊT POUR ÉTAPE 1 BIS ✅

---

**Date de validation** : À faire après l'exécution des commandes
