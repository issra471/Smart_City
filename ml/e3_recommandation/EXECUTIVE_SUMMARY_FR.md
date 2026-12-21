# Executive Summary - E3 Recommandation d'Événements

## 🎯 Objectif
Construire un système de recommandation d'événements personnalisé basé sur une **factorisation matricielle PyTorch** entraîné sur les interactions utilisateurs (participations + favoris).

## 🏗️ Architecture

### Infrastructure (ÉTAPE 1) ✅ COMPLÉTÉE
- **App Django** : `ia_evenements` avec 4 commandes d'export et préparation de données
- **Dépendances ML** : PyTorch, NumPy, Pandas, Scikit-learn, Matplotlib, Jupyter
- **Arborescence** : `ml/e3_recommandation/` avec sous-dossier `data/`

### Datasets (ÉTAPE 1 BIS - À faire)

#### Source de données
1. **Dataset réel** : Agenda open data Haute-Garonne Environnement (20 événements sample)
   - Format : CSV (title, description, theme, tags)
   - Licence : Ouverte 2.0

2. **Dataset synthétique** : 300 utilisateurs avec profils variés
   - Sportif (60) : 60% Sport & Nature
   - Écolo (60) : 50% Écologie
   - Culturel (60) : 60% Culture
   - Famille (60) : 50% Famille
   - Curieux (60) : Distribution uniforme

   **Interactions** : 8-20 par utilisateur, 60% participations (poids=1.0) / 40% favoris (poids=0.5)

#### Préparation des données
1. **Nettoyage du catalogue** : Suppression doublons, titres vides
2. **Catégorisation** : 8 catégories (Écologie, Famille, Culture, Sport & Nature, Gastronomie, Sensibilisation, Patrimoine, Loisirs)
3. **Génération synthétique** : 4500 interactions pour l'entraînement

### Modèle (ÉTAPE 2 - À faire)

#### Factorisation Matricielle
- **Embeddings utilisateur** : dimension 32
- **Embeddings événement** : dimension 32
- **Embeddings catégorie** : dimension 16
- **Fusion** : MLP simple (concatenation + dense layers)

#### Entraînement
- **Loss** : MSE
- **Optimiseur** : Adam
- **Métriques** : Recall@5, NDCG@5

#### Baselines de comparaison
1. Aléatoire
2. Événements populaires
3. Même catégorie

---

## 📊 Données

### Interactions
```
user_id | event_id | poids | source
--------|----------|-------|--------
1       | 5        | 1.0   | participation
2       | 7        | 0.5   | favori
...
```

**Poids** :
- Participation seule = 1.0
- Favori seul = 0.5
- Participation + Favori = 1.0

### Événements
```
event_id | categorie | titre | description
---------|-----------|-------|-------------
1        | Écologie  | Nettoyage berges | ...
2        | Culture   | Festival musique | ...
...
```

---

## 🔄 Workflow

```
1. ÉTAPE 1 : Infrastructure ✅
   ├─ App Django créée
   ├─ Commandes d'export/préparation
   └─ Documentation complète

2. ÉTAPE 1 BIS : Datasets (À faire)
   ├─ Analyser le CSV Haute-Garonne
   ├─ Préparer le catalogue (nettoyage + catégorisation)
   └─ Générer les données synthétiques

3. ÉTAPE 2 : Entraînement (À faire)
   ├─ Créer le notebook e3_entrainement.ipynb
   ├─ Charger les interactions
   ├─ Entraîner le modèle PyTorch
   ├─ Évaluer Recall@5 et NDCG@5
   ├─ Comparer avec baselines
   └─ Sauvegarder reco_model.pt

4. ÉTAPE 3 : Endpoints API (À faire)
   ├─ Créer les vues recommandation
   ├─ Intégrer le modèle sauvegardé
   └─ API endpoint pour recommandations personnalisées
```

---

## 🔐 Garanties de reproductibilité

- **SEED = 42** : random, numpy, torch (tous les aléas)
- **Versions pinned** : torch==2.1.0, numpy==1.24.3, etc.
- **Données publiques** : Dataset Haute-Garonne (open data)

---

## 📈 Métriques de succès

**Recall@5** : Pourcentage d'événements pertinents dans les 5 premiers résultats
**NDCG@5** : Évaluation avec ranking pondéré (top results = plus importants)

**Comparaison** : Le modèle doit surpasser les baselines simples.

---

## 💾 Outputs

**Fichiers générés** :
- `evenements_catalogue.csv` (20 events nettoyés)
- `interactions_synthetiques.csv` (4500 interactions)
- `utilisateurs_synthetiques.csv` (300 users + profils)
- `reco_model.pt` (poids du modèle - ÉTAPE 2)

---

## 👥 Profils d'utilisateurs synthétiques

Chaque profil a des préférences thématiques différentes :
- **Sportif** : Préfère Sport & Nature
- **Écolo** : Préfère Écologie
- **Culturel** : Préfère Culture
- **Famille** : Préfère Famille
- **Curieux** : Pas de préférence (exploratoire)

Cette diversité simule un comportement réaliste.

---

## 🎓 Rapport d'étudiant

Ce projet :
- ✅ Utilise Django (backend existant)
- ✅ Intègre PyTorch (deep learning)
- ✅ Implémente un workflow ML complet
- ✅ Utilise des données open data réelles
- ✅ Est reproductible (SEED=42, versions pinned)
- ✅ Est documenté en français
- ✅ Respecte les bonnes pratiques de ML (train/test split ÉTAPE 2)

**Complexité** : Moyenne (factorisation matricielle simple mais efficace)
**Temps** : ÉTAPE 1 ✅ 30 min, ÉTAPE 1 BIS ⏱️ 15 min, ÉTAPE 2 ⏱️ 2h, ÉTAPE 3 ⏱️ 1h

---

**Version** : 1.0
**Date** : 18 décembre 2026
**État** : ÉTAPE 1 ✅ complète, prêt pour ÉTAPE 1 BIS
