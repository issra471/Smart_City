"""Chiffres de la mobilité pour l'administration : statistiques d'usage et bilan écologique.

Tout est calculé à partir des réservations ; rien n'est saisi à la main.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

from django.utils import timezone

from core.inertia_utils import display_name
from .models import Panne, Reservation, Transport

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
TYPES = dict(Transport.TYPES)

# Hypothèses du bilan écologique (ordres de grandeur, affichés sur la page).
DETOUR = 1.3  # les rues rallongent d'environ 30 % la distance à vol d'oiseau
EMISSION = {"voiture": 0.20, "velo": 0.0, "trottinette": 0.02, "scooter": 0.03, "bus": 0.02}  # kg CO₂ / km / personne
ESSENCE_L_PAR_KM = 0.065  # une voiture consomme environ 6,5 L aux 100 km
CO2_ARBRE_PAR_AN = 25  # kg de CO₂ absorbés par un arbre en un an


def _distance_km(a, b):
    h = sin(radians(b.latitude - a.latitude) / 2) ** 2 + cos(radians(a.latitude)) * cos(radians(b.latitude)) * sin(radians(b.longitude - a.longitude) / 2) ** 2
    return 12742 * asin(sqrt(h))


def km_trajet(r):
    """Km parcourus par toutes les personnes du trajet (2 vélos = 2 personnes)."""
    return _distance_km(r.depart, r.arrivee) * DETOUR * r.nombre


def co2_evite(r):
    return km_trajet(r) * (EMISSION["voiture"] - EMISSION.get(r.transport.type, 0))


def _pct(part, total):
    return round(part * 100 / total) if total else 0


def _variation(now, before):
    return round((now - before) * 100 / before) if before else None


# ------------------------------------------------------------------ Statistiques d'usage

PERIODES = [("7", "7 jours"), ("30", "30 jours"), ("tout", "Tout")]


def statistiques(periode):
    now = timezone.now()
    qs = Reservation.objects.filter(date_depart__lte=now).select_related("depart", "arrivee", "transport", "user")
    pannes = Panne.objects.filter(reservation__date_depart__lte=now).select_related("station")
    if periode != "tout":
        debut = now - timedelta(days=int(periode))
        qs, pannes = qs.filter(date_depart__gte=debut), pannes.filter(reservation__date_depart__gte=debut)
    rows = list(qs)
    pannes = list(pannes)
    actives = [r for r in rows if r.statut != "annulee"]
    terminees = [r for r in rows if r.statut == "terminee"]

    # Carte de chaleur : départs par jour de la semaine et par heure (heure locale).
    heat = [[0] * 24 for _ in range(7)]
    for r in actives:
        d = timezone.localtime(r.date_depart)
        heat[d.weekday()][d.hour] += 1
    by_hour = [sum(heat[j][h] for j in range(7)) for h in range(24)]
    by_day = [sum(heat[j]) for j in range(7)]
    peak_hour = max(range(24), key=lambda h: by_hour[h]) if actives else None
    peak_day, peak_slot = max(((j, h) for j in range(7) for h in range(24)), key=lambda c: heat[c[0]][c[1]]) if actives else (None, None)

    # Stations : départs + arrivées.
    departs, arrivees = Counter(r.depart.nom for r in actives), Counter(r.arrivee.nom for r in actives)
    stations = sorted(({"name": n, "departs": departs[n], "arrivals": arrivees[n], "total": departs[n] + arrivees[n]} for n in set(departs) | set(arrivees)), key=lambda s: -s["total"])

    # Trajets les plus fréquents.
    pos = {}
    for r in actives:
        pos[r.depart.nom] = [r.depart.latitude, r.depart.longitude]
        pos[r.arrivee.nom] = [r.arrivee.latitude, r.arrivee.longitude]
    routes = [{"from": a, "to": b, "count": n, "from_pos": pos[a], "to_pos": pos[b]} for (a, b), n in Counter((r.depart.nom, r.arrivee.nom) for r in actives).most_common(5)]

    # Pannes : taux par type de véhicule = pannes ÷ trajets terminés avec ce type.
    trajets_type, pannes_type = Counter(r.transport.type for r in terminees), Counter(p.type for p in pannes)
    panne_types = [
        {"type": t, "label": TYPES[t], "breakdowns": pannes_type[t], "trips": trajets_type[t], "rate": round(pannes_type[t] * 100 / trajets_type[t], 1) if trajets_type[t] else 0}
        for t in Panne.PAR_TYPE
        if trajets_type[t]
    ]
    labels = dict(Panne.PROBLEMES)
    problems = [{"label": labels.get(k, k), "count": n} for k, n in Counter(p for x in pannes for p in x.problemes).most_common()]
    panne_stations = [{"name": n, "count": c} for n, c in Counter(p.station.nom for p in pannes).most_common(5)]

    # Réservations jamais récupérées : créneau passé sans scan du QR (les annulées ne comptent pas).
    recuperees = [r for r in rows if r.statut in ("en_cours", "terminee")]
    non_recuperees = [r for r in rows if r.statut == "confirmee" and r.fermeture() < now]
    noshow_users = [{"name": display_name(u), "count": n} for u, n in Counter(r.user for r in non_recuperees).most_common(5)]

    durees = [(r.fin - r.debut).total_seconds() / 60 for r in terminees if r.debut and r.fin]
    return {
        "periods": [{"value": v, "label": label} for v, label in PERIODES],
        "kpis": {
            "reservations": len(actives),
            "finished": len(terminees),
            "avg_minutes": round(sum(durees) / len(durees)) if durees else None,
            "breakdowns": len(pannes),
            "noshow_rate": _pct(len(non_recuperees), len(recuperees) + len(non_recuperees)),
        },
        "heatmap": heat,
        "days": JOURS,
        "by_hour": by_hour,
        "by_day": by_day,
        "peak": {"hour": peak_hour, "day": JOURS[peak_day] if peak_day is not None else None, "slot": peak_slot},
        "stations": stations,
        "routes": routes,
        "breakdowns": {"types": panne_types, "problems": problems, "stations": panne_stations},
        "noshow": {"picked": len(recuperees), "missed": len(non_recuperees), "rate": _pct(len(non_recuperees), len(recuperees) + len(non_recuperees)), "users": noshow_users},
    }


# ------------------------------------------------------------------ Bilan écologique


def _cle_mois(d):
    d = timezone.localtime(d)
    return f"{d.year}-{d.month:02d}"


def _libelle(cle, court=False):
    annee, mois = cle.split("-")
    return MOIS_COURT[int(mois) - 1] if court else f"{MOIS[int(mois) - 1].capitalize()} {annee}"


def _mois_precedents(cle, n):
    annee, mois = map(int, cle.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{annee}-{mois:02d}")
        mois -= 1
        if mois == 0:
            annee, mois = annee - 1, 12
    return out[::-1]


def _par_mois():
    """Totaux de chaque mois à partir des trajets terminés."""
    mois = defaultdict(lambda: {"trips": 0, "km": 0.0, "co2": 0.0, "users": set(), "modes": Counter(), "stations": Counter()})
    for r in Reservation.objects.filter(statut="terminee").select_related("depart", "arrivee", "transport"):
        m = mois[_cle_mois(r.debut or r.date_depart)]
        km = km_trajet(r)
        m["trips"] += 1
        m["km"] += km
        m["co2"] += co2_evite(r)
        m["users"].add(r.user_id)
        m["modes"][r.transport.type] += km
        m["stations"][r.depart.nom] += km
    return mois


def bilan(choix=None):
    mois = _par_mois()
    courant = _cle_mois(timezone.now())
    disponibles = sorted(set(mois) | {courant}, reverse=True)
    cle = choix if choix in disponibles else courant
    precedent = _mois_precedents(cle, 2)[0]
    m, p = mois.get(cle), mois.get(precedent)
    vide = {"trips": 0, "km": 0.0, "co2": 0.0, "users": set(), "modes": Counter(), "stations": Counter()}
    m, p = m or vide, p or vide

    station, station_km = (m["stations"].most_common(1) or [(None, 0)])[0]
    return {
        "month": cle,
        "month_label": _libelle(cle),
        "months": [{"value": k, "label": _libelle(k)} for k in disponibles],
        "totals": {
            "km": round(m["km"]),
            "co2": round(m["co2"]),
            "fuel": round(m["km"] * ESSENCE_L_PAR_KM),
            "trees": round(m["co2"] / CO2_ARBRE_PAR_AN, 1),
            "trips": m["trips"],
            "citizens": len(m["users"]),
        },
        "changes": {
            "km": _variation(m["km"], p["km"]),
            "co2": _variation(m["co2"], p["co2"]),
            "trips": _variation(m["trips"], p["trips"]),
            "citizens": len(m["users"]) - len(p["users"]) if p["trips"] else None,
        },
        "series": [
            {"key": k, "label": _libelle(k, court=True), "km": round(mois[k]["km"]) if k in mois else 0, "co2": round(mois[k]["co2"]) if k in mois else 0, "trips": mois[k]["trips"] if k in mois else 0}
            for k in _mois_precedents(cle, 6)
        ],
        "modes": [{"type": t, "label": TYPES[t], "km": round(km), "share": _pct(km, m["km"])} for t, km in m["modes"].most_common()],
        "green_station": {"name": station, "km": round(station_km)} if station else None,
        "assumptions": [
            f"Distance d'un trajet : distance entre les deux stations × {str(DETOUR).replace('.', ',')} (les rues ne sont pas en ligne droite), × nombre de véhicules.",
            "CO₂ évité = km × (émission d'une voiture − émission du véhicule utilisé).",
            "Émissions par km et par personne : voiture 0,20 kg · vélo 0 · trottinette 0,02 · scooter 0,03 · bus électrique 0,02 (ordres de grandeur).",
            f"Essence économisée : 6,5 L aux 100 km. Un arbre absorbe environ {CO2_ARBRE_PAR_AN} kg de CO₂ par an.",
        ],
    }


def bilan_csv_rows():
    """Une ligne par mois, du plus ancien au plus récent."""
    mois = _par_mois()
    yield ["Mois", "Trajets", "Km", "CO2 évité (kg)", "Essence économisée (L)", "Citoyens actifs"] + [f"{TYPES[t]} (km)" for t, _ in Transport.TYPES]
    for cle in sorted(mois):
        m = mois[cle]
        yield [cle, m["trips"], round(m["km"], 1), round(m["co2"], 1), round(m["km"] * ESSENCE_L_PAR_KM, 1), len(m["users"])] + [round(m["modes"][t], 1) for t, _ in Transport.TYPES]
