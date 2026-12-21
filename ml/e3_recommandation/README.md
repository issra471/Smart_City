# E3 : Recommandation d'Événements avec PyTorch

## Objectif
Entraîner un modèle de recommandation d'événements basé sur la **factorisation matricielle** avec embeddings utilisateur, item (événement) et catégorie.

## Architecture
- **Modèle** : Réseau de neurones simple (embeddings + fusion)
- **Données** : Interactions réelles (participations + favoris) + catalogue d'événements
- **Poids** : 
  - Participation = 1.0
  - Favori = 0.5
  - 1.0 si participation ET favori
- **Évaluation** : Recall@5 et NDCG@5

## Structure
```
ml/e3_recommandation/
├── data/
│   ├── interactions_reelles.csv       (user_id, event_id, poids, source)
│   ├── evenements_reels.csv           (event_id, categorie, titre)
│   ├── interactions_synthetiques.csv  (user_id, event_id, poids, source)
│   ├── utilisateurs_synthetiques.csv  (user_id, profil)
│   └── evenements_catalogue.csv       (event_id, categorie, titre, description)
├── e3_entrainement.ipynb              (Notebook d'entraînement)
├── preparer_catalogue.py              (Nettoyage du catalogue)
├── generer_synthetique.py             (Génération de données synthétiques)
└── README.md
```

## Datasets
1. **interactions_reelles.csv** : Exporte depuis Django (participations + favoris)
2. **evenements_catalogue.csv** : Préparé depuis l'agenda open data Haute-Garonne
3. **interactions_synthetiques.csv** : Simulées (300 utilisateurs, 8-20 interactions, profils variés)

## Entraînement
Le notebook `e3_entrainement.ipynb` :
- Charge les interactions (réelles + synthétiques)
- Entraîne le modèle de factorisation matricielle
- Évalue Recall@5 et NDCG@5 contre baselines
- Sauvegarde les poids dans `reco_model.pt`

## Seeds fixes
Partout : `SEED = 42` (random, numpy, torch) pour la reproductibilité.
