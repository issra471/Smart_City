"""Nouveaux emplacements de stations (sprint 3, administration) : où ouvrir les prochaines stations.

Les candidats sont des lieux réels qui attirent du monde (gares, universités, hôpitaux, plages…, tirés d'OpenStreetMap,
voir lieux.py), à moins de 4 km d'une station existante. Chacun est noté sur 100 selon les critères du document
« emplacements » de la ville (RAG) :
- Axe fréquenté (35 pts) : le lieu est sur le chemin entre deux stations éloignées de plus de 3 km (à moins de 1 km de la
  ligne droite, ni trop près d'un bout) ; points proportionnels aux trajets de l'axe sur 90 jours. Une station intermédiaire
  raccourcit la marche de ceux qui habitent ou travaillent entre les deux.
- Demande du secteur (20 pts) : trajets partis ou arrivés sur 90 jours aux stations à moins de 2,5 km, les plus proches
  comptant davantage.
- Couverture (20 pts) : distance à la station la plus proche. Moins de 500 m : exclu (les deux stations se feraient
  concurrence) ; 500 à 800 m : déjà couvert à pied ; 800 m à 1,5 km : à moitié couvert ; plus de 1,5 km : mal desservi.
- Lieu (15 pts) : gare 15, université 13, hôpital 12, centre commercial ou marché 11, plage 10, site touristique 9.
- Habitants (10 pts) : le lieu est dans un quartier de la ville ; points proportionnels aux habitants inscrits qui le suivent.
On garde les meilleurs, à plus de 1 km les uns des autres. Pour chacun : trajets concernés, véhicules les plus demandés sur
l'axe ou dans le secteur, et un premier stock (taille médiane d'une station du réseau, répartie selon ces véhicules).
"""

import math
from collections import Counter
from datetime import timedelta
from statistics import median

from django.db.models import Count
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode

from core.models import Quartier
from mobilite.models import Reservation, Station, Transport
from . import lieux
from .reequilibrage import NOMS, km, vehicules

FENETRE = timedelta(days=90)
AXE_MIN_KM = 3  # une station intermédiaire n'a de sens qu'entre deux stations éloignées
AXE_LARGEUR_KM = 1
AXE_BOUTS = 0.15  # ni dans les 15 % du trajet près d'un bout : là, la station existante suffit
SECTEUR_KM = 2.5
MIN_KM = 0.5
COUVERT_KM, MAL_DESSERVI_KM = 0.8, 1.5
POINTS = {"axe": 35, "secteur": 20, "couverture": 20, "lieu": 15, "habitants": 10}
POIDS_LIEU = {"gare": 15, "universite": 13, "hopital": 12, "commerce": 11, "plage": 10, "tourisme": 9}
ESPACEMENT_KM = 1.5  # deux zones de marche (≈ 750 m autour de chaque station) qui ne se chevauchent pas
NOMBRE = 5
TYPES = ("velo", "trottinette", "scooter")  # le bus suit ses lignes : pas de bus dans une nouvelle station
PART_MIN = 0.2  # un type de véhicule est conseillé s'il fait au moins 20 % des trajets concernés


def _nb(x, d=1):
    return f"{x:.{d}f}".rstrip("0").rstrip(".").replace(".", ",") if d else str(round(x))


def _point(s):
    return {"id": s.pk, "name": s.nom, "lat": s.latitude, "lng": s.longitude}


class _P:
    """Point (latitude, longitude) qui se mesure comme une station."""

    def __init__(self, lat, lng):
        self.latitude, self.longitude = lat, lng


def _segment(p, a, b):
    """Distance (km) du point p à la ligne droite a-b, et position t de sa projection (0 en a, 1 en b)."""
    lat0 = math.radians((a.latitude + b.latitude) / 2)

    def xy(q):
        return q.longitude * 111.32 * math.cos(lat0), q.latitude * 110.57

    (px, py), (ax, ay), (bx, by) = xy(p), xy(a), xy(b)
    dx, dy = bx - ax, by - ay
    longueur2 = dx * dx + dy * dy
    t = ((px - ax) * dx + (py - ay) * dy) / longueur2 if longueur2 else 0
    t_borne = min(1, max(0, t))
    return math.hypot(px - (ax + t_borne * dx), py - (ay + t_borne * dy)), t


def _demande(maintenant):
    """Trajets (réservations non annulées) des 90 derniers jours : par axe (paire de stations) et par station."""
    axes, par_station = {}, Counter()
    types_axe, types_station = {}, {}
    for r in Reservation.objects.exclude(statut="annulee").filter(date_depart__gte=maintenant - FENETRE, date_depart__lte=maintenant).select_related("transport"):
        if r.depart_id == r.arrivee_id:
            continue
        paire = tuple(sorted((r.depart_id, r.arrivee_id)))
        axes[paire] = axes.get(paire, 0) + 1
        types_axe.setdefault(paire, Counter())[r.transport.type] += r.nombre
        for s in (r.depart_id, r.arrivee_id):
            par_station[s] += 1
            types_station.setdefault(s, Counter())[r.transport.type] += r.nombre
    return axes, types_axe, par_station, types_station


def _taille_station():
    """Taille médiane d'une station du réseau (vélos, trottinettes et scooters, réparations comprises)."""
    tailles = Counter()
    for t in Transport.stock().filter(type__in=TYPES):
        tailles[t.station_id] += t.unites_disponibles + t.en_maintenance
    return max(6, round(median(tailles.values()))) if tailles else 10


def _stock_conseille(types, taille):
    """Premier stock : la taille d'une station moyenne, répartie selon les véhicules demandés (au moins 2 de chaque)."""
    utiles = Counter({t: n for t, n in types.items() if t in TYPES})
    total = sum(utiles.values())
    if not total:
        return [{"type": "velo", "nombre": taille}]
    parts = [(t, n / total) for t, n in utiles.most_common() if n / total >= PART_MIN] or [(utiles.most_common(1)[0][0], 1.0)]
    somme = sum(p for _, p in parts)
    stock = [{"type": t, "nombre": max(2, round(taille * p / somme))} for t, p in parts]
    return stock


def _texte_stock(stock):
    morceaux = [vehicules(x["type"], x["nombre"]) for x in stock]
    return morceaux[0] if len(morceaux) == 1 else ", ".join(morceaux[:-1]) + " et " + morceaux[-1]


def analyse():
    """Emplacements conseillés pour de nouvelles stations (dict prêt pour la page d'administration)."""
    maintenant = timezone.now()
    candidats = lieux.charger()
    stations = list(Station.objects.all())
    if not candidats or not stations:
        return {"disponible": False, "recommandations": [], "axes": [], "stations": [_point(s) for s in stations]}
    par_id = {s.pk: s for s in stations}
    axes, types_axe, par_station, types_station = _demande(maintenant)
    longs = {paire: n for paire, n in axes.items() if km(par_id[paire[0]], par_id[paire[1]]) > AXE_MIN_KM}
    max_axe = max(longs.values(), default=0)
    quartiers = list(Quartier.objects.annotate(n=Count("habitants")))
    max_habitants = max((q.n for q in quartiers), default=0)
    from core.models import distance_m

    notes, exclus = [], 0
    for lieu in candidats:
        p = _P(lieu["lat"], lieu["lng"])
        distances = sorted(((km(p, s), s) for s in stations), key=lambda x: x[0])
        d_min, proche = distances[0]
        if d_min < MIN_KM:
            exclus += 1
            continue

        servis = []
        for paire, n in longs.items():
            a, b = par_id[paire[0]], par_id[paire[1]]
            ecart, t = _segment(p, a, b)
            if ecart <= AXE_LARGEUR_KM and AXE_BOUTS <= t <= 1 - AXE_BOUTS:
                servis.append((n, a, b))
        trajets_axe = sum(n for n, _, _ in servis)

        secteur = [(d, s) for d, s in distances if d <= SECTEUR_KM]
        activite = sum(par_station[s.pk] * (1 - d / SECTEUR_KM) for d, s in secteur)

        couverture = POINTS["couverture"] if d_min > MAL_DESSERVI_KM else 14 if d_min > COUVERT_KM else 6
        dedans = [(distance_m(q.latitude, q.longitude, p.latitude, p.longitude), q) for q in quartiers]
        dedans = [(d, q) for d, q in dedans if d <= q.rayon]
        quartier = min(dedans, key=lambda x: x[0])[1] if dedans else None

        notes.append(
            {
                "lieu": lieu,
                "p": p,
                "d_min": d_min,
                "proche": proche,
                "servis": sorted(servis, key=lambda x: -x[0]),
                "trajets_axe": trajets_axe,
                "secteur": secteur,
                "activite": activite,
                "couverture": couverture,
                "quartier": quartier,
            }
        )

    max_activite = max((x["activite"] for x in notes), default=0)
    for x in notes:
        x["criteres"] = {
            "axe": min(POINTS["axe"], POINTS["axe"] * x["trajets_axe"] / max_axe) if max_axe else 0,  # plusieurs axes : plafonné
            "secteur": POINTS["secteur"] * x["activite"] / max_activite if max_activite else 0,
            "couverture": x["couverture"],
            "lieu": POIDS_LIEU.get(x["lieu"]["categorie"], 8),
            "habitants": POINTS["habitants"] * x["quartier"].n / max_habitants if x["quartier"] and max_habitants else 0,
        }
        x["score"] = sum(x["criteres"].values())
    notes.sort(key=lambda x: -x["score"])

    choisis = []
    for x in notes:
        if all(km(x["p"], c["p"]) >= ESPACEMENT_KM for c in choisis):
            choisis.append(x)
        if len(choisis) == NOMBRE:
            break

    taille = _taille_station()
    recommandations = [_recommandation(i, x, par_station, types_axe, types_station, taille) for i, x in enumerate(choisis, 1)]
    axes_carte = sorted(longs.items(), key=lambda x: -x[1])[:6]
    return {
        "disponible": True,
        "calcule_le": timezone.localtime(maintenant).isoformat(),
        "fenetre_jours": FENETRE.days,
        "lieux_etudies": len(candidats),
        "exclus": exclus,
        "recommandations": recommandations,
        "axes": [
            {"id": f"{a}-{b}", "a": _point(par_id[a]), "b": _point(par_id[b]), "km": round(km(par_id[a], par_id[b]), 1), "trajets": n}
            for (a, b), n in axes_carte
        ],
        "stations": [{**_point(s), "trajets": par_station[s.pk]} for s in stations],
        "regles": {
            "points": POINTS,
            "poids_lieu": POIDS_LIEU,
            "axe_min_km": AXE_MIN_KM,
            "secteur_km": SECTEUR_KM,
            "min_m": round(MIN_KM * 1000),
            "couvert_m": round(COUVERT_KM * 1000),
            "mal_desservi_km": MAL_DESSERVI_KM,
            "espacement_km": ESPACEMENT_KM,
            "taille": taille,
            "categories": lieux.CATEGORIES,
        },
    }


def _recommandation(rang, x, par_station, types_axe, types_station, taille):
    lieu, proche, d_min = x["lieu"], x["proche"], x["d_min"]
    raisons = []
    if x["servis"]:
        n, a, b = x["servis"][0]
        raisons.append(
            {
                "critere": "axe",
                "texte": f"Sur l'axe {a.nom} ↔ {b.nom} ({_nb(km(a, b))} km) : {n} trajets en {FENETRE.days} jours. Une station ici raccourcit la marche de ceux qui habitent ou travaillent entre les deux.",
            }
        )
        if len(x["servis"]) > 1:
            autres = ", ".join(f"{a.nom} ↔ {b.nom} ({n} trajet{'s' if n > 1 else ''})" for n, a, b in x["servis"][1:3])
            raisons.append({"critere": "axe", "texte": f"Aussi sur le chemin de : {autres}."})
    voisins = [(d, s) for d, s in x["secteur"] if par_station[s.pk]]
    if voisins:
        d, s = voisins[0]
        raisons.append({"critere": "secteur", "texte": f"Secteur actif : {par_station[s.pk]} trajets en {FENETRE.days} jours à {s.nom}, à {_nb(d)} km."})
    if d_min > MAL_DESSERVI_KM:
        couverture = f"Zone mal desservie : la station la plus proche ({proche.nom}) est à {_nb(d_min)} km, plus de 15 minutes à pied."
    elif d_min > COUVERT_KM:
        couverture = f"À {_nb(d_min)} km de {proche.nom} : plus de 10 minutes à pied, la zone n'est couverte qu'à moitié."
    else:
        couverture = f"À {round(d_min * 1000, -1):.0f} m de {proche.nom} : déjà couvert à pied, utile surtout pour soulager cette station."
    raisons.append({"critere": "couverture", "texte": couverture})
    raisons.append({"critere": "lieu", "texte": f"{lieux.CATEGORIES.get(lieu['categorie'], 'Lieu fréquenté')} : un lieu qui attire du monde."})
    if x["quartier"] and x["quartier"].n:
        q = x["quartier"]
        raisons.append({"critere": "habitants", "texte": f"Dans le quartier {q.nom}, suivi par {q.n} habitant{'s' if q.n > 1 else ''} inscrit{'s' if q.n > 1 else ''}."})

    # Véhicules demandés : ceux des axes servis, sinon ceux des stations du secteur (les plus proches comptent davantage).
    types = Counter()
    for _, a, b in x["servis"]:
        types.update(types_axe.get(tuple(sorted((a.pk, b.pk))), Counter()))
    if not any(t in TYPES for t in types):
        for d, s in x["secteur"] or [(d_min, proche)]:
            for t, n in types_station.get(s.pk, Counter()).items():
                types[t] += n * (1 - d / (SECTEUR_KM + 0.5))
    stock = _stock_conseille(types, taille)
    trajets = x["trajets_axe"] or par_station[proche.pk]
    nom = lieu["nom"][:120]
    return {
        "rang": rang,
        "id": lieu["id"],
        "nom": nom,
        "categorie": lieu["categorie"],
        "categorie_label": lieux.CATEGORIES.get(lieu["categorie"], "Lieu"),
        "lat": lieu["lat"],
        "lng": lieu["lng"],
        "score": round(x["score"]),
        "criteres": [
            {"cle": cle, "points": round(v, 1), "max": POINTS[cle]}
            for cle, v in x["criteres"].items()
        ],
        "station_proche": {"id": proche.pk, "name": proche.nom, "km": round(d_min, 2)},
        "trajets": trajets,
        "trajets_texte": f"{trajets} trajets en {FENETRE.days} jours " + (("sur les axes servis" if len(x["servis"]) > 1 else "sur l'axe") if x["trajets_axe"] else f"à {proche.nom}"),
        "stock": stock,
        "stock_texte": _texte_stock(stock),
        "types": [NOMS[s["type"]][1] for s in stock],
        "raisons": raisons,
        "creer_url": reverse("mobilite:create") + "?" + urlencode({"nom": nom, "adresse": f"Près de : {nom}", "lat": lieu["lat"], "lng": lieu["lng"]}),
    }


def resume(a, n=3):
    """Les n premiers emplacements, en une phrase chacun (rapport du bilan écologique)."""
    return [
        {
            "rang": r["rang"],
            "lieu": f"{r['nom']} ({r['categorie_label'].lower()})",
            "trajets_concernes": r["trajets_texte"],
            "station_la_plus_proche": f"{r['station_proche']['name']}, à {_nb(r['station_proche']['km'])} km",
            "stock_conseille": r["stock_texte"],
            "note_sur_100": r["score"],
        }
        for r in a["recommandations"][:n]
    ]
