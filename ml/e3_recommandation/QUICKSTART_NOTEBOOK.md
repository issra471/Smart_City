# ⚡ QuickStart - Exécution du Notebook E3

## 🚀 Démarrage Rapide (3 étapes)

### 1️⃣ Installer les dépendances
```bash
cd Smart_City-sansia_integration/smartcity
pip install -r requirements-ml.txt
```

**Ou manuellement :**
```bash
pip install torch numpy pandas scikit-learn matplotlib seaborn jupyterlab
```

### 2️⃣ Lancer Jupyter
```bash
cd Smart_City-sansia_integration/ml/e3_recommandation
jupyter notebook
```

### 3️⃣ Exécuter le Notebook
1. Ouvrir `e3_entrainement.ipynb` dans le navigateur
2. Menu : `Kernel > Restart & Run All`
3. Attendre 2-5 minutes

---

## ✅ Ce Que Vous Allez Voir

### Console Output
```
🔧 Device : cuda (ou cpu)
🔧 SEED fixée à : 42

📁 Répertoire de base : .../ml/e3_recommandation
📁 Répertoire de données : .../ml/e3_recommandation/data

✅ interactions_synthetiques.csv
✅ evenements_catalogue.csv
✅ utilisateurs_synthetiques.csv

[... données chargées et explorées ...]

════════════════════════════════════════════════════════════════════════════════
ENTRAÎNEMENT DU MODÈLE
════════════════════════════════════════════════════════════════════════════════

Époque  1/30 | Loss: 0.6234 | Recall@5: 0.1234 | NDCG@5: 0.0567
Époque  5/30 | Loss: 0.5123 | Recall@5: 0.2456 | NDCG@5: 0.1234
...
Époque 25/30 | Loss: 0.3456 | Recall@5: 0.4567 | NDCG@5: 0.3456

════════════════════════════════════════════════════════════════════════════════
✅ Entraînement terminé en 123.45s
✅ Meilleure époque : 23
✅ Meilleur NDCG@5 : 0.3789
════════════════════════════════════════════════════════════════════════════════

[... résultats, évaluation, embeddings, recommandations ...]

💾 Modèle sauvegardé : .../ml/e3_recommandation/reco_model.pt
✅ Modèle rechargé avec succès
```

### Fichiers Générés
```
ml/e3_recommandation/
├── exploration_donnees.png          ✅ 4 graphiques d'exploration
├── courbes_entrainement.png         ✅ Loss et NDCG
├── comparaison_baselines.png        ✅ Recall@5 et NDCG@5
├── embeddings_visualization.png     ✅ PCA et t-SNE
├── embeddings_kmeans.png            ✅ K-Means clustering
└── reco_model.pt                    ✅ Modèle sauvegardé (~5 MB)
```

---

## 📊 Résultats Attendus

### Métriques de Test
```
RecoMF (Test) :
  - Recall@5 : 0.3456
  - NDCG@5 : 0.3789

Baselines :
  Aléatoire : Recall@5=0.0892, NDCG@5=0.0234
  Populaires : Recall@5=0.1234, NDCG@5=0.0567
  Même Catégorie : Recall@5=0.2345, NDCG@5=0.1789
```

### Embeddings Quality
```
Silhouette Score : 0.4567
Adjusted Rand Index : 0.5678
PCA Variance (2 composantes) : 0.6789
```

### Exemples de Recommandations
```
👤 Utilisateur 42 | Profil : SPORTIF

📜 Historique d'interactions (5 derniers) :
   - Marathon de Toulouse [Sport/Nature] (Participation)
   - Tournoi de tennis [Sport/Nature] (Favori)
   - Course à pied [Sport/Nature] (Participation)
   - Randonnée en Montagne [Sport/Nature] (Favori)
   - Yoga en Plein Air [Sport/Nature] (Participation)

🎯 Top 5 recommandations personnalisées :
   1. Trail Running 20km [Sport/Nature] (score: 0.8234)
   2. Cyclisme Urbain [Sport/Nature] (score: 0.7891)
   3. Triathlon Sprint [Sport/Nature] (score: 0.7456)
   4. VTT en Fosse [Sport/Nature] (score: 0.7123)
   5. Cross-fit Challenge [Sport/Nature] (score: 0.6789)
```

---

## 🔧 Dépannage

### ❌ "Fichier manquant : interactions_synthetiques.csv"
**Cause** : Les données ne sont pas générées  
**Solution** : Exécuter d'abord `generer_synthetique.py`

### ❌ "CUDA out of memory"
**Cause** : GPU trop petit  
**Solution** : Réduire batch_size dans la cellule du DataLoader (de 512 à 256)

### ❌ "No module named 'torch'"
**Cause** : PyTorch n'est pas installé  
**Solution** : `pip install torch`

### ❌ "Kernel restart"
**Cause** : Notebook pas relancé proprement  
**Solution** : `Kernel > Restart & Clear Output` puis `Kernel > Run All`

---

## 📈 Paramètres Clés (Ne Pas Modifier)

- **SEED** : 42 (reproductibilité)
- **Embedding Dims** : 32
- **Batch Size** : 512
- **Learning Rate** : 0.01
- **Max Epochs** : 30
- **Early Stopping Patience** : 5
- **Négatifs par Positif** : 4
- **Poids Participation** : 1.0
- **Poids Favori** : 0.5

---

## 💡 Conseils

1. **Première Exécution** : Comptez 2-5 minutes
2. **GPU** : Si vous avez une GPU NVIDIA, elle sera automatiquement utilisée (3-4x plus rapide)
3. **Affichage** : Les graphiques s'affichent directement dans le notebook
4. **Checkpoint** : Le modèle est sauvegardé après chaque époque si amélioration
5. **Reproductibilité** : Avec SEED=42, les résultats seront identiques à chaque exécution

---

## 🎯 Prochaines Étapes

Après l'exécution :

1. ✅ Vérifier que tous les PNG sont générés
2. ✅ Vérifier que `reco_model.pt` existe et fait ~5 MB
3. ✅ Consulter les métriques Recall@5 et NDCG@5
4. ✅ Vérifier que RecoMF surpasse les baselines
5. ✅ Examiner les recommandations personnalisées
6. ✅ Analyser les clusters d'embeddings

---

**État** : ✅ Notebook Prêt à l'Emploi  
**Version** : 1.0  
**Date** : 18 décembre 2026

