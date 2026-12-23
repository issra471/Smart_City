"""Lieux qui attirent du monde autour des stations (gares, universités, hôpitaux, plages…), tirés d'OpenStreetMap.

Ce sont les candidats pour une nouvelle station (document « emplacements » de la ville, section « Lieux à privilégier »).
Ils sont téléchargés une fois (« manage.py importer_lieux ») et gardés dans donnees/lieux_osm.json :
la page d'administration ne dépend pas d'un service extérieur. Données © les contributeurs d'OpenStreetMap (licence ODbL).
"""

import json
import math
import time
from pathlib import Path

FICHIER = Path(__file__).resolve().parent / "donnees" / "lieux_osm.json"
RAYON_KM = 4  # on cherche autour des stations existantes : le réseau s'étend de proche en proche
GROUPE_KM = 20  # stations à moins de 20 km l'une de l'autre : une seule zone de recherche
# Serveurs publics d'Overpass (OpenStreetMap) : le principal est souvent saturé, les miroirs prennent le relais.
SERVEURS = [
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]
ESSAIS = 2  # par serveur, avec une pause qui grandit entre deux essais

# (clé OpenStreetMap, valeurs acceptées, catégorie de la ville)
FILTRES = [
    ("railway", ("station", "halt"), "gare"),
    ("amenity", ("bus_station",), "gare"),
    ("amenity", ("university", "college"), "universite"),
    ("amenity", ("hospital",), "hopital"),
    ("shop", ("mall",), "commerce"),
    ("amenity", ("marketplace",), "commerce"),
    ("natural", ("beach",), "plage"),
    ("leisure", ("beach_resort",), "plage"),
    ("tourism", ("museum", "attraction"), "tourisme"),
]
CATEGORIES = {
    "gare": "Gare (train, TGM, bus)",
    "universite": "Université ou école",
    "hopital": "Hôpital",
    "commerce": "Centre commercial ou marché",
    "plage": "Plage",
    "tourisme": "Site touristique ou musée",
}


def _km(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _zones(stations):
    """Regroupe les stations proches et renvoie une zone rectangulaire (sud, ouest, nord, est) par groupe, marge comprise."""
    groupes = []
    for s in stations:
        proches = [g for g in groupes if any(_km(s.latitude, s.longitude, t.latitude, t.longitude) <= GROUPE_KM for t in g)]
        fusion = [s] + [t for g in proches for t in g]
        groupes = [g for g in groupes if g not in proches] + [fusion]
    zones = []
    for g in groupes:
        lat = [s.latitude for s in g]
        lng = [s.longitude for s in g]
        dlat = RAYON_KM / 111.0
        dlng = RAYON_KM / (111.0 * math.cos(math.radians(sum(lat) / len(lat))))
        zones.append((min(lat) - dlat, min(lng) - dlng, max(lat) + dlat, max(lng) + dlng))
    return zones


def _filtre(cle, valeurs):
    return f'["{cle}"="{valeurs[0]}"]' if len(valeurs) == 1 else f'["{cle}"~"^({"|".join(valeurs)})$"]'


def _requete(zone, cle, valeurs):
    s, o, n, e = zone
    return f'[out:json][timeout:50];nwr{_filtre(cle, valeurs)}["name"]({s:.4f},{o:.4f},{n:.4f},{e:.4f});out center tags;'


def _interroger(requete):
    """Envoie une requête Overpass au premier serveur qui répond. Renvoie la liste des éléments."""
    import requests

    erreur = None
    for serveur in SERVEURS:  # les serveurs publics sont souvent saturés : on essaie le suivant
        for essai in range(ESSAIS):
            try:
                r = requests.get(serveur, params={"data": requete}, timeout=60, headers={"User-Agent": "smartcity-mobilite/1.0 (projet scolaire)"})
                r.raise_for_status()
                return r.json()["elements"]  # une page HTML (serveur en panne) lève une erreur ici
            except (requests.RequestException, ValueError, KeyError) as exc:
                erreur = exc
                time.sleep(2 * (essai + 1))
    raise RuntimeError(f"OpenStreetMap ne répond pas ({type(erreur).__name__}). Réessayez plus tard.")


def _categorie(tags):
    for cle, valeurs, cat in FILTRES:
        if tags.get(cle) in valeurs:
            return cat
    return None


def importer(stations):
    """Télécharge les lieux autour des stations et les enregistre. Renvoie (nombre de lieux gardés, catégories en échec)."""
    import truststore

    truststore.inject_into_ssl()  # le réseau inspecte le HTTPS : on fait vérifier les certificats par Windows
    elements, echecs = [], []
    for zone in _zones(stations):
        for cle, valeurs, cat in FILTRES:  # une petite requête par type de lieu : les serveurs publics refusent les grosses
            try:
                elements += _interroger(_requete(zone, cle, valeurs))
            except RuntimeError:
                echecs.append(CATEGORIES[cat])  # on garde ce qui a marché ; relancer la commande complète le reste
            time.sleep(1)  # politesse envers le service gratuit
    if not elements:
        raise RuntimeError("OpenStreetMap ne répond pas. Réessayez plus tard.")

    lieux, vus = [], set()
    for e in elements:
        tags = e.get("tags", {})
        nom = tags.get("name:fr") or tags.get("name:en") or tags.get("name")
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lng = e.get("lon") or e.get("center", {}).get("lon")
        cat = _categorie(tags)
        if not nom or lat is None or cat is None:
            continue
        # on ne garde que ce qui est à moins de RAYON_KM d'une station existante
        if min(_km(lat, lng, s.latitude, s.longitude) for s in stations) > RAYON_KM:
            continue
        cle = (nom.lower(), round(lat, 3), round(lng, 3))
        if cle in vus:
            continue
        vus.add(cle)
        lieux.append({"id": f"{e['type'][0]}{e['id']}", "nom": nom, "categorie": cat, "lat": round(lat, 6), "lng": round(lng, 6)})
    FICHIER.parent.mkdir(exist_ok=True)
    FICHIER.write_text(json.dumps({"source": "© les contributeurs d'OpenStreetMap (ODbL)", "lieux": sorted(lieux, key=lambda x: x["nom"])}, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(lieux), sorted(set(echecs))


def charger():
    if not FICHIER.exists():
        return []
    return json.loads(FICHIER.read_text(encoding="utf-8"))["lieux"]
