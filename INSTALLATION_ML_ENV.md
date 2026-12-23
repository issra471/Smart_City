# 🛠️ Installation de l'Environnement ML - E3 Recommandation

**Problème** : `ModuleNotFoundError: No module named 'torch'`

**Solution** : Installer les dépendances ML

---

## 🚀 Installation Rapide (3 étapes)

### Étape 1 : Installer pip (si nécessaire)

**Windows** :
```cmd
python --version
pip --version
```

Si pip n'est pas installé, l'installer via :
```cmd
python -m ensurepip --upgrade
```

### Étape 2 : Installer PyTorch et dépendances

#### Option A : Installation Standard (Recommandé pour CPU)

```bash
cd Smart_City-sansia_integration/smartcity
pip install -r requirements-ml.txt
```

#### Option B : Installation avec GPU NVIDIA (Si vous avez une GPU)

```bash
# CUDA 12.1
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

# Puis installer les autres dépendances
pip install numpy pandas scikit-learn matplotlib jupyter seaborn
```

#### Option C : Installation CPU Uniquement (Plus léger)

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch
pip install numpy pandas scikit-learn matplotlib jupyter seaborn
```

### Étape 3 : Vérifier l'Installation

```bash
python -c "import torch; print(f'PyTorch: {torch.__version__}')"
python -c "import pandas; print(f'Pandas: {pandas.__version__}')"
python -c "import numpy; print(f'NumPy: {numpy.__version__}')"
python -c "import sklearn; print(f'Scikit-learn: {sklearn.__version__}')"
```

Vous devriez voir les numéros de version sans erreurs.

---

## 📋 Dépendances Détaillées

| Package | Version | Utilisation |
|---------|---------|------------|
| torch | ≥2.0.0 | Framework ML (modèle RecoMF) |
| numpy | ≥1.24.0 | Calculs matriciels |
| pandas | ≥1.5.0 | Manipulation des données CSV |
| scikit-learn | ≥1.3.0 | Métriques (Silhouette, ARI, PCA, t-SNE, KMeans) |
| matplotlib | ≥3.7.0 | Visualisation des graphiques |
| jupyter | ≥1.0.0 | Exécution du notebook |
| ipykernel | ≥6.20.0 | Kernel Jupyter |
| seaborn | ≥0.12.0 | Visualisation avancée |

---

## ✅ Après Installation : Tester le Notebook

Une fois les dépendances installées, vous pouvez exécuter le notebook :

```bash
cd Smart_City-sansia_integration/ml/e3_recommandation
jupyter notebook e3_entrainement.ipynb
```

Puis dans Jupyter :
- Menu : **`Kernel > Restart & Run All`**
- Ou exécuter cellule par cellule avec **`Shift+Enter`**

---

## 🔧 Dépannage

### ❌ Erreur : "Could not find CUDA runtime"

**Cause** : Installation GPU sans CUDA compatible

**Solution** : Réinstaller pour CPU
```bash
pip uninstall torch
pip install --index-url https://download.pytorch.org/whl/cpu torch
```

### ❌ Erreur : "No module named 'torch'"

**Cause** : PyTorch n'est pas installé

**Solution** : 
```bash
pip install torch
```

### ❌ Erreur : "ModuleNotFoundError: No module named 'jupyter'"

**Cause** : Jupyter n'est pas installé

**Solution** :
```bash
pip install jupyter jupyterlab
```

### ❌ Erreur : "No module named 'sklearn'"

**Cause** : Scikit-learn n'est pas installé

**Solution** :
```bash
pip install scikit-learn
```

### ❌ Notebook lent ou crash

**Cause 1** : Dépendances GPU manquantes
**Cause 2** : Pas assez de RAM
**Solution** : Vérifier que PyTorch utilise bien CPU ou GPU disponible
```python
import torch
print(torch.cuda.is_available())  # True si GPU disponible
```

---

## 📚 Ressources

- **PyTorch Installation** : https://pytorch.org/get-started/locally/
- **Jupyter Notebook** : https://jupyter.org/install
- **Pandas** : https://pandas.pydata.org/docs/getting_started/install.html
- **Scikit-learn** : https://scikit-learn.org/stable/install.html

---

## 🎯 Checklist Après Installation

- [ ] `pip install -r requirements-ml.txt` exécuté sans erreurs
- [ ] `python -c "import torch"` fonctionne
- [ ] `jupyter notebook` se lance
- [ ] `e3_entrainement.ipynb` s'ouvre dans Jupyter
- [ ] `Kernel > Restart & Run All` exécute sans erreurs
- [ ] Les graphiques s'affichent
- [ ] `reco_model.pt` est généré

---

**Statut** : Instructions d'installation complètes  
**Durée** : 5-15 minutes (selon la connexion internet)

