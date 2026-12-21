# Rapport d'évaluation du modèle d'estimation de prix (v1.0.0)

- **Date d'entraînement (UTC)** : `2026-12-21T21:39:31.186453+00:00`
- **Graine aléatoire** : `42`
- **Données** : 1423 brutes → **1381** nettoyées (train=974, val=209, test=198)
- **Modèle retenu** : **ElasticNet (TF-IDF mots FR/AR + char n-grammes)** (`elasticnet_tfidf`)
- **Bat la baseline ?** : **Oui**
- **Hyperparamètres retenus** : `{'model__alpha': 0.001, 'model__l1_ratio': 0.2}`

## 1. Tableau comparatif des modèles (Validation croisée groupée & Test unique)

| Modèle | CV RMSE (log) | Val RMSE (log) | Test MAE (DT) | Test MAPE (%) | Médiane err. rel. (%) | Test R² (log) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (médiane famille/catégorie/unité) | — | 0.9132 | 33.75 | 84.20 | 42.56 | 0.5891 |
| Ridge (TF-IDF mots FR/AR + char n-grammes) | 0.5616 | 0.5734 | 22.20 | 43.91 | 27.31 | 0.796 |
| ElasticNet (TF-IDF mots FR/AR + char n-grammes) ★ | 0.5790 | 0.5710 | 23.98 | 47.43 | 26.04 | 0.7746 |
| Gradient Boosting (sklearn_hgb, TF-IDF+SVD) | 0.6105 | 0.6011 | 28.03 | 59.06 | 31.78 | 0.7224 |
| Réseau de neurones MLP (scikit-learn, TF-IDF+SVD) | 0.7682 | 0.8601 | 32.30 | 56.03 | 45.17 | 0.5222 |

### Option 5 — Embeddings pré-entraînés multilingues (FR/AR)
- Aucun modèle d'embeddings multilingue pré-entraîné en cache local (exécution strictement hors ligne).
- **Décision** : piste d'amélioration documentée (un modèle multilingue type `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` représente ~470 Mo et une latence CPU supérieure ; non retenu pour garder Django léger et 100 % hors ligne sans téléchargement réseau).

## 2. Performances sur le jeu de TEST par catégorie Marketplace

| Catégorie | N | MAE (DT) | MAPE (%) | Médiane err. rel. (%) | R² (log) |
|---|---:|---:|---:|---:|---:|
| `alimentaire` | 63 | 18.77 | 51.52 | 23.83 | 0.6914 |
| `artisanat` | 16 | 46.71 | 91.66 | 56.80 | 0.5689 |
| `autre` | 97 | 20.84 | 41.69 | 23.49 | 0.8296 |
| `vetements` | 22 | 36.20 | 28.87 | 31.45 | 0.3787 |

## 3. Performances sur le jeu de TEST par source (hors feature d'entrée)

| Source | N | MAE (DT) | MAPE (%) | Médiane err. rel. (%) | R² (log) |
|---|---:|---:|---:|---:|---:|
| `ileycom` | 32 | 32.81 | 91.52 | 40.89 | 0.3995 |
| `letsbebio` | 78 | 11.09 | 38.91 | 22.47 | 0.8819 |
| `sevellia` | 88 | 32.19 | 38.95 | 29.02 | 0.7115 |

## 4. Construction de la fourchette et calibration des alertes

- Quantiles des résidus du log (sur **validation**) : `q5` = **-0.8536** (×0.43), `q95` = **1.0030** (×2.73).
- Marges d'alerte calibrées (validation) : `marge_basse` = **0.85**, `marge_haute` = **1.25** (taux de faux positifs validation : **4.78 %**).
- Effectif minimal pour émettre une estimation : `5` (famille+unité) / `10` (catégorie+unité).

## 5. Test de l'alerte sur anomalies simulées (jeu de TEST)

- **Taux de faux positifs sur prix normaux** : **7.58 %** (sur 198 produits).

| Scénario | Précision (%) | Rappel (%) | F1 (%) |
|---|---:|---:|---:|
| Prix réel `x2` | 66.67 | 15.15 | 24.69 |
| Prix réel `x3` | 85.44 | 44.44 | 58.47 |
| Prix réel `div2` | 75.00 | 22.73 | 34.88 |
| Prix réel `div3` | 86.96 | 50.51 | 63.90 |
| **Global combiné** | **94.60** | **33.21** | **49.16** |

## 6. Graphiques sauvegardés

- `marketplace/ml/artifacts/pred_vs_real.png` : Prédit vs Réel (log prix unitaire & prix total DT).
- `marketplace/ml/artifacts/learning_curves.png` : Courbes d'apprentissage (CV groupée 5 plis).

## 7. Limites connues et piste d'amélioration

- **Catégorie `services` absente** des 3 catalogues CSV : le prédicteur renvoie explicitement `pas_assez_de_donnees` (aucune alerte).
- **Faible représentation de l'arabe** : seuls 2 titres bilingues FR/AR dans `ileycom`. La normalisation arabe et le TF-IDF gèrent l'arabe, mais les prédictions purement en arabe restent moins fiables.
- **Quantité par article extraite par regex (Option 1)** : si le vendeur ne précise pas `250g` / `500ml` dans le titre ou la description d'un produit vendu à la pièce, le système suppose 1 pièce sans poids.
- **Variabilité intrinsèque** : en artisanat / bijoux / mode / coffrets, deux produits ayant un libellé similaire peuvent avoir des prix très différents (matériaux, finitions, marque), ce qui élargit naturellement la fourchette.
- **Piste d'amélioration** : enrichir le corpus avec de vraies annonces locales validées (et plus de titres arabes), ou tester un modèle d'embeddings multilingues léger (ex. `MiniLM-L12-v2` quantifié ONNX) une fois le volume de données accru.
