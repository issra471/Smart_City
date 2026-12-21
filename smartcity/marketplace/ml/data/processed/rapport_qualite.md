# Rapport de qualité des données — Phase 1

- **Graine aléatoire** : `42`
- **Lignes brutes totales** : 1423
- **Lignes finales nettoyées** : 1381 (97.0 %)
- **Groupes uniques (`cle_groupe`)** : 1323
- **Produits bio détectés** : 293
- **Produits en promotion (prix de vente effectif utilisé)** : 264
- **Produits contenant de l'arabe** : 2

## Bilan par source

| Source | Brutes | Décalées réparées | Décalées rejetées | Finales |
|---|---:|---:|---:|---:|
| sevellia | 570 | 0 | 0 | 563 |
| ileycom | 322 | 3 | 0 | 302 |
| letsbebio | 531 | 4 | 0 | 516 |

## Exclusions

- `prix_invalide_ou_nom_vide` : **0**
- `prix_variable_exclu` : **30**
- `doublons_intra_source` : **0**
- `hors_bornes_absolues_tnd` : **3**
- `outliers_iqr_log_prix_unitaire` : **9**

## Répartition par catégorie Marketplace

| Catégorie | Nombre |
|---|---:|
| `alimentaire` | 435 |
| `artisanat` | 107 |
| `vetements` | 155 |
| `services` | 0 |
| `autre` | 684 |

## Répartition par unité standard

- `piece` : **872**
- `kg` : **297**
- `L` : **212**

## Découpage sans fuite (groupé par `cle_groupe`)

- `train` : **974**
- `val` : **209**
- `test` : **198**

## Méthode d'extraction quantité/unité

- `defaut_piece` : **872**
- `titre_regex` : **509**

## Règles de filtrage des valeurs extrêmes (IQR sur `log_prix_unitaire`)

- Bornes prix total : `[0.5, 1000.0]` DT
- Facteur IQR : `2.0` (groupes ≥ 10 lignes)

| Groupe (catégorie__unité) | N avant | Exclus | Borne basse (DT/u) | Borne haute (DT/u) |
|---|---:|---:|---:|---:|
| `alimentaire__L` | 29 | 0 | 0.91 | 13993.40 |
| `alimentaire__kg` | 214 | 4 | 6.43 | 3887.97 |
| `alimentaire__piece` | 200 | 4 | 3.38 | 301.84 |
| `artisanat__piece` | 106 | 0 | 1.35 | 1982.68 |
| `autre__L` | 183 | 0 | 0.25 | 576138.54 |
| `autre__kg` | 86 | 0 | 4.32 | 8002.01 |
| `autre__piece` | 415 | 0 | 1.22 | 1368.22 |
| `vetements__piece` | 156 | 1 | 14.10 | 829.90 |
