# Données AI Event Description Generator

## Données synthétiques locales

`build_dataset.py` génère 1 080 paires d'instructions en français depuis des événements-types et les lieux ivoiriens Cocody, Yopougon, Marcory, Plateau, Treichville, Abobo, Koumassi, Bingerville et Grand-Bassam. Les exemples sont synthétiques, créés par templates; ils ne décrivent pas des événements réellement annoncés.

La séparation 80/10/10 est réalisée sur les événements sources avant la génération des variantes, pour éviter que les variantes d'un même exemple se retrouvent dans plusieurs splits. Chaque ligne des fichiers JSONL contient exactement `instruction`, `input` et `output`.

Les sorties sont construites séparément pour corriger, reformuler, générer un titre, enrichir, résumer et améliorer afin que chaque consigne apprenne une transformation adaptée. Les champs d'action, d'objet et de lieu proviennent des exemples synthétiques; aucun horaire, date, adresse, budget, partenaire, effectif ou équipement n'est ajouté.

Le contrôle `validate_dataset.py` retire/repère les doublons, lignes vides, entrées identiques entre splits et chiffres inventés en sortie. Le générateur n'insère volontairement aucune date, heure, adresse, capacité, budget, partenaire ou équipement.

## Sources publiques étudiées

- `angeluriot/french_instruct`: dépôt Hugging Face francophone avec colonnes `context`, `conversation`, `author`, `style`, `code`, `source`; licence MIT indiquée sur sa carte. Données générales d'instructions, non dédiées aux événements. Elles ne sont pas incluses automatiquement dans l'entraînement.
- `GEM/OrangeSum`: résumé et génération de titres sur des articles Orange Actu en français; la carte indique une licence `other`. Son ancien script de dataset peut échouer avec des versions modernes de `datasets`. Non inclus tant que la licence et le chargement effectif ne sont pas vérifiés.
- `google-research-datasets/paws-x`, configuration `fr`: paires de phrases et étiquette de paraphrase; carte de données avec licence `other`. Ce n'est pas une paire instruction/réponse de description citoyenne; non incluse dans l'entraînement.

Un essai réel a téléchargé 2 000 lignes de French Instruct et confirmé les colonnes ci-dessus. L'échantillon est gardé dans `raw/french_instruct_sample.jsonl` pour inspection, mais il n'est pas injecté dans l'entraînement : ces conversations générales ne constituent pas des paires validées de descriptions d'événements.

OrangeSum a été essayé avec `datasets` 3.6.0 mais le loader demande `trust_remote_code=True`. Le code distant n'a pas été exécuté; aucune colonne ni mesure n'est donc revendiquée pour ce téléchargement. Aucun échec de source publique ne modifie les splits synthétiques.
