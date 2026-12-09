"""Outils géographiques du module Animaux : distance de Haversine et rectangle englobant."""
import math

RAYON_TERRE_M = 6371000.0
RAYONS_AUTORISES = (500, 1000, 3000)


def haversine(lat1, lng1, lat2, lng2):
    """Calcule la distance en mètres entre deux points GPS (formule de Haversine)."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    a = min(1.0, max(0.0, a))
    return 2.0 * RAYON_TERRE_M * math.asin(math.sqrt(a))


def bounding_box(lat, lng, rayon_m):
    """Retourne (lat_min, lat_max, lng_min, lng_max) englobant un cercle de rayon_m autour de (lat, lng)."""
    if rayon_m <= 0:
        return lat, lat, lng, lng
    delta_lat = math.degrees(rayon_m / RAYON_TERRE_M)
    cos_lat = abs(math.cos(math.radians(lat)))
    if cos_lat < 1e-6:
        delta_lng = 180.0
    else:
        delta_lng = min(180.0, math.degrees(rayon_m / (RAYON_TERRE_M * cos_lat)))

    lat_min = max(-90.0, lat - delta_lat)
    lat_max = min(90.0, lat + delta_lat)
    lng_min = max(-180.0, lng - delta_lng)
    lng_max = min(180.0, lng + delta_lng)
    return lat_min, lat_max, lng_min, lng_max


def valider_parametres_geo(params):
    """Valide lat, lng et rayon depuis les paramètres GET. Ignore proprement toute valeur invalide."""
    raw_lat = params.get("lat")
    raw_lng = params.get("lng")
    if raw_lat in (None, "") or raw_lng in (None, ""):
        return None, None, None

    try:
        lat = float(raw_lat)
        lng = float(raw_lng)
    except (TypeError, ValueError):
        return None, None, None

    if not (math.isfinite(lat) and math.isfinite(lng)):
        return None, None, None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return None, None, None

    raw_rayon = params.get("rayon")
    rayon = None
    if raw_rayon not in (None, "", "all", "tout"):
        try:
            candidat = int(raw_rayon)
        except (TypeError, ValueError):
            candidat = None
        if candidat in RAYONS_AUTORISES:
            rayon = candidat

    return lat, lng, rayon
