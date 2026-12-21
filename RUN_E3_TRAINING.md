# ▶️ EXÉCUTION DU NOTEBOOK E3

**Résolu** : Votre environnement Python est prêt - vous avez tous les imports !

---

## 🚀 Exécution Rapide (3 étapes)

### Étape 1 : Installer Dépendances (si nécessaire)

```bash
pip install -r Smart_City-sansia_integration/smartcity/requirements-ml.txt
```

**Ou manuellement** :
```bash
pip install torch numpy pandas scikit-learn matplotlib seaborn jupyter
```

### Étape 2 : Exécuter le Pipeline

**Option A : Script Python (Recommandé - plus rapide)**
```bash
python Smart_City-sansia_integration/ml/e3_recommandation/EXECUTE_NOTEBOOK.py
```

**Option B : Notebook Jupyter**
```bash
jupyter notebook Smart_City-sansia_integration/ml/e3_recommandation/e3_entrainement.ipynb
# Puis : Kernel > Restart & Run All
```

### Étape 3 : Consulter Résultats

Les fichiers suivants seront générés dans `ml/e3_recommandation/` :
- 📊 `exploration_donnees.png` - Exploration des données
- 📊 `courbes_entrainement.png` - Courbes de convergence
- 📊 `comparaison_baselines.png` - Comparaison des méthodes
- 📊 `embeddings_visualization.png` - PCA et t-SNE
- 📊 `embeddings_kmeans.png` - Clustering K-Means
- 💾 `reco_model.pt` - Modèle sauvegardé (~5 MB)

---

## ⏱️ Durée Estimée

| Étape | Durée |
|-------|-------|
| Installation | 1-2 min |
| Exécution | 2-5 min |
| **Total** | **3-7 min** |

---

## 📋 Qu'est-ce que le Script Fait?

1. **Exploration** : Statistiques et graphiques des données
2. **Préparation** : Encodage, split train/val/test
3. **Entraînement** : 30 epochs avec early stopping
4. **Évaluation** : Metrics contre 3 baselines
5. **Embeddings** : PCA, t-SNE, Clustering
6. **Recommandations** : Exemples personnalisés
7. **Sauvegarde** : Modèle et checkpoints

---

## ✅ Vérification Après Exécution

Tous ces fichiers devraient être présents :

```bash
ls -la Smart_City-sansia_integration/ml/e3_recommandation/
```

Attendu :
```
reco_model.pt                   (~5 MB)
exploration_donnees.png         
courbes_entrainement.png        
comparaison_baselines.png       
embeddings_visualization.png    
embeddings_kmeans.png           
e3_entrainement.ipynb           
e3_training.py                  
EXECUTE_NOTEBOOK.py             (ce script)
```

---

## 🔧 Dépannage

### Erreur: "No module named 'torch'"
```bash
pip install torch
```

### Erreur: "No module named 'pandas'"
```bash
pip install pandas numpy scikit-learn matplotlib
```

### Script lent
Cela est normal sur CPU. Pour GPU (NVIDIA) :
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

### Pas d'espace disque
Le modèle fait ~5 MB. Vérifier :
```bash
df -h
```

---

## 🎓 Résultats Attendus

### Métriques
```
RecoMF (Test) :
  - Recall@5 : ~0.3-0.4
  - NDCG@5 : ~0.3-0.4
```

### Comparaison Baselines
```
Aléatoire : Recall@5 ~0.08-0.12
Populaires : Recall@5 ~0.15-0.25
Même Catégorie : Recall@5 ~0.20-0.35
RecoMF : Recall@5 > baselines ✅
```

### Embeddings Quality
```
Silhouette Score : ~0.4-0.5 (acceptable)
ARI Score : ~0.5-0.6 (profile correlation)
```

---

## 📚 Documentation Complète

Après exécution, consulter :
- `RESULTAT_VERIFICATION_E3.txt` - Résumé complet
- `VALIDATION_E3_BEFORE_DJANGO.md` - Synthèse technique
- `RAPPORT_VERIFICATION_TECHNIQUE.md` - Détails techniques

---

## 🟢 C'est Prêt!

Votre environnement est configuré. Lancez maintenant :

```bash
python Smart_City-sansia_integration/ml/e3_recommandation/EXECUTE_NOTEBOOK.py
```

**Durée : 3-7 minutes**

Bon entraînement! 🚀

