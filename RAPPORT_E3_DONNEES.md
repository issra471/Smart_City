# Rapport de Vérification des Données E3 - Notebook Recommandation

## ✅ Statut : SUCCÈS - Données Validées

---

## 1️⃣ Commandes Django Exécutées

### Commande 1: `python manage.py preparer_catalogue`
- **Status** : ✅ Succès
- **Résultat** : 298 événements nettoyés (après suppression des doublons)
- **Fichier généré** : `evenements_catalogue.csv`

### Commande 2: `python manage.py generer_synthetique`
- **Status** : ✅ Succès
- **Résultat** : 
  - 300 utilisateurs avec 5 profils (60 chacun)
  - 4321 interactions synthétiques
  - 14.4 interactions moyennes par utilisateur
- **Fichiers générés** : 
  - `interactions_synthetiques.csv`
  - `utilisateurs_synthetiques.csv`

---

## 2️⃣ Fichiers Vérifiés ✅

Tous les 3 fichiers sont présents dans : `ml/e3_recommandation/data/`

### 📋 `evenements_catalogue.csv`
| Métrique | Valeur |
|----------|--------|
| Nombre de lignes | **298** |
| Colonnes | event_id, categorie, titre, description |
| Pas de NaN | ✅ Oui |

**Distribution des catégories :**
- Écologie: 213 (71.5%)
- Culture: 31 (10.4%)
- Sensibilisation: 19 (6.4%)
- Famille: 14 (4.7%)
- Loisirs: 7 (2.3%)
- Gastronomie: 6 (2.0%)
- Sport & Nature: 5 (1.7%)
- Patrimoine: 3 (1.0%)

**Aperçu :**
```
event_id | categorie | titre | description
1        | Écologie  | Programme de plantation Hiver 2020 | <p>Vous avez un projet...
2        | Culture   | 10e Festival International du Film d'Environnement | <p>La dixième édition...
3        | Écologie  | Balade botanique | <p>Les plantes sauvages...
4        | Gastronomie | Jardi'bricol:Décoration de noël avec la nature | <p>L'ambiance est...
5        | Écologie  | Visite et enquête à la Glanerie en famille | <p>La ressourcerie...
```

---

### 📊 `interactions_synthetiques.csv`
| Métrique | Valeur |
|----------|--------|
| Nombre de lignes | **4321** |
| Colonnes | user_id, event_id, poids, source |
| Pas de NaN | ✅ Oui |

**Vérifications de Validité :**
- ✅ User IDs valides (1 à 300)
- ✅ Event IDs valides (1 à 298) et cohérents avec le catalogue
- ✅ Poids valides uniquement : {0.5, 1.0}
- ✅ Correspondance source/poids :
  - participation = poids 1.0
  - favori = poids 0.5

**Distribution de source :**
- Participation: 2664 (61.7%) → poids = 1.0
- Favori: 1657 (38.3%) → poids = 0.5

**Statistiques d'interactions par utilisateur :**
- Min: 8
- Max: 20
- Moyenne: 14.40
- Médiane: 15

**Aperçu :**
```
user_id | event_id | poids | source
1       | 112      | 1.0   | participation
1       | 35       | 0.5   | favori
1       | 85       | 1.0   | participation
1       | 45       | 1.0   | participation
1       | 192      | 1.0   | participation
```

---

### 👥 `utilisateurs_synthetiques.csv`
| Métrique | Valeur |
|----------|--------|
| Nombre de lignes | **300** |
| Colonnes | user_id, profil |
| Pas de NaN | ✅ Oui |

**Distribution des profils :**
- sportif: 60 (20%)
- écolo: 60 (20%)
- culturel: 60 (20%)
- famille: 60 (20%)
- curieux: 60 (20%)

**Vérifications :**
- ✅ Tous les user_id (1-300) sont présents
- ✅ Tous les user_id des interactions existent dans ce fichier

**Aperçu :**
```
user_id | profil
1       | sportif
2       | sportif
3       | sportif
4       | sportif
5       | sportif
```

---

## 3️⃣ Vérifications de Validité des Données

### ✅ Pas de Valeurs NaN
- evenements_catalogue.csv: **0 NaN** (100% valide)
- interactions_synthetiques.csv: **0 NaN** (100% valide)
- utilisateurs_synthetiques.csv: **0 NaN** (100% valide)

### ✅ Correspondances user_id et event_id
- Tous les user_id dans interactions_synthetiques existent dans utilisateurs_synthetiques
- Tous les event_id dans interactions_synthetiques existent dans evenements_catalogue.csv
- **Intégrité référentielle** : ✅ VÉRIFIÉE

### ✅ Poids Valides
- Valeurs acceptées : **{0.5, 1.0}**
- Distribution :
  - 1.0 (participation) : 2664 occurrences
  - 0.5 (favori) : 1657 occurrences
- **Cohérence source/poids** : ✅ VÉRIFIÉE

### ✅ Catégories Valides
Catégories présentes dans le catalogue :
1. Écologie (71.5%)
2. Culture (10.4%)
3. Sensibilisation (6.4%)
4. Famille (4.7%)
5. Loisirs (2.3%)
6. Gastronomie (2.0%)
7. Sport & Nature (1.7%)
8. Patrimoine (1.0%)

---

## 4️⃣ Statistiques Globales

| Métrique | Valeur |
|----------|--------|
| **Événements uniques** | 298 |
| **Utilisateurs** | 300 |
| **Interactions totales** | 4321 |
| **Interactions par utilisateur (moyenne)** | 14.4 |
| **Interactions par utilisateur (médiane)** | 15 |
| **Plage interactions/user** | 8 à 20 |
| **Ratio participation/favori** | 61.7% / 38.3% |

---

## 5️⃣ Résumé de Conformité

| Critère | Statut |
|---------|--------|
| ✅ Fichiers créés | 3/3 |
| ✅ Pas de NaN | ✅ Oui |
| ✅ Correspondances user_id/event_id | ✅ Vérifiées |
| ✅ Poids valides (0.5 ou 1.0) | ✅ Oui |
| ✅ Catégories valides | ✅ Oui |
| ✅ Données reproductibles (SEED=42) | ✅ Oui |
| ✅ Prêt pour notebook E3 | ✅ OUI |

---

## 🎯 Conclusion

Les données sont **prêtes pour le notebook E3**. Tous les critères de validité sont satisfaits :
- Structure de données correcte
- Pas de valeurs manquantes
- Intégrité référentielle vérifiée
- Distributions cohérentes avec les spécifications
- Données reproductibles (seed fixe à 42)

**Date de validation** : 2024
**Répertoire** : `Smart_City-sansia_integration/ml/e3_recommandation/data/`
