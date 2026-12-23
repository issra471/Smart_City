"""Assistant de mobilité : le citoyen écrit sa demande, l'IA trouve le trajet et pré-remplit la réservation.

L'IA ne réserve jamais elle-même : proposer_reservation vérifie la demande et renvoie une proposition,
que le citoyen valide dans le formulaire habituel (mêmes contrôles que d'habitude).
"""
from datetime import datetime
from math import asin, cos, radians, sin, sqrt

import requests
from django.core.cache import cache
from django.utils import timezone

from ..models import Alerte, Reservation, Station, Transport
from ..stats import CO2_ARBRE_PAR_AN, DETOUR, EMISSION, ESSENCE_L_PAR_KM, JOURS, co2_evite, km_trajet
from . import rag, service

VITESSE = {"velo": 15, "trottinette": 20, "scooter": 35, "bus": 30}  # km/h, comme frontend/lib/alertes.js
TYPES = dict(Transport.TYPES)
HISTORIQUE_MAX = 12  # messages gardés de la conversation
TAILLE_MAX = 1000  # caractères par message du citoyen


def _km(lat1, lng1, lat2, lng2):
    h = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lng2 - lng1) / 2) ** 2
    return 12742 * asin(sqrt(h))


def _distance_au_segment_m(alerte, a, b):
    """Distance (m) entre le centre d'une alerte et la ligne droite a -> b, sur un plan local."""
    lat0 = alerte.latitude
    xy = lambda lat, lng: (lng * 111320 * cos(radians(lat0)), lat * 110540)
    p, s, e = xy(alerte.latitude, alerte.longitude), xy(a.latitude, a.longitude), xy(b.latitude, b.longitude)
    dx, dy = e[0] - s[0], e[1] - s[1]
    t = max(0, min(1, ((p[0] - s[0]) * dx + (p[1] - s[1]) * dy) / (dx * dx + dy * dy))) if dx or dy else 0
    return sqrt((p[0] - s[0] - t * dx) ** 2 + (p[1] - s[1] - t * dy) ** 2)


def _station(pk):
    try:
        return Station.objects.get(pk=int(pk))
    except (Station.DoesNotExist, TypeError, ValueError):
        return None


LONGUE_DISTANCE_KM = 15  # au-delà, ni vélo ni trottinette
ECART_ACCEPTABLE_MIN = 10  # minutes de plus acceptées pour un véhicule plus écologique
SENSIBLES_PLUIE = {"velo", "trottinette"}


def recommander(vehicules, km, il_pleut):
    """Règle métier du véhicule conseillé (calculée ici, pas par l'IA, pour qu'elle soit exacte) :
    1. au-delà de 15 km, on écarte vélo et trottinette ; sous la pluie aussi (glissant), s'il reste une autre option ;
    2. parmi les véhicules restants, on garde ceux qui arrivent au plus 10 minutes après le plus rapide ;
    3. on choisit celui qui évite le plus de CO₂."""
    if not vehicules:
        return None
    candidats, raisons = list(vehicules), []
    if km > LONGUE_DISTANCE_KM and any(v["type"] not in SENSIBLES_PLUIE for v in candidats):
        candidats = [v for v in candidats if v["type"] not in SENSIBLES_PLUIE]
        raisons.append(f"trajet long ({round(km)} km) : vélo et trottinette écartés")
    if il_pleut and any(v["type"] not in SENSIBLES_PLUIE for v in candidats):
        candidats = [v for v in candidats if v["type"] not in SENSIBLES_PLUIE]
        raisons.append("pluie : vélo et trottinette écartés (sol glissant)")
    plus_rapide = min(v["minutes"] for v in candidats)
    proches = [v for v in candidats if v["minutes"] <= plus_rapide + ECART_ACCEPTABLE_MIN]
    choix = max(proches, key=lambda v: (v["co2_evite_kg_par_personne"], -v["minutes"]))
    if choix["minutes"] > plus_rapide:
        raisons.append(f"{choix['minutes'] - plus_rapide} min de plus que le plus rapide, mais plus de CO₂ évité")
    elif len(proches) > 1:
        raisons.append("le plus rapide et le plus écologique parmi les options proches")
    return {"type": choix["type"], "libelle": choix["libelle"], "minutes": choix["minutes"], "co2_evite_kg_par_personne": choix["co2_evite_kg_par_personne"], "raisons": raisons}


class Outils:
    """Fonctions que l'IA peut appeler, dans le contexte d'un citoyen connecté."""

    def __init__(self, user, position=None):
        self.user = user
        self.position = position  # {"lat", "lng"} si le citoyen a partagé sa position
        self.proposition = None
        self.carte = None  # {"rayon_km", "stations": [ids]} : cercle à dessiner sur la carte du citoyen

    def definitions(self):
        sans_param = {"type": "object", "properties": {}}
        trajet = {
            "type": "object",
            "properties": {"depart_id": {"type": "integer"}, "arrivee_id": {"type": "integer"}},
            "required": ["depart_id", "arrivee_id"],
        }
        return {
            "lister_stations": (
                "Liste toutes les stations avec leur identifiant, leur adresse et les véhicules disponibles par type"
                " (et la distance au citoyen s'il a partagé sa position). À appeler avant de choisir une station.",
                sans_param,
                self.lister_stations,
            ),
            "estimer_trajet": (
                "Pour un trajet entre deux stations : distance, durée de chaque véhicule disponible au départ"
                " (retards des alertes de circulation compris), alertes sur le parcours et CO₂ évité par rapport à une voiture.",
                trajet,
                self.estimer_trajet,
            ),
            "stations_autour_de_moi": (
                "Stations dans un rayon (km) autour de la position du citoyen, de la plus proche à la plus lointaine,"
                " avec leurs véhicules disponibles. Affiche aussi ce cercle sur la carte du citoyen.",
                {"type": "object", "properties": {"rayon_km": {"type": "number", "description": "entre 0.5 et 50, 3 par défaut"}}},
                self.stations_autour_de_moi,
            ),
            "meteo": ("Météo actuelle à la position du citoyen (ou à Tunis s'il ne l'a pas partagée) : température, pluie, vent.", sans_param, self.meteo),
            "mon_bilan": (
                "Bilan écologique personnel du citoyen à partir de ses trajets terminés : nombre de trajets, km parcourus,"
                " CO₂ évité, essence économisée, équivalent en arbres, ce mois-ci et le mois dernier, détail par véhicule,"
                " badges gagnés, badges à gagner et ce qu'il reste pour le prochain badge.",
                sans_param,
                self.mon_bilan,
            ),
            "disponibilite_prevue": (
                "Prévision par la ville (modèle entraîné sur l'historique des trajets) du nombre de véhicules qui resteront"
                " dans une station à une date et heure futures (jusqu'à 7 jours), par type : nombre prévu, fourchette,"
                " niveau (large, juste, rupture) et affluence de l'heure (calme, normale, forte = heure de pointe)."
                " quand au format AAAA-MM-JJTHH:MM, heure locale de Tunis.",
                {
                    "type": "object",
                    "properties": {"station_id": {"type": "integer"}, "quand": {"type": "string"}, "type": {"type": "string", "enum": list(TYPES)}},
                    "required": ["station_id", "quand"],
                },
                self.disponibilite_prevue,
            ),
            "mes_reservations": ("Réservations à venir et trajets en cours du citoyen.", sans_param, self.mes_reservations),
            "proposer_reservation": (
                "Vérifie une réservation et la prépare dans le formulaire du citoyen, qui la confirmera lui-même."
                " date_depart au format AAAA-MM-JJTHH:MM, heure locale de Tunis.",
                {
                    "type": "object",
                    "properties": {
                        "depart_id": {"type": "integer"},
                        "arrivee_id": {"type": "integer"},
                        "type": {"type": "string", "enum": list(TYPES)},
                        "date_depart": {"type": "string"},
                        "nombre": {"type": "integer"},
                    },
                    "required": ["depart_id", "arrivee_id", "type", "date_depart", "nombre"],
                },
                self.proposer_reservation,
            ),
        }

    def lister_stations(self):
        stock = {}
        for t in Transport.stock():
            stock.setdefault(t.station_id, {})[TYPES[t.type]] = t.unites_disponibles
        out = []
        for s in Station.objects.all():
            st = {"id": s.pk, "nom": s.nom, "adresse": s.adresse, "vehicules_disponibles": stock.get(s.pk, {})}
            if self.position:
                st["distance_km_du_citoyen"] = round(_km(self.position["lat"], self.position["lng"], s.latitude, s.longitude), 1)
            out.append(st)
        if self.position:
            out.sort(key=lambda s: s["distance_km_du_citoyen"])
        return {"stations": out}

    def estimer_trajet(self, depart_id, arrivee_id):
        a, b = _station(depart_id), _station(arrivee_id)
        if not a or not b:
            return {"erreur": "Station inconnue : appelle lister_stations pour avoir les identifiants."}
        if a == b:
            return {"erreur": "Le départ et l'arrivée doivent être deux stations différentes."}
        km = _km(a.latitude, a.longitude, b.latitude, b.longitude) * DETOUR
        alertes = [x for x in Alerte.actives() if _distance_au_segment_m(x, a, b) <= x.rayon]
        vehicules = []
        for t in Transport.stock().filter(station=a, unites_disponibles__gt=0):
            retard = sum(x.retard(t.type) for x in alertes)
            vehicules.append({
                "type": t.type,
                "libelle": t.get_type_display(),
                "disponibles": t.unites_disponibles,
                "minutes": max(1, round(km / VITESSE[t.type] * 60)) + retard,
                "retard_alertes_min": retard,
                "co2_evite_kg_par_personne": round(km * (EMISSION["voiture"] - EMISSION[t.type]), 2),
            })
        vehicules.sort(key=lambda v: v["minutes"])
        conseil = recommander(vehicules, km, self.meteo().get("il_pleut", False))
        return {
            "depart": a.nom,
            "arrivee": b.nom,
            "distance_km": round(km, 1),
            "vehicules_disponibles_au_depart": vehicules,
            "vehicule_conseille": conseil,
            "alertes_sur_le_parcours": [{"type": x.get_type_display(), "niveau": x.get_niveau_display()} for x in alertes],
        }

    def stations_autour_de_moi(self, rayon_km=3):
        if not self.position:
            return {"erreur": "Position non partagée : demande au citoyen d'appuyer sur le bouton de localisation 📍."}
        try:
            rayon = min(50.0, max(0.5, float(rayon_km)))
        except (TypeError, ValueError):
            rayon = 3.0
        toutes = self.lister_stations()["stations"]  # déjà triées par distance
        dedans = [s for s in toutes if s["distance_km_du_citoyen"] <= rayon]
        self.carte = {"rayon_km": rayon, "stations": [s["id"] for s in dedans]}
        if not dedans:
            return {"rayon_km": rayon, "stations": [], "station_la_plus_proche": toutes[0] if toutes else None}
        return {"rayon_km": rayon, "stations": dedans}

    def meteo(self):
        lat, lng = (round(self.position["lat"], 1), round(self.position["lng"], 1)) if self.position else (36.81, 10.18)
        cle = f"mobilite:meteo:{lat}:{lng}"
        if (m := cache.get(cle)) is None:
            try:
                r = requests.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={"latitude": lat, "longitude": lng, "current": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code", "timezone": "Africa/Tunis"},
                    timeout=6,
                )
                r.raise_for_status()
                c = r.json()["current"]
                m = {
                    "temperature_c": c["temperature_2m"],
                    "pluie_mm": c["precipitation"],
                    "il_pleut": c["precipitation"] > 0 or c["weather_code"] in range(51, 100),
                    "vent_kmh": c["wind_speed_10m"],
                }
            except (requests.RequestException, KeyError, ValueError):
                return {"erreur": "Météo indisponible pour le moment."}
            cache.set(cle, m, 15 * 60)
        return m

    def mon_bilan(self):
        trajets = list(Reservation.objects.filter(user=self.user, statut="terminee").select_related("depart", "arrivee", "transport"))
        if not trajets:
            return {"trajets_termines": 0, "message": "Le citoyen n'a encore terminé aucun trajet : son bilan commencera à son premier trajet, qui lui fera gagner le badge « Premier pas »."}
        now = timezone.localtime()
        mois = (now.year, now.month)
        precedent = (now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1)

        def total(rs):
            km = sum(km_trajet(r) for r in rs)
            return {"trajets": len(rs), "km": round(km, 1), "co2_evite_kg": round(sum(co2_evite(r) for r in rs), 2)}

        def du_mois(r, cle):
            d = timezone.localtime(r.debut or r.date_depart)
            return (d.year, d.month) == cle

        par_type = {}
        for r in trajets:
            par_type.setdefault(r.transport.get_type_display(), []).append(r)
        bilan = total(trajets)
        return {
            "trajets_termines": bilan["trajets"],
            "km_total": bilan["km"],
            "co2_evite_kg_total": bilan["co2_evite_kg"],
            "essence_economisee_litres": round(bilan["km"] * ESSENCE_L_PAR_KM, 1),
            "equivalent_arbres_pendant_un_an": round(bilan["co2_evite_kg"] / CO2_ARBRE_PAR_AN, 2),
            "ce_mois": total([r for r in trajets if du_mois(r, mois)]),
            "mois_dernier": total([r for r in trajets if du_mois(r, precedent)]),
            "par_vehicule": {t: total(rs) for t, rs in par_type.items()},
            "premier_trajet": timezone.localtime(min(r.debut or r.date_depart for r in trajets)).strftime("%d/%m/%Y"),
            **self._badges(),
        }

    def _badges(self):
        from ..badges import calculer_badges, prochain_badge, trajets_termines

        badges = calculer_badges(trajets_termines(self.user))
        p = prochain_badge(badges)
        return {
            "badges_gagnes": [b["nom"] for b in badges if b["gagne"]],
            "badges_a_gagner": [f"{b['nom']} ({b['but']}) : plus que {b['reste']} {b['unite']}" for b in badges if not b["gagne"]],
            "prochain_badge": f"{p['nom']} : plus que {p['reste']} {p['unite']}. Conseil : {p['conseil']}" if p else "Tous les badges sont gagnés.",
        }

    def mes_reservations(self):
        qs = Reservation.objects.filter(user=self.user, statut__in=["confirmee", "en_cours"], date_depart__gte=timezone.now() - Reservation.RETARD)
        return {
            "reservations": [
                {
                    "depart": r.depart.nom,
                    "arrivee": r.arrivee.nom,
                    "vehicule": r.transport.get_type_display(),
                    "nombre": r.nombre,
                    "date_depart": timezone.localtime(r.date_depart).strftime("%d/%m/%Y %H:%M"),
                    "statut": r.get_statut_display(),
                }
                for r in qs.select_related("depart", "arrivee", "transport").order_by("date_depart")[:10]
            ]
        }

    def disponibilite_prevue(self, station_id, quand, type=None):
        from . import prediction

        s = _station(station_id)
        if not s:
            return {"erreur": "Station inconnue."}
        try:
            t = timezone.make_aware(datetime.strptime(str(quand)[:16], "%Y-%m-%dT%H:%M"))
            previsions = prediction.prevoir_station(s, t)
        except (ValueError, TypeError) as exc:
            return {"erreur": str(exc) if "jours" in str(exc) or "passée" in str(exc) else "Date illisible : utilise le format AAAA-MM-JJTHH:MM."}
        out = [
            {
                "vehicule": p["type_label"],
                "disponibles_maintenant": p["actuel"],
                "prevu": p["prevu"],
                "fourchette": f"entre {p['bas']} et {p['haut']}",
                "niveau": p["niveau"],
                "affluence": p["affluence"],
            }
            for p in previsions
            if not type or p["type"] == type
        ]
        confiance = previsions[0]["confiance"] if previsions else "faible"
        return {
            "station": s.nom,
            "quand": t.strftime("%Y-%m-%dT%H:%M"),
            "previsions": out,
            "confiance": confiance,
            "remarque": "Station récente, peu d'historique : prévision approximative." if confiance == "faible" else "",
        }

    def proposer_reservation(self, depart_id, arrivee_id, type, date_depart, nombre):
        a, b = _station(depart_id), _station(arrivee_id)
        if not a or not b:
            return {"ok": False, "erreur": "Station inconnue."}
        if a == b:
            return {"ok": False, "erreur": "Le départ et l'arrivée doivent être différents."}
        try:
            quand = timezone.make_aware(datetime.strptime(date_depart[:16], "%Y-%m-%dT%H:%M"))
        except (ValueError, TypeError):
            return {"ok": False, "erreur": "Date illisible : utilise le format AAAA-MM-JJTHH:MM."}
        if quand <= timezone.now():
            return {"ok": False, "erreur": "La date de départ doit être dans le futur."}
        t = Transport.stock().filter(station=a, type=type).first()
        if not t or t.unites_disponibles == 0:
            return {"ok": False, "erreur": f"Pas de {TYPES.get(type, type).lower()} disponible à {a.nom}."}
        try:
            nombre = int(nombre)
        except (TypeError, ValueError):
            nombre = 1
        if nombre < 1 or nombre > t.unites_disponibles:
            return {"ok": False, "erreur": f"Choisis entre 1 et {t.unites_disponibles} unité(s)."}
        self.proposition = {
            "depart": a.pk,
            "depart_nom": a.nom,
            "arrivee": b.pk,
            "arrivee_nom": b.nom,
            "transport": t.pk,
            "type": t.type,
            "type_label": t.get_type_display(),
            "date_depart": timezone.localtime(quand).strftime("%Y-%m-%dT%H:%M"),
            "nombre": nombre,
        }
        return {"ok": True, "message": "Réservation préparée : le citoyen doit la vérifier et cliquer sur « Réserver la balade »."}


CONSIGNE = """Tu es l'assistant de mobilité écologique de la ville de Tunis (application Smart City).
Tu aides les citoyens à se déplacer entre les stations de vélos, trottinettes, scooters et bus électriques.

Nous sommes le {maintenant} (heure de Tunis).
{position}

Règles :
- Utilise toujours les fonctions pour les stations, le stock, les trajets, la météo et les réservations. N'invente jamais une station, un stock ou une durée.
- Pour un déplacement : lister_stations pour trouver les identifiants, estimer_trajet, puis recommande le véhicule le plus adapté (distance, durée, alertes, météo, CO₂ évité) en suivant les conseils des documents ci-dessous.
- Si le citoyen demande un véhicule précis (« un vélo »), respecte son choix s'il est disponible : réserve celui-là et mentionne seulement en une phrase l'alternative conseillée si elle est différente. Si son véhicule n'est pas disponible au départ, dis-le et propose le véhicule conseillé.
- Dès que tu connais le départ, l'arrivée, le véhicule et l'heure, appelle proposer_reservation tout de suite, sans demander de confirmation : le citoyen vérifie et confirme dans le formulaire.
- estimer_trajet renvoie vehicule_conseille, calculé par la ville (distance, pluie, durée, CO₂) : conseille toujours ce véhicule et explique ses raisons, sans refaire les calculs toi-même. Recopie les durées et les chiffres exactement.
- N'affiche jamais les identifiants techniques (id) : seulement les noms des stations.
- Si le citoyen veut réserver et que tu connais le départ, l'arrivée, le véhicule et l'heure, appelle proposer_reservation. S'il manque l'heure, demande-la (une seule question à la fois). Par défaut, nombre = 1.
- Si le citoyen a partagé sa position et ne précise pas son départ (« ma position », « près de moi », « d'ici »), prends la station la plus proche comme départ et dis-le. Pour « autour de moi », « près de moi » ou une question de disponibilité locale, appelle stations_autour_de_moi (le cercle s'affiche sur sa carte).
- Au-delà d'environ 15 km, le vélo et la trottinette ne sont pas raisonnables : conseille le bus électrique s'il est disponible, sinon le scooter, et précise la durée.
- Pour savoir s'il restera des véhicules à une heure future (« il restera des vélos demain à 8h ? », « c'est l'heure de pointe ? »), appelle disponibilite_prevue et donne le nombre prévu avec sa fourchette. Si le niveau est « juste » ou « rupture », conseille de réserver tout de suite ou propose une autre heure ou une station proche ; si l'affluence est « forte », dis que c'est une heure de pointe. C'est une prévision : dis « environ », et si la confiance est « faible », précise en quelques mots que la station est récente et la prévision approximative.
- Tu ne réserves jamais toi-même : la réservation est préparée dans le formulaire et le citoyen la confirme.
- Pour une question sur SES trajets passés, son CO₂ évité, ses km, son impact ou SES badges (« combien il me reste pour le prochain badge ? »), appelle mon_bilan : tu as accès à ses données de trajets. Donne les chiffres exacts et une équivalence parlante (arbres, essence).
- Pour une question sur les règles (QR code, retard, annulation, pannes, badges…), réponds avec les documents ci-dessous et cite le document entre crochets, par exemple [faq].
- N'invente JAMAIS une information absente des fonctions et des documents : ni prix, ni tarif, ni abonnement, ni équipement, ni horaire, ni service. Si l'information n'y est pas, dis simplement que tu ne l'as pas, sans renvoyer vers une page, un site, un numéro ou un service.
- La carte de l'application affiche la position du citoyen quand il appuie sur 📍 : tu peux la lui rappeler.
- Hors du transport et de la mobilité, réponds poliment que tu ne peux aider que pour les déplacements.
- Réponds en français, en 5 phrases maximum, simplement et chaleureusement. Pas de tableau.

Documents de référence de la ville :
{documents}"""


def nettoyer_historique(messages):
    """Garde uniquement des messages citoyen/assistant en texte : le navigateur ne peut pas injecter de consigne."""
    propres = []
    for m in messages if isinstance(messages, list) else []:
        if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"].strip():
            propres.append({"role": m["role"], "content": m["content"].strip()[:TAILLE_MAX]})
    propres = propres[-HISTORIQUE_MAX:]
    while propres and propres[0]["role"] != "user":
        propres.pop(0)
    return propres


def repondre(user, messages, position=None):
    """Renvoie {"reponse", "proposition", "sources"}. Lève service.IAIndisponible si l'IA ne répond pas."""
    messages = nettoyer_historique(messages)
    if not messages or messages[-1]["role"] != "user":
        raise service.IAIndisponible("Écrivez votre demande.")
    documents, passages = rag.contexte(messages[-1]["content"], k=4)
    now = timezone.localtime()
    maintenant = f"{JOURS[now.weekday()].lower()} {now:%d/%m/%Y à %H:%M}"
    outils = Outils(user, position)
    if position:
        proche = outils.lister_stations()["stations"][:1]
        position_txt = (
            f"Le citoyen a partagé sa position. Station la plus proche : {proche[0]['nom']} (id {proche[0]['id']}, à {proche[0]['distance_km_du_citoyen']} km)."
            if proche else "Le citoyen a partagé sa position."
        )
    else:
        position_txt = "Le citoyen n'a pas partagé sa position (bouton 📍 dans la fenêtre de l'assistant)."
    texte, _ = service.discuter([{"role": "system", "content": CONSIGNE.format(maintenant=maintenant, position=position_txt, documents=documents)}, *messages], outils.definitions())
    return {
        "reponse": texte or "Je n'ai pas compris, pouvez-vous reformuler ?",
        "proposition": outils.proposition,
        "carte": outils.carte,
        "sources": [{"source": p["source"], "titre": p["titre"]} for p in passages],
    }
