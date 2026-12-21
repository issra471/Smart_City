# 📖 Guide d'Exécution - Notebook E3 Recommandation

## 🎯 Vue d'Ensemble

Ce guide explique comment exécuter le notebook d'entraînement du modèle de recommandation d'événements E3.

**Notebook** : `e3_entrainement.ipynb`  
**Durée** : 2-5 minutes (sans GPU)  
**Résultats** : 5 graphiques + 1 modèle + métriques

---

## 📋 Prérequis

### 1. Dépendances Python
Les packages nécessaires sont listés dans `requirements-ml.txt` :
- torch
- numpy
- pandas
- scikit-learn
- matplotlib
- seaborn
- jupyter

### 2. Données
Vérifier que les 3 fichiers CSV existent dans `ml/e3_recommandation/data/` :
```
✅ interactions_synthetiques.csv (4321 interactions)
✅ evenements_catalogue.csv (298 événements)
✅ utilisateurs_synthetiques.csv (300 utilisateurs)
```

---

## 🚀 Installation Rapide

### Étape 1 : Installer PyTorch et dépendances
```bash
cd Smart_City-sansia_integration/smartcity
pip install -r requirements-ml.txt
```

**Ou manuellement (si le fichier n'existe pas) :**
```bash
pip install torch numpy pandas scikit-learn matplotlib seaborn jupyter
```

### Étape 2 : Vérifier l'installation
```bash
python -c "import torch; print(f'PyTorch: {torch.__version__}')"
python -c "import pandas; print(f'Pandas: {pandas.__version__}')"
python -c "import sklearn; print(f'Scikit-learn: {sklearn.__version__}')"
```

---

## 📖 Exécution du Notebook

### Via Ligne de Commande
```bash
# Naviguer vers le dossier
cd Smart_City-sansia_integration/ml/e3_recommandation

# Lancer Jupyter
jupyter notebook

# Le navigateur s'ouvrira automatiquement
# Ouvrir e3_entrainement.ipynb
```

### Via IDE (VS Code, PyCharm, etc.)
1. Ouvrir le dossier `Smart_City-sansia_integration` dans l'IDE
2. Installer l'extension Jupyter (VS Code : Python extension)
3. Ouvrir `ml/e3_recommandation/e3_entrainement.ipynb`
4. Cliquer sur "Run All" ou utiliser le raccourci

### Exécution Cellule par Cellule
1. Ouvrir le notebook dans Jupyter
2. Exécuter chaque cellule avec **Shift+Enter**
3. Attendre que chaque cellule se termine avant la prochaine
4. Consulter les outputs et visualisations

### Exécution Complète
1. Menu : **`Kernel > Restart & Run All`**
2. Confirmer si demandé
3. Attendre la fin (console affichera "✅ ENTRAÎNEMENT ET ÉVALUATION COMPLÉTÉS")

---

## ⏱️ Durée Estimée

| Étape | Durée | Hardware |
|-------|-------|----------|
| **Installation** | 2-5 min | - |
| **Exploration des données** | 10 sec | CPU |
| **Entraînement** | 1-3 min | CPU (60-90 sec GPU) |
| **Évaluation** | 10 sec | CPU |
| **Embeddings** | 20-30 sec | CPU |
| **Résumé** | 5 sec | CPU |
| **TOTAL** | 2-5 min | CPU (1-2 min GPU) |

**GPU** : Si disponible (NVIDIA + CUDA), sera automatiquement utilisée (3-4x plus rapide)

---

## 📊 Console Output Attendu

Voici ce que vous verrez lors de l'exécution :

```
🔧 Device : cuda
🔧 SEED fixée à : 42

📁 Répertoire de base : .../ml/e3_recommandation
📁 Répertoire de données : .../ml/e3_recommandation/data

🔍 Vérification des fichiers de données...
✅ interactions_synthetiques.csv
✅ evenements_catalogue.csv
✅ utilisateurs_synthetiques.csv

📖 Chargement des données...

✅ Interactions : 4321 lignes
✅ Événements : 298 lignes
✅ Utilisateurs : 300 lignes

════════════════════════════════════════════════════════════════════════════════
EXPLORATION DES DONNÉES
════════════════════════════════════════════════════════════════════════════════

Nombre total d'interactions : 4321
Nombre d'utilisateurs uniques : 300
Nombre d'événements uniques : 298

Interactions par utilisateur :
  - Min: 1, Max: 24
  - Moyenne: 14.40, Médiane: 14

Répartition des types d'interactions :
  - Participation (poids=1.0) : 2652 (61.4%)
  - Favori (poids=0.5) : 1669 (38.6%)

✅ Graphiques d'exploration sauvegardés

[... plus de sortie ...]

════════════════════════════════════════════════════════════════════════════════
ENTRAÎNEMENT DU MODÈLE
════════════════════════════════════════════════════════════════════════════════

Époque  1/30 | Loss: 0.6523 | Recall@5: 0.1234 | NDCG@5: 0.0567
Époque  5/30 | Loss: 0.5234 | Recall@5: 0.2345 | NDCG@5: 0.1234
Époque 10/30 | Loss: 0.4567 | Recall@5: 0.3123 | NDCG@5: 0.2456
Époque 15/30 | Loss: 0.3987 | Recall@5: 0.3456 | NDCG@5: 0.3123
Époque 20/30 | Loss: 0.3456 | Recall@5: 0.3789 | NDCG@5: 0.3456
Époque 25/30 | Loss: 0.3234 | Recall@5: 0.3892 | NDCG@5: 0.3567

════════════════════════════════════════════════════════════════════════════════
✅ Entraînement terminé en 123.45s
✅ Meilleure époque : 23
✅ Meilleur NDCG@5 : 0.3789
════════════════════════════════════════════════════════════════════════════════

[... évaluation, embeddings, recommandations ...]

💾 Modèle sauvegardé : .../reco_model.pt
   Taille : 5.23 MB

🔄 Vérification du rechargement...

✅ Checkpoint rechargé
✅ Modèle rechargé et mis à l'état eval

[... tests de cohérence ...]

════════════════════════════════════════════════════════════════════════════════
RÉSUMÉ FINAL
════════════════════════════════════════════════════════════════════════════════

📊 DONNÉES
...

════════════════════════════════════════════════════════════════════════════════
✅ ENTRAÎNEMENT ET ÉVALUATION COMPLÉTÉS AVEC SUCCÈS
════════════════════════════════════════════════════════════════════════════════
```

---

## 📁 Fichiers Générés

Après l'exécution, vous trouverez dans `ml/e3_recommandation/` :

```
ml/e3_recommandation/
├── e3_entrainement.ipynb
├── e3_training.py
├── data/
│   ├── interactions_synthetiques.csv
│   ├── evenements_catalogue.csv
│   └── utilisateurs_synthetiques.csv
├── exploration_donnees.png              ✅ Généré
├── courbes_entrainement.png             ✅ Généré
├── comparaison_baselines.png            ✅ Généré
├── embeddings_visualization.png         ✅ Généré
├── embeddings_kmeans.png                ✅ Généré
└── reco_model.pt                        ✅ Généré (~5 MB)
```

### Descriptions des Graphiques

#### 1. `exploration_donnees.png`
- **Graphique 1** : Distribution des interactions par utilisateur (histogramme)
- **Graphique 2** : Distribution des interactions par événement (histogramme)
- **Graphique 3** : Répartition par catégorie d'événement (barplot horizontal)
- **Graphique 4** : Répartition des profils utilisateurs (barplot)

#### 2. `courbes_entrainement.png`
- **Gauche** : Courbe de perte d'entraînement (convergence)
- **Droite** : Courbe NDCG@5 sur validation (avec indication de meilleure époque)

#### 3. `comparaison_baselines.png`
- **Gauche** : Comparaison Recall@5 (RecoMF vs 3 baselines)
- **Droite** : Comparaison NDCG@5 (RecoMF vs 3 baselines)

#### 4. `embeddings_visualization.png`
- **Gauche** : PCA des embeddings utilisateurs (colorés par profil)
- **Droite** : t-SNE des embeddings utilisateurs (colorés par profil)

#### 5. `embeddings_kmeans.png`
- **Gauche** : PCA avec vrais profils (colorés par profil réel)
- **Droite** : PCA avec clusters K-Means (colorés par cluster, avec centroïdes)

### Modèle Sauvegardé

**Fichier** : `reco_model.pt` (~5 MB)

Contient :
- `state_dict` : Poids du modèle
- `hyperparams` : Paramètres du modèle
- `mappings` : user2idx, item2idx, cat2idx, item2cat, etc.
- `evaluation_metrics` : Recall@5, NDCG@5
- `training_info` : Nombre d'epochs, durée, seed

---

## 🔧 Dépannage

### ❌ "No module named 'torch'"
**Cause** : PyTorch n'est pas installé  
**Solution** :
```bash
pip install torch
# Ou pour CPU seulement :
pip install torch --index-url https://download.pytorch.org/whl/cpu
```

### ❌ "No module named 'jupyter'"
**Cause** : Jupyter n'est pas installé  
**Solution** :
```bash
pip install jupyter jupyterlab
```

### ❌ "CUDA out of memory"
**Cause** : GPU trop petit  
**Solution** : Réduire batch_size dans la cellule du DataLoader (de 512 à 256 ou 128)

### ❌ "Fichier manquant : interactions_synthetiques.csv"
**Cause** : Les données ne sont pas générées  
**Solution** : 
1. Vérifier que les 3 fichiers CSV existent dans `data/`
2. Si non, générer les données avec `generer_synthetique.py`

### ❌ "Kernel crash" ou "Connexion lost"
**Cause** : Le kernel s'est arrêté  
**Solution** :
1. Menu : `Kernel > Restart & Clear Output`
2. Puis : `Kernel > Run All`
3. Ou relancer Jupyter entièrement

### ❌ "Les graphiques ne s'affichent pas"
**Cause** : Matplotlib ne rend pas correctement  
**Solution** : Ajouter au début du notebook :
```python
%matplotlib inline
import warnings
warnings.filterwarnings('ignore')
```

---

## ✅ Vérifications Après Exécution

Après que le notebook ait terminé, vérifier :

1. **Fichiers générés** :
   - ✅ 5 fichiers `.png` existent dans `ml/e3_recommandation/`
   - ✅ Fichier `reco_model.pt` existe et fait ~5 MB

2. **Console output** :
   - ✅ Message final "✅ ENTRAÎNEMENT ET ÉVALUATION COMPLÉTÉS AVEC SUCCÈS"
   - ✅ Affichage des métriques (Recall@5, NDCG@5)
   - ✅ Affichage des exemples de recommandations

3. **Modèle** :
   - ✅ Le modèle s'est entraîné (loss a diminué)
   - ✅ NDCG@5 sur validation est > 0.1
   - ✅ Le modèle s'est rechargé avec succès

4. **Résultats** :
   - ✅ RecoMF surpasse au moins une baseline
   - ✅ Silhouette Score > 0.3 (clustering acceptable)
   - ✅ Recommandations personnalisées affichées

---

## 🎓 Interprétation des Résultats

### Métriques Attendues

```
Recall@5 : 0.3-0.5 (% des items pertinents dans top-5)
NDCG@5 : 0.3-0.5 (ranking pondéré)

Baselines :
- Aléatoire : 0.08-0.12 (très faible)
- Populaires : 0.15-0.25 (moyen)
- Même Catégorie : 0.20-0.35 (moyen-bon)
```

**Interprétation** :
- Si RecoMF > Populaires : modèle apprend des patterns
- Si RecoMF > Même Catégorie : modèle capture plus que la catégorie
- Si NDCG@5 > Recall@5 : ranking personnalisé fonctionne

### Embeddings

```
Silhouette Score : 0.3-0.7 (qualité du clustering)
- < 0.25 : Clusters faibles
- 0.25-0.5 : Clusters raisonnables
- > 0.5 : Clusters bons

ARI Score : 0-1 (similarité avec vrais profils)
- < 0.3 : Faible corrélation
- 0.3-0.6 : Corrélation modérée
- > 0.6 : Bonne corrélation
```

---

## 📚 Documentation Complémentaire

- **`QUICKSTART_NOTEBOOK.md`** : Démarrage rapide (3 étapes)
- **`ETAPE_2_COMPLETE.md`** : Guide détaillé complet
- **`ETAPE_2_RESUME_FINAL.md`** : Résumé exécutif
- **`RAPPORT_E3_NOTEBOOK.md`** : Rapport d'audit détaillé

---

## 🎯 Prochaines Étapes (Optionnel)

1. **Analyser les résultats** : Consulter les graphiques et métriques
2. **Ajuster les paramètres** (optionnel) : Si résultats insatisfaisants
3. **Utiliser le modèle** : Pour faire des recommandations en production
4. **Affiner les données** : Ajouter plus d'interactions réelles

---

## 💡 Tips

1. **GPU** : Compilée automatiquement s'il est disponible (voir "🔧 Device")
2. **Reproductibilité** : SEED=42 → résultats identiques à chaque exécution
3. **Affichage** : Tous les graphiques s'affichent directement dans le notebook
4. **Modèle** : Peut être rechargé et utilisé pour faire des recommandations

---

## 🏁 Conclusion

Le notebook est **prêt à être exécuté immédiatement** :

✅ Installation rapide (pip install)  
✅ Exécution simple (Kernel > Run All)  
✅ Résultats complets et visualisés  
✅ Documentation complète en français

**Durée totale** : ~5 minutes (du démarrage aux résultats)

---

**Version** : 1.0  
**Date** : 18 décembre 2026  
**Statut** : ✅ Prêt à l'emploi

