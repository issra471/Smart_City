# AI Event Description Generator

Assistant local de rédaction française pour les descriptions d'événements. Il s'appuie sur FLAN-T5-base et des adaptateurs LoRA entraînés localement ou sur Google Colab. L'IA ne sauvegarde rien : le citoyen accepte ou modifie la proposition, puis soumet lui-même le formulaire habituel.

## Architecture

```mermaid
flowchart LR
  F[Formulaire React] -->|POST CSRF| V[Vue Django JSON]
  V --> G[Service ai.generator]
  G --> M[FLAN-T5-base + adaptateur PEFT LoRA]
  M --> G
  G -->|texte + avertissements| F
  F -->|soumission explicite| D[(Evenement.description)]
  B[ml/build_dataset.py] --> T[JSONL train/validation/test]
  T --> R[ml/train_lora.py / Colab T4]
  R --> A[ml/models/flan_t5_event_generator]
  A --> M
  T --> E[ml/evaluation.py]
```

## Dataset et entraînement

Le dataset spécialisé est synthétique, construit par [ml/build_dataset.py](ml/build_dataset.py), et séparé par événements sources avant génération des variantes (80/10/10). Contrôlez les fichiers avec `python ml/validate_dataset.py`. La provenance et les limites des sources publiques sont dans [ml/data/README_data.md](ml/data/README_data.md).

Le modèle utilise PEFT LoRA, modules T5 `q` et `v`, `r=16`, `alpha=32`, `dropout=0.05`. Les modules `q` et `v` sont vérifiés sur `model.named_modules()` à l'entraînement. Sur CPU, le script utilise les 864 exemples d'entraînement en une époque pour garder une durée raisonnable; le notebook Colab est configuré pour le GPU et l'entraînement jusqu'à cinq époques. Le dernier entraînement CPU a duré environ 10 min 34 s.

## Installation et commandes

Avec Python 3.11 recommandé :

```powershell
py -3.11 -m venv .venv-ml-event
.\.venv-ml-event\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-ml.txt
python ml/build_dataset.py
python ml/validate_dataset.py
python ml/train_lora.py
python ml/evaluation.py
npm run dev
```

Le modèle de base sera téléchargé par Transformers au premier entraînement/chargement. Le fine-tuning nécessite une connexion au dépôt Hugging Face pour ce téléchargement initial. Pour l'entraînement complet, ouvrez `ml/train_colab.ipynb` dans Google Colab, activez un GPU T4 et ajustez le chemin Drive à la copie du projet.

## Intégration Django

Le formulaire événements expose quatre modes via `POST /events/ai/generate/` (`improve`, `rephrase`, `title`, `summarize`). Le mode `improve` renvoie une proposition de description et un titre à accepter séparément; les autres modes renvoient leur proposition dédiée. L'endpoint exige une session authentifiée et conserve la protection CSRF Django. Si l'adaptateur LoRA n'existe pas, une réponse JSON 503 explique de lancer l'entraînement. Les avertissements de longueur et de nouveaux chiffres/dates sont montrés au citoyen.

Lancez l'application depuis le dossier `smartcity` avec `npm run dev`, qui démarre Django via `.venv-ml-event`. Un serveur démarré avec un autre environnement Python peut ne pas avoir `peft` et `transformers`; l'API signale maintenant explicitement cette dépendance manquante.

L'inférence utilise le décodage glouton (`num_beams=1`) et limite les sorties à 40 tokens pour un titre, 96 pour un résumé et 128 pour les autres modes. Sur le CPU utilisé pour cette démo, le chargement local mesuré a pris environ 6 secondes, puis les générations suivantes environ 0,7 à 0,9 seconde par demande. Le premier téléchargement du modèle de base peut prendre davantage de temps. Pour les types d'événements reconnus, un garde-fou remplace les sorties manifestement identiques, mal formées ou hors sujet par une formulation locale fondée sur le texte saisi. Le bouton de validation indique le champ visé : titre ou description.

## Résultats calculés

Résultats réels du modèle de base contre LoRA sur les 108 exemples de test synthétiques. Ces métriques évaluent les sorties brutes du modèle, avant le garde-fou de génération, et ne prouvent pas la qualité générale.

| Modèle | ROUGE-1 | ROUGE-2 | ROUGE-L | BERTScore F1 | Nombres/dates nouveaux détectés |
|---|---:|---:|---:|---:|---:|
| FLAN-T5 avant LoRA | 0.1566 | 0.0351 | 0.1276 | 0.6701 | 0.0 % |
| FLAN-T5 après LoRA | 0.4680 | 0.2736 | 0.4231 | 0.8441 | 0.0 % |

Le taux de détection est un filtre automatique limité aux nombres/dates; il ne remplace pas la vérification humaine des faits. Les résultats complets et les dix exemples sont dans `ml/reports/evaluation_report.json` et `ml/reports/evaluation_report.md`.
