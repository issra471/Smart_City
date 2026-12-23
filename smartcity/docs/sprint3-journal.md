# Journal du sprint 3 — Transport écologique et IA

Notes prises pendant le développement, pour générer le sprint backlog à la fin.
Durées : estimation du temps qu'un membre de l'équipe passerait sur la tâche.

## Étape 1 — Service d'IA commun et RAG

**User story (admin technique / socle) :** En tant qu'équipe, nous voulons un service d'IA unique et une base de connaissances du transport, afin que tous les métiers IA répondent selon les règles de la ville.

| Tâche | Fichiers | Durée |
|---|---|---|
| Passer le projet sur Python 3.12 64 bits, installer groq, google-genai, scikit-learn, pandas | `.venv`, `requirements.txt`, `package.json` | 45 min |
| Clés API dans `.env`, réglages `settings.IA` (modèles texte, image, embedding) | `config/settings.py`, `.env.example` | 20 min |
| Service IA : Groq (texte, JSON, appels de fonctions), Gemini (image, embeddings), certificats Windows (truststore), messages d'erreur (quota, réseau) | `mobilite/ia/service.py` | 2 h |
| Modèle `Connaissance` (passage + vecteur) et admin | `mobilite/models.py`, `mobilite/admin.py`, migration 0011 | 30 min |
| Rédaction de 8 documents de référence (règlement, FAQ, alertes, CO₂, conseils éco, badges, emplacements, pannes) | `mobilite/ia/connaissances/*.md` | 2 h 30 |
| RAG : découpage en sections, embeddings, recherche par similarité cosinus, contexte avec sources | `mobilite/ia/rag.py` | 1 h 30 |
| Commande `manage.py indexer_connaissances` (ne recalcule que les sections modifiées) | `mobilite/management/commands/` | 30 min |
| Tests : qualité de la recherche, Groq JSON, analyse d'image Gemini | — | 45 min |

## Étape 2 — Assistant de mobilité (citoyen)

**User story :** En tant que citoyen, je veux décrire mon déplacement en langage naturel à un assistant, afin qu'il me conseille le véhicule le plus adapté et prépare ma réservation.

**Règles métier :** l'IA utilise les données réelles (stations, stock, alertes, météo) via des fonctions, jamais inventées ; elle privilégie le véhicule qui évite le plus de CO₂ si l'écart de durée est faible ; elle ne réserve jamais seule (le citoyen confirme) ; elle cite les documents de la ville ; elle refuse les questions hors transport ; 20 messages max par citoyen et par 10 minutes ; réservé aux citoyens connectés.

| Tâche | Fichiers | Durée |
|---|---|---|
| Fonctions appelables par l'IA : lister_stations, estimer_trajet (durée, retards des alertes, CO₂), meteo (Open-Meteo, cache 15 min), mes_reservations, proposer_reservation (contrôles stock/date/stations) | `mobilite/ia/assistant.py` | 2 h 30 |
| Consigne de l'assistant (rôle, règles, date du jour) + contexte RAG + nettoyage de l'historique envoyé par le navigateur | `mobilite/ia/assistant.py` | 1 h |
| Vue JSON sécurisée (connexion, citoyens seulement, quota, position validée, erreurs IA) + URL | `mobilite/views_ia.py`, `mobilite/urls.py`, `core/middleware.py` | 1 h |
| Composant React : fenêtre de discussion flottante, suggestions, position GPS, sources citées, carte « Pré-remplir ma réservation » | `frontend/components/MobiliteAssistant.jsx` | 2 h 30 |
| Intégration à la page « Me déplacer » : remplissage du formulaire depuis la proposition | `frontend/pages/Mobilite/Stations.jsx` | 30 min |
| Tests : réservation conseillée, question de règle, hors sujet, droits (anonyme, admin, JSON invalide), injection de consigne | — | 1 h |

### Étape 2 bis — Position, rayon de disponibilité, voix (retours du test utilisateur)

**Règles métier ajoutées :** le citoyen peut se localiser ; la carte affiche sa position et un cercle de rayon réglable (1, 3, 5, 10, 25 km) avec les stations dedans mises en avant ; l'assistant connaît la station la plus proche et la prend comme départ pour « ma position » ; le véhicule conseillé est calculé par une règle métier (au-delà de 15 km ni vélo ni trottinette, pas de vélo/trottinette sous la pluie, plus écologique si au plus 10 min de plus) ; le véhicule demandé explicitement par le citoyen est respecté ; l'IA n'invente jamais d'information (prix, équipement…) ; le citoyen peut parler au lieu d'écrire et écouter les réponses.

| Tâche | Fichiers | Durée |
|---|---|---|
| 4 stations au Cap Bon (Kélibia Centre, Kélibia Port, Menzel Temim, Hammam Ghezèze) géolocalisées via OpenStreetMap, par migration de données | `mobilite/migrations/0012_stations_cap_bon.py` | 45 min |
| Carte : position du citoyen (point qui pulse), cercle de disponibilité, stations dans le cercle en surbrillance, recentrage animé | `frontend/components/StationMap.jsx`, `station-map.css` | 1 h 30 |
| Panneau « Autour de moi » : localisation, choix du rayon, stations les plus proches avec distance et stock, « Partir d'ici », « Élargir la recherche » | `frontend/components/NearbyPanel.jsx`, `Stations.jsx` | 2 h |
| Assistant : fonction stations_autour_de_moi (dessine le cercle sur la carte), station la plus proche dans la consigne, météo à la position du citoyen | `mobilite/ia/assistant.py` | 1 h |
| Règle métier déterministe du véhicule conseillé (distance, pluie, durée, CO₂) au lieu du calcul par l'IA | `mobilite/ia/assistant.py` | 1 h |
| Anti-invention : consigne stricte + FAQ « tarifs » et « liste des stations » ajoutées au RAG | `assistant.py`, `connaissances/faq.md`, `reglement.md` | 30 min |
| Message vocal : enregistrement (MediaRecorder), niveau sonore en direct, annulation, transcription Groq Whisper, envoi automatique ; lecture des réponses à voix haute | `MobiliteAssistant.jsx`, `mobilite/ia/service.py`, `mobilite/views_ia.py` | 2 h 30 |
| Tests navigateur automatisés (Playwright + Edge) : position simulée, micro simulé, pré-remplissage ; correction d'un plantage React (page blanche) | — | 1 h 30 |
| Bilan personnel dans l'assistant (fonction mon_bilan : trajets, km, CO₂ évité, essence, arbres, ce mois / mois dernier, par véhicule) | `mobilite/ia/assistant.py` | 1 h |
| Position fiable sans GPS : précision affichée et avertissement si approximative, recherche de lieu (OpenStreetMap), point déplaçable par glisser, halo de précision, point discret sans étiquette avec info-bulle | `NearbyPanel.jsx`, `StationMap.jsx`, `station-map.css`, `Stations.jsx` | 2 h |
| Haute disponibilité de l'IA : si un modèle Groq atteint son quota (100 requêtes/jour), passage automatique au modèle Groq suivant, puis à Gemini (avec appel de fonctions) ; modèle épuisé mis en pause le temps indiqué par Groq ; message clair avec délai si tout est épuisé | `mobilite/ia/service.py`, `config/settings.py` | 2 h |
| Refonte de la localisation façon application de cartographie : barre « chercher un lieu + me localiser » flottante sur la carte, alerte de précision refermable, rayon et résumé en bas de la carte, stations proches en bande compacte défilante sous la carte ; adapté au mobile | `NearbyPanel.jsx` (MapLocator, NearbyStrip), `Stations.jsx` | 1 h 30 |

### Étape 3 — Prédiction de la demande et disponibilité prévue (métier citoyen n° 2)

**Règles métier :** pour une station, un type de véhicule et une heure future (jusqu'à 7 jours), la ville prévoit le nombre de véhicules qui resteront : stock réservable maintenant + retours déjà connus (réservations en cours ou confirmées encore valides qui arrivent à la station) + retours prévus − départs prévus, en ne comptant que la demande pas encore réservée (les réservations faites ont déjà retiré leurs véhicules du stock). Une fourchette à 80 % (loi de Poisson) accompagne chaque prévision. Niveau « large », « juste » (réserver vite) ou « rupture » (autre heure ou autre station) ; affluence « calme », « normale » ou « forte » (heure de pointe) par rapport à la moyenne de la semaine. Confiance faible pour une station récente (moins de 30 trajets). Les réservations confirmées dont le créneau est passé sont ignorées.

**Modèle :** deux modèles de gradient boosting (scikit-learn, perte de Poisson adaptée aux comptages) prévoient les départs et les retours par station, type, jour de la semaine et heure ; les semaines récentes pèsent plus (demi-vie de 6 semaines) pour suivre la hausse de la demande. Évaluation sur les 4 dernières semaines de données, jamais vues pendant l'apprentissage : déviance de Poisson 0,056 contre 0,154 pour la moyenne des 8 dernières semaines (63 % d'erreur en moins), profil des heures de pointe corrélé à 0,79 avec la réalité, total prévu 111 départs pour 128 réels. Le modèle se réentraîne automatiquement s'il a plus d'une semaine.

| Tâche | Fichiers | Durée |
|---|---|---|
| Analyse des données : 603 réservations, pointes à 8 h et 17-18 h, hausse de 13 à 45 réservations par semaine, historique de démonstration arrêté fin novembre | — | 45 min |
| Préparation des données : grille de 134 000 créneaux station × type × heure, départs et retours (heure d'arrivée réelle ou estimée par la durée médiane) | `mobilite/ia/prediction.py` | 1 h 30 |
| Modèles de prédiction des départs et des retours, pondération des semaines récentes, évaluation honnête (déviance de Poisson, erreur par station et par semaine, profil horaire) contre une référence naïve | `mobilite/ia/prediction.py` | 2 h |
| Commande d'entraînement avec rapport de précision lisible | `mobilite/management/commands/entrainer_demande.py` | 30 min |
| Règle métier de disponibilité prévue : stock, retours connus, flux prévus non réservés, fourchette, niveau, affluence, profil heure par heure, confiance | `mobilite/ia/prediction.py` | 2 h |
| API de disponibilité prévue (consultable sans compte, erreurs : date passée, au-delà de 7 jours, station inconnue) | `mobilite/views_ia.py`, `mobilite/urls.py`, `core/middleware.py` | 30 min |
| Carte « Disponibilité prévue » dans le formulaire de réservation : nombre et fourchette, couleur selon le niveau, heure de pointe, retours en route, évolution heure par heure, autres véhicules | `frontend/components/AvailabilityForecast.jsx`, `Stations.jsx` | 2 h |
| Assistant : fonction disponibilite_prevue et consigne (nombre « environ », conseil de réserver vite, heure de pointe, station récente) | `mobilite/ia/assistant.py` | 45 min |
| Tests : prévisions à plusieurs heures, erreurs de l'API, captures ordinateur et mobile, questions à l'assistant | — | 45 min |
| Validation croisée temporelle en 5 plis (TimeSeriesSplit : apprendre sur le passé, tester sur le mois suivant) : AUC « au moins un départ dans l'heure » 0,927 en train et **0,883 ± 0,011 en test** (référence naïve 0,572) ; D² de Poisson 0,198 en test ; accuracy écartée car non pertinente (99,5 % des heures sans départ : un modèle « toujours 0 » obtient le même score) | — | 45 min |

### Étape 4 — Déclaration de panne par photo (métier citoyen n° 3)

**Règles métier :** en terminant son trajet, le citoyen peut photographier le problème. L'IA (Gemini, vision) reconnaît les problèmes visibles parmi ceux autorisés pour ce véhicule (frein, pneu, chaîne, batterie, éclairage, autre), estime la gravité (grave, moyenne, légère) selon le document « pannes » de la ville (RAG) et rédige une description ; le formulaire est pré-rempli et le citoyen corrige ou valide. L'IA ne coche que ce qui est visible. Contrôles de cohérence : photo sans véhicule (rien n'est coché, il faut la reprendre), type de véhicule différent de celui du trajet (avertissement), aucun problème visible (le citoyen coche lui-même). La gravité enregistrée vient de l'analyse gardée côté serveur (le navigateur ne peut pas la choisir). L'administration voit la photo, la gravité et la description de l'IA, et les pannes graves arrivent en premier. Photo : 10 Mo au maximum, redressée et réduite à 1280 px (JPEG) ; le bus, conduit par la ville, n'est pas concerné. Quota anti-abus partagé avec l'assistant.

| Tâche | Fichiers | Durée |
|---|---|---|
| Modèle Panne : photo, gravité estimée par l'IA, analyse (migration) | `mobilite/models.py`, `migrations/0013_panne_photo_ia.py` | 30 min |
| Préparation de la photo (vérification que c'est une image, orientation du téléphone, réduction) et analyse Gemini avec schéma JSON, règles de la ville (RAG) et contrôles de cohérence | `mobilite/ia/photos.py` | 2 h |
| API d'analyse pendant le trajet (propriétaire, trajet en cours, quota, erreurs) et enregistrement de la photo et de la gravité en fin de trajet | `mobilite/views_ia.py`, `mobilite/views.py`, `mobilite/urls.py` | 1 h 30 |
| Formulaire de fin de trajet : bouton photo (appareil photo du téléphone), aperçu, « L'IA examine la photo… », problèmes cochés automatiquement (marqués IA), description pré-remplie, gravité, avertissements, reprendre la photo | `frontend/pages/Mobilite/Reservations.jsx` | 2 h |
| Liste admin des pannes : miniature cliquable, badge de gravité, description de l'IA, tri par gravité | `frontend/components/PanneList.jsx`, `mobilite/views.py` | 1 h |
| Tests : chaîne cassée (reconnue, confiance 0,95), photo sans véhicule, mauvais type de véhicule, fichier non image, parcours complet dans le navigateur (citoyen puis admin), nettoyage des données de test | — | 1 h |

### Étape 5 — Coach éco et badges de mobilité (métier citoyen n° 4)

**Règles métier :** 9 badges calculés à partir des trajets terminés uniquement (document « badges » de la ville) : Premier pas (1 trajet), Habitué (10), Pilier de la mobilité (50), Éco-citoyen (10 kg de CO₂ évités), Éco-héros (50 kg), Gardien du climat (150 kg), Explorateur (4 stations de départ différentes), Multimodal (3 types de véhicules), Régulier (un trajet chaque semaine pendant 4 semaines de suite). Un badge gagné est gardé pour toujours ; sa date d'obtention est celle du trajet qui a franchi le seuil. Le prochain badge est celui dont la progression est la plus avancée, avec ce qu'il reste exactement (« plus que 13 trajets ») et un conseil. Le citoyen est félicité à la fin du trajet qui lui fait gagner un badge. Le coach éco (IA) rédige chaque jour un message personnel : mois en cours comparé au mois dernier, équivalence parlante, prochain badge et conseil tiré des documents (RAG) ; les chiffres viennent du calcul de la ville, l'IA ne fait que les mettre en mots. Message gardé en cache pour la journée (tant qu'aucun nouveau trajet n'est terminé) pour économiser le quota ; message de secours composé sans IA si elle est indisponible. Réservé aux citoyens (l'administration est redirigée).

| Tâche | Fichiers | Durée |
|---|---|---|
| Calcul des 9 badges (progression, date d'obtention, reste, conseil, série de semaines consécutives), prochain badge, bilan du mois, du mois dernier, des six derniers mois et par véhicule | `mobilite/badges.py` | 2 h |
| Coach IA : consigne (chiffres recopiés, seul le vélo n'émet rien, reste du badge recopié tel quel), documents de la ville (RAG), cache de la journée, message de secours sans IA | `mobilite/ia/coach.py` | 1 h 30 |
| Page « Mon coach éco » : message du coach avec effet d'écriture, chiffres du mois comparés au mois dernier, anneau de progression du prochain badge, graphique du CO₂ évité sur six mois, grille des badges (obtenus avec date, verrouillés avec barre de progression), impact total et par véhicule ; entrée « Coach éco » dans le menu | `frontend/pages/Mobilite/Coach.jsx`, `frontend/layouts/AppShell.jsx`, `mobilite/views.py`, `mobilite/views_ia.py`, `mobilite/urls.py`, `core/middleware.py` | 3 h |
| Félicitations « Nouveau badge » à la fin du trajet qui le fait gagner | `mobilite/views.py` | 30 min |
| Assistant : badges gagnés, à gagner et prochain badge dans mon_bilan | `mobilite/ia/assistant.py` | 30 min |
| Tests : badges de deux citoyens, messages du coach (IA et secours), droits (citoyen, admin, anonyme), premier trajet d'un compte temporaire (badge « Premier pas »), captures ordinateur et mobile, corrections (grille 3 × 3, mois vide, message plus court) | — | 1 h 30 |

### Étape 6 — Rééquilibrage des stations par prévision de la demande (métier admin n° 1)

**Règles métier :** le modèle de demande de l'étape 3 prévoit, heure par heure sur l'horizon choisi (3, 6, 12 ou 24 h), les départs et les retours de chaque station et de chaque type, réservations déjà faites comprises. Estimation prudente : retours moins départs suivent une loi de Skellam (différence de deux lois de Poisson), on retient le stock qu'on aura au moins 8 fois sur 10. Une station est **en manque** si ce stock prudent passe sous le seuil de sécurité choisi par l'administration (1, 2 ou 3 véhicules par type) ; l'échéance est le premier moment où le risque apparaît (urgent si moins de 3 h). Une station a du **surplus** si elle garde le seuil + 1 au pire moment et au moins 4 véhicules tout de suite (elle ne devient jamais « bientôt vide »). Affectation : les échéances les plus proches d'abord, chaque manque servi par le surplus le plus proche du même type, à moins de 25 km ; au-delà, la ville conseille d'ajouter des véhicules (ou de réparer ceux en maintenance). Le bus, conduit par la ville, n'est pas concerné. « C'est fait » déplace le stock des deux stations dans une transaction, avec vérification du stock disponible ; un déplacement noté par erreur s'annule pendant 2 heures. L'IA rédige la feuille de route de l'équipe terrain à partir de l'ordre de tournée calculé (urgents d'abord, puis la station la plus proche) ; feuille de secours sans IA si elle est indisponible.

| Tâche | Fichiers | Durée |
|---|---|---|
| Projection heure par heure partagée entre la disponibilité citoyenne et le rééquilibrage (factorisation, requête des réservations limitée à la station), projection de tout le réseau | `mobilite/ia/prediction.py` | 1 h 30 |
| Diagnostic (estimation prudente par la loi de Skellam, creux, échéance, manque, surplus), affectation au surplus le plus proche (distance de haversine), manques non couverts, raisons en français, résumé | `mobilite/ia/reequilibrage.py` | 3 h |
| Feuille de route : ordre de tournée, consigne IA (noms et nombres recopiés, aucune étape ajoutée), cache de 30 min, feuille de secours sans IA | `mobilite/ia/reequilibrage.py`, `mobilite/views_ia.py` | 1 h |
| Modèle Deplacement (historique, proposé par l'IA ou non) et migration ; « C'est fait » (transaction, contrôle du stock) et annulation dans les 2 heures | `mobilite/models.py`, `migrations/0014_deplacement.py`, `mobilite/views.py`, `mobilite/urls.py` | 1 h 30 |
| Carte : déplacements en courbes animées avec flèche et nombre (urgent en orange), couleur des stations selon leur état, cadrage sur un déplacement ou une station | `frontend/components/StationMap.jsx`, `station-map.css` | 1 h 30 |
| Page « Rééquilibrage » : horizon et seuil de sécurité, chiffres clés, déplacements proposés (raison, nombre ajustable, « C'est fait »), manques sans station proche, feuille de route IA (effet d'écriture, copier), prévision par station avec courbes, historique avec annulation, « Comment le plan est calculé » ; entrées dans le menu et sur la page Mobilité | `frontend/pages/Admin/Reequilibrage.jsx`, `frontend/pages/Admin/Mobilite.jsx`, `frontend/layouts/AppShell.jsx`, `core/middleware.py` | 3 h |
| Tests : plans à 3, 12 et 24 h avec seuils 2 et 3, non-régression de la disponibilité citoyenne, feuille de route IA, « C'est fait » puis « Annuler » dans le navigateur (stock revenu à l'identique), captures ordinateur et mobile, corrections (fond de la feuille de route, débordement mobile, envoi en formulaire) | — | 1 h 30 |

### Étape 7 — Tri des véhicules proposés par l'IA (métier admin n° 2)

**Règles métier :** le citoyen qui propose des véhicules doit joindre une photo prise sur place. À l'envoi, l'IA (Gemini, vision) vérifie la photo : véhicule visible, type, nombre de véhicules visibles, état (bon, usé, abîmé, dangereux), problèmes visibles, vraie photo ou image trouvée sur internet. Les erreurs évidentes sont signalées tout de suite au citoyen, qui reprend sa photo : aucun véhicule, mauvais type ou image d'internet, ces deux derniers cas seulement si l'IA est sûre à au moins 60 %. Pour l'administration, la ville combine l'analyse avec ses données, selon le document « pannes » (section « Accepter un véhicule proposé », RAG) :
- besoin de la station : stock actuel du type et départs prévus sur 7 jours par le modèle de demande ;
- refus conseillé si la station a au moins 8 unités et 4 fois plus de stock que de départs par semaine, avec la station voisine en manque à proposer à la place ;
- fiabilité du citoyen : propositions acceptées ou refusées auparavant.

L'avis est « accepter », « à vérifier » ou « refus conseillé », avec ses raisons (validé, à surveiller, bloquant) et un motif de refus déjà rédigé pour le citoyen, que l'administrateur peut modifier. L'administrateur décide toujours. Si l'IA est indisponible ou le quota atteint à l'envoi, la proposition part quand même et l'administration peut lancer l'analyse plus tard. La photo est redressée et réduite (même traitement que pour les pannes) ; l'analyse est gardée 1 h pour ne pas rappeler l'IA si le formulaire est renvoyé.

| Tâche | Fichiers | Durée |
|---|---|---|
| Modèle Transport : photo et analyse de l'IA (migration) | `mobilite/models.py`, `migrations/0015_proposition_photo_ia.py` | 20 min |
| Analyse de la photo par Gemini (schéma JSON : type, nombre, état, problèmes, vraie photo), cache d'une heure, erreurs à signaler au citoyen | `mobilite/ia/propositions.py` | 1 h 30 |
| Avis de la ville : besoin de la station (stock et demande prévue sur 7 jours), station voisine en manque, fiabilité du citoyen, verdict, raisons et motif de refus rédigé | `mobilite/ia/propositions.py` | 2 h |
| Formulaire citoyen : photo obligatoire, vérification par l'IA avant l'envoi, message d'erreur sur la photo, conseils mis à jour | `mobilite/forms.py`, `mobilite/views.py`, `frontend/pages/Module/Form.jsx` | 1 h |
| Page admin des propositions : cartes avec photo, avis (accepter, à vérifier, refus conseillé), description de l'IA et confiance, raisons, station conseillée, filtres par avis, refus avec motif pré-rempli et modifiable, analyse à relancer ; tableau des propositions déjà traitées | `frontend/pages/Admin/Transports.jsx`, `frontend/components/CancelWithReason.jsx`, `mobilite/views.py`, `mobilite/urls.py` | 2 h 30 |
| Tests : 6 photos (vélos, trottinette, chaîne cassée, chat, place vide, mauvais type), formulaire citoyen dans le navigateur (photo refusée puis acceptée), 4 propositions et leurs avis, refus avec le motif de l'IA, captures ordinateur et mobile, nettoyage des données de test | — | 1 h 30 |

### Étape 8 — Maintenance prédictive (métier admin n° 3)

**Règles métier :** l'usure se mesure en kilomètres. Chaque panne signalée en fin de trajet est rattachée au type du véhicule et à la **station de départ**, où l'équipe peut le contrôler avant le prochain trajet. Ce choix a été mesuré : rattachée à la station d'arrivée, la prévision ne fait pas mieux que le hasard. Le calcul :
- taux de pannes au km de chaque type sur le réseau, les mois récents comptant davantage (demi-vie de 90 jours) ; faute d'historique, le scooter prend le taux de la trottinette (électrique, mêmes pannes) ;
- taux de chaque station par estimation bayésienne (loi Gamma-Poisson) : ses pannes et ses km, complétés par 4 pannes « fictives » au taux du réseau ;
- usage de la semaine : départs prévus par le modèle de demande × km moyen d'un trajet depuis la station ;
- pannes attendues λ = taux × km prévus ; risque d'au moins une panne en 7 jours = 1 − e^(−λ) ; risque élevé à partir de 35 %, moyen à partir de 15 % (« à réviser cette semaine ») ;
- problèmes probables : répartition des problèmes du type sur le réseau, ajustée par ceux de la station.

Autres règles :
- **Pannes à répétition** : sur 60 jours, au moins 3 pannes du même problème dans une station, bien plus que ne le prévoit le taux du réseau (test de Poisson, p < 5 %). Une piste de cause est donnée (débris sur la piste, câbles mal réglés, recharge…).
- **Pièces à prévoir** : de quoi couvrir les pannes attendues de chaque problème 8 fois sur 10 (quantile de la loi de Poisson).
- **« Révision faite »** : l'administrateur indique combien de véhicules étaient en mauvais état ; ils passent en maintenance (non réservables) dans une transaction. La ligne révisée sort de la liste pendant 7 jours. La révision s'annule pendant 2 heures. Les véhicules trouvés en mauvais état sont comptés comme « pannes évitées ».
- **Ordre de travail** : l'IA le rédige à partir de la prévision et des fiches techniques (RAG, document « pannes », sections « Révision préventive » et « Pannes à répétition » ajoutées). Il est gardé 1 h, avec un ordre de secours sans IA.
- **Contrôle sur le passé** : chaque semaine des 16 dernières, la prévision est refaite avec les seules données d'avant et comparée aux pannes signalées. Résultat : 20,2 pannes prévues pour 15 signalées. Le tiers des lignes le plus à risque a reçu 47 % des pannes (33 % au hasard), AUC 0,62. Le volume est bien prévu, le classement est utile mais encore imprécis, faute de pannes dans l'historique.

| Tâche | Fichiers | Durée |
|---|---|---|
| Modèle de risque : historique km et pannes, taux du réseau avec demi-vie, estimation bayésienne par station, usage prévu par le modèle de demande (secours : 4 dernières semaines), risque, problèmes probables, raisons en français | `mobilite/ia/maintenance.py` | 3 h |
| Pannes à répétition (test de Poisson, pistes de cause), pièces à prévoir (quantile 80 %) | `mobilite/ia/maintenance.py` | 1 h |
| Contrôle sur le passé (prévision semaine par semaine, AUC, part captée par le tiers le plus à risque), choix mesurés : rattachement au départ et non à l'arrivée, nombre de pannes fictives, demi-vie | `mobilite/ia/maintenance.py` | 1 h 30 |
| Ordre de travail IA (consigne, fiches techniques par RAG, cache 1 h, secours sans IA) ; sections « Révision préventive » et « Pannes à répétition » ajoutées au document « pannes » et réindexées | `mobilite/ia/maintenance.py`, `mobilite/views_ia.py`, `mobilite/ia/connaissances/pannes.md` | 1 h |
| Modèle Revision et migration ; « Révision faite » (véhicules en mauvais état mis en maintenance, transaction) et annulation dans les 2 heures | `mobilite/models.py`, `migrations/0016_revision.py`, `mobilite/views.py`, `mobilite/urls.py` | 1 h |
| Page « Maintenance prédictive » : chiffres clés, carte colorée par risque, cartes « à réviser » (anneau de risque, problèmes à contrôler, raisons, révision), pannes à répétition, pièces à prévoir, ordre de travail IA, pannes à réparer, tout le parc, graphique prévues/signalées, historique avec annulation, « Comment le risque est calculé » ; entrées dans le menu et sur la page Mobilité | `frontend/pages/Admin/Maintenance.jsx`, `frontend/pages/Admin/Mobilite.jsx`, `frontend/layouts/AppShell.jsx`, `core/middleware.py` | 3 h |
| Composants communs aux pages IA de l'administration (choix à bascule, chiffre clé, compteur, texte rédigé par l'IA) ; graphique à barres groupées adapté au mobile | `frontend/components/IaKit.jsx`, `frontend/components/Charts.jsx`, `frontend/pages/Admin/Reequilibrage.jsx` | 1 h |
| Tests : prévision sur les données réelles, comparaison des variantes sur 20 semaines, ordre de travail IA, « Révision faite » puis « Annuler » dans le navigateur (stock revenu à l'identique), captures ordinateur et mobile, correction du débordement mobile | — | 1 h 30 |

### Étape 9 — Bilan écologique IA et nouveaux emplacements (métier admin n° 4)

**Règles métier :** deux aides à la décision pour le conseil municipal.

**1. Où ouvrir les prochaines stations.** Les candidats sont des lieux réels qui attirent du monde, tirés d'OpenStreetMap (gares, universités et écoles, hôpitaux, centres commerciaux et marchés, plages, sites touristiques) dans un rayon de 4 km autour des stations existantes. Ils sont téléchargés une fois (`manage.py importer_lieux`, 290 lieux) : la page ne dépend pas d'un service extérieur. Chaque lieu est noté sur 100 :
- **axe fréquenté (35 points)** : le lieu est à moins de 1 km d'un trajet de plus de 3 km entre deux stations, hors des bouts (entre 15 % et 85 % du trajet) ; points proportionnels aux trajets de l'axe sur 90 jours ;
- **demande du secteur (20)** : trajets des stations à moins de 2,5 km, les plus proches comptant davantage ;
- **couverture (20)** : à moins de 500 m d'une station, le lieu est écarté ; 6 points jusqu'à 800 m (déjà couvert à pied), 14 jusqu'à 1,5 km, 20 au-delà (zone mal desservie) ;
- **lieu attractif (15)** : gare 15, université 13, hôpital 12, commerce 11, plage 10, tourisme 9 ;
- **habitants (10)** : habitants inscrits dans le quartier du lieu.

Les 5 meilleurs sont retenus, à au moins 1,5 km les uns des autres, pour que leurs zones de marche ne se chevauchent pas. Le premier stock conseillé reprend la taille médiane d'une station (10 véhicules), réparti selon les véhicules utilisés sur les axes servis (au moins 2 par type retenu). « Créer cette station » ouvre le formulaire d'ajout déjà rempli (nom, repère, position).

**2. Rapport au conseil rédigé par l'IA.** À partir du bilan du mois, l'IA rédige une note en 5 parties : En bref, Les chiffres, Ce qui évolue, Où ouvrir de nouvelles stations, Proposition au conseil. Règles :
- le mois en cours est comparé **à date égale** (du 1er au même jour du mois précédent), avec une projection « à ce rythme » sur le mois entier, calculée par la ville et non par l'IA ;
- on parle toujours de « CO₂ évité », jamais d'« émissions » ; seule une baisse est « à surveiller » ;
- **garde-fou contre les chiffres inventés** : chaque nombre du texte doit figurer dans les données envoyées (arrondis admis). Sinon l'IA recommence une fois avec la liste des nombres fautifs, puis la ville utilise un rapport sans IA. Le même garde-fou protège la feuille de route du rééquilibrage et l'ordre de travail de la maintenance ;
- le rapport est gardé 6 h ; il se copie et s'imprime (mise en page dédiée à l'impression).

| Tâche | Fichiers | Durée |
|---|---|---|
| Import des lieux OpenStreetMap : zones de recherche autour des stations, une petite requête par type de lieu, trois serveurs publics avec nouvel essai, résultats partiels gardés, commande `importer_lieux` | `mobilite/ia/lieux.py`, `mobilite/management/commands/importer_lieux.py`, `mobilite/ia/donnees/lieux_osm.json` | 2 h |
| Notation des emplacements : axes de plus de 3 km, demande du secteur, couverture, poids des lieux, habitants, choix des 5 meilleurs espacés de 1,5 km, stock conseillé, raisons en français | `mobilite/ia/emplacements.py` | 3 h |
| Page « Nouvelles stations » : chiffres clés, carte (stations, axes, emplacements numérotés), cartes d'emplacement (anneau de note, critères, raisons, stock), « Voir sur la carte », « Créer cette station » avec formulaire pré-rempli, « Comment les emplacements sont notés » ; entrée dans le menu | `frontend/pages/Admin/Emplacements.jsx`, `frontend/pages/Mobilite/StationForm.jsx`, `mobilite/views.py`, `mobilite/urls.py`, `core/middleware.py`, `frontend/layouts/AppShell.jsx` | 3 h |
| Comparaison à date égale du mois en cours et projection en fin de mois ; aperçu des emplacements sur le bilan | `mobilite/ia/rapport.py`, `mobilite/views.py`, `frontend/pages/Admin/Bilan.jsx` | 1 h 30 |
| Rapport au conseil : consigne, données, rapport de secours sans IA, cache 6 h ; affichage par sections, copie, impression | `mobilite/ia/rapport.py`, `mobilite/views_ia.py`, `frontend/pages/Admin/Bilan.jsx`, `frontend/app.css` | 2 h |
| Garde-fou contre les chiffres inventés (relevé des nombres, nouvel essai, secours), branché sur le rapport, la feuille de route et l'ordre de travail | `mobilite/ia/verification.py`, `mobilite/ia/reequilibrage.py`, `mobilite/ia/maintenance.py` | 1 h |
| Tests : rapports de novembre et de décembre (projection inventée et mot « émissions » corrigés), notation sur les 290 lieux, formulaire pré-rempli, captures ordinateur et mobile, infobulles des graphiques ancrées vers l'intérieur au bord de l'écran | — | 1 h 30 |
