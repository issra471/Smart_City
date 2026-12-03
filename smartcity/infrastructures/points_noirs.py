"""Points noirs : les endroits où les problèmes reviennent, affichés en cercles sur la carte des signalements de l'admin.

La ville est découpée en carrés d'environ 200 m. Un carré devient un point noir quand il réunit
au moins SEUIL signalements sur la période (6 mois par défaut).
"""
from collections import Counter
from datetime import timedelta
from math import cos, floor, radians

from django.utils import timezone

from .models import Signalement

CELLULE_M = 200
LAT_REF = 36.85  # Tunis : la largeur d'un degré de longitude dépend de la latitude
PAS_LAT = CELLULE_M / 111320
PAS_LNG = CELLULE_M / (111320 * cos(radians(LAT_REF)))
SEUIL = 3
CATEGORIES = dict(Signalement.CATEGORIES)


def cellule(lat, lng):
    return f"{floor(lat / PAS_LAT)}:{floor(lng / PAS_LNG)}"


def centre_cellule(cle):
    i, j = map(int, cle.split(":"))
    return (i + 0.5) * PAS_LAT, (j + 0.5) * PAS_LNG


def niveau(n):
    return "rouge" if n >= 6 else "orange" if n >= 4 else "jaune"


def points_noirs(mois="6"):
    """Cercles à dessiner : position, niveau (jaune / orange / rouge) et résumé pour la bulle."""
    depuis = timezone.now() - timedelta(days=30 * int(mois))
    cellules = {}
    for r in Signalement.objects.filter(created_at__gte=depuis).exclude(latitude=None).exclude(longitude=None).select_related("quartier").order_by("created_at"):
        cellules.setdefault(cellule(r.latitude, r.longitude), []).append(r)

    spots = []
    for cle, liste in cellules.items():
        if len(liste) < SEUIL:
            continue
        cat, n_cat = Counter(r.categorie for r in liste).most_common(1)[0]
        adresse = Counter(r.adresse.split(",")[0].strip() for r in liste if r.adresse).most_common(1)
        quartier = Counter(r.quartier.nom for r in liste if r.quartier).most_common(1)
        nb_mois = max(1, round((liste[-1].created_at - liste[0].created_at).days / 30))
        spots.append(
            {
                "id": cle,
                "lat": sum(r.latitude for r in liste) / len(liste),
                "lng": sum(r.longitude for r in liste) / len(liste),
                "count": len(liste),
                "level": niveau(len(liste)),
                "summary": f"{n_cat} × {CATEGORIES.get(cat, cat).lower()} en {nb_mois} mois" if n_cat >= SEUIL else f"{len(liste)} problèmes variés en {nb_mois} mois",
                "address": adresse[0][0] if adresse else "",
                "district": quartier[0][0] if quartier else None,
            }
        )
    spots.sort(key=lambda s: -s["count"])
    return spots
