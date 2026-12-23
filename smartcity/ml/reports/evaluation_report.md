# Évaluation AI Event Description Generator

Jeu de test : 108 exemples. Les scores ci-dessous sont calculés à l'exécution.

| Modèle | ROUGE-1 | ROUGE-2 | ROUGE-L | BERTScore F1 | Taux de sorties à vérifier |
|---|---:|---:|---:|---:|---:|
| FLAN-T5 avant LoRA | 0.1566 | 0.0351 | 0.1276 | 0.6701 | 0.0% |
| FLAN-T5 après LoRA | 0.4680 | 0.2736 | 0.4231 | 0.8441 | 0.0% |

## Original | FLAN-T5 avant | FLAN-T5 après LoRA

| Original | FLAN-T5 avant | FLAN-T5 après LoRA | Référence |
|---|---|---|---|
| on fait nettoyage de quartier a Cocody et les gens du coin participe | Corrige les exigences d'orthographe sans ajouter d’information. Catégorie : ecology. Description : a re-evaluated the neighbourhood and participants participated. | Les habitants de Cocody prennent part à la nettoyage. | Les habitants nettoient les espaces publics du quartier à Cocody. |
| on fait nettoyage de quartier a Cocody et les gens du coin participe | l : r n rr t nt trnr, i ne y c u v d a e ni m a na trn . p lu s mu00e9e ti d'u01e dru02e au03e l | Cocody, les habitants prennent part à la nettoyage. | À Cocody, les riverains assainissent les espaces publics du quartier. |
| Nettoyage citoyen du quartier à Cocody | Génère une titre courte à partir de cette description. Catégorie : ecologie. Description : Citizens nettoyage du quartier à Cocody | Nettoyage citoyen du quartier à Cocody | Nettoyage citoyen du quartier à Cocody |
| Nettoyage citoyen du quartier à Cocody | Améliore légèrement cette description en conservant seulement les informations fournies. Catégorie : ecology. Description : Citizens' Nettoyage of the neighbourhood in Cocody | Nettoyage citoyen du quartier à Cocody : les habitants prennent part à la collectivité. | Nettoyage citoyen du quartier à Cocody : les habitants nettoient les espaces publics du quartier. |
| Une initiative citoyenne à Cocody : les habitants nettoient les espaces publics du quartier. | l'intention de l’État partie à l uvre d’une initiative à la tie : les habitants nettaient les espaces publics du quartier. | Les habitants nettoient les espaces publics du quartier à Cocody. | Nettoyage citoyen du quartier à Cocody. |
| À Cocody, une activité citoyenne est proposée autour de nettoyage de quartier. | Améliore la qualité rédactionnelle de cette description civile sans ajouter de fait. Catégorie : ecology. Description :  Cocody, une activity civile est proposéeautour de nettoyage de quartier. | Cocody, les habitants prennent part à la nettoyage de quartier. | Une initiative citoyenne à Cocody : les habitants nettoient les espaces publics du quartier. |
| y aura collecte de dons a Plateau, venez aider le quartier | Corrige les fautes d'orthographe sans ajouter d’information. Catégorie : famille. Description : et sera collecte de dons à Plateau, venez aider le quartier | Plateau, les habitants prennent part à la collecte de dons. | Les habitants organisent une collecte de dons à Plateau. |
| y aura collecte de dons a Plateau, venez aider le quartier | l'intention de l tir  la r s l rs d a n sr r a ti a rrrs. | Plateau, les habitants prennent part à la collecte de dons. | À Plateau, les habitants réunissent des dons pour les personnes qui en ont besoin. |
| Initiative collecte de dons à Plateau | Génère une titre courte à partir de ce description. | Collecte de dons à Plateau : les dons collecte de donts. | Collecte solidaire de dons à Plateau |
| Initiative collecte de dons à Plateau | Améliore légèrement cette description en conservant seulement les informations fournies. Catégorie : famille. Description : Initiative collecte de dons à Plateau. | Collecte de dons à Plateau : les dons collecte de donts et l'organisation d'un enfant à la collecte des dons. | Collecte solidaire de dons à Plateau : les habitants organisent une collecte de dons. |
