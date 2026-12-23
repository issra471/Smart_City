"""Badges de mobilité et bilan du coach éco (sprint 3), calculés à la volée à partir des trajets terminés.

Règles (document mobilite/ia/connaissances/badges.md) : seuls les trajets terminés comptent ; un badge gagné
est gardé pour toujours (les trajets terminés ne disparaissent pas) ; sa date d'obtention est celle du trajet
qui a fait franchir le seuil.
"""

from datetime import date, timedelta

from django.utils import timezone

from .models import Reservation
from .stats import CO2_ARBRE_PAR_AN, ESSENCE_L_PAR_KM, MOIS, MOIS_COURT, co2_evite, km_trajet

BADGES = [
    {"key": "premier_pas", "nom": "Premier pas", "icone": "footprints", "mesure": "trajets", "seuil": 1, "unite": ("trajet", "trajets"), "but": "Terminer son premier trajet"},
    {"key": "habitue", "nom": "Habitué", "icone": "repeat", "mesure": "trajets", "seuil": 10, "unite": ("trajet", "trajets"), "but": "Terminer 10 trajets"},
    {"key": "pilier", "nom": "Pilier de la mobilité", "icone": "landmark", "mesure": "trajets", "seuil": 50, "unite": ("trajet", "trajets"), "but": "Terminer 50 trajets"},
    {"key": "eco_citoyen", "nom": "Éco-citoyen", "icone": "leaf", "mesure": "co2", "seuil": 10, "unite": ("kg de CO₂", "kg de CO₂"), "but": "Éviter 10 kg de CO₂"},
    {"key": "eco_heros", "nom": "Éco-héros", "icone": "sprout", "mesure": "co2", "seuil": 50, "unite": ("kg de CO₂", "kg de CO₂"), "but": "Éviter 50 kg de CO₂"},
    {"key": "gardien", "nom": "Gardien du climat", "icone": "globe", "mesure": "co2", "seuil": 150, "unite": ("kg de CO₂", "kg de CO₂"), "but": "Éviter 150 kg de CO₂"},
    {"key": "explorateur", "nom": "Explorateur", "icone": "compass", "mesure": "stations", "seuil": 4, "unite": ("station de départ", "stations de départ"), "but": "Partir de 4 stations différentes"},
    {"key": "multimodal", "nom": "Multimodal", "icone": "shuffle", "mesure": "types", "seuil": 3, "unite": ("type de véhicule", "types de véhicules"), "but": "Utiliser 3 types de véhicules"},
    {"key": "regulier", "nom": "Régulier", "icone": "calendar", "mesure": "semaines", "seuil": 4, "unite": ("semaine de suite", "semaines de suite"), "but": "Rouler chaque semaine, 4 semaines de suite"},
]

CONSEILS = {
    "trajets": "Chaque trajet terminé compte, même court.",
    "co2": "Les longs trajets à vélo rapportent le plus : le vélo n'émet rien.",
    "stations": "Partez d'une station différente de celle d'habitude.",
    "types": "Essayez un véhicule que vous n'avez jamais pris (trottinette, scooter ou bus).",
    "semaines": "Un trajet par semaine suffit pour garder la série.",
}


def _quand(r):
    return timezone.localtime(r.debut or r.date_depart)


def _semaine(d):
    return tuple(d.isocalendar()[:2])


def _semaine_suivante(cle):
    return (date.fromisocalendar(cle[0], cle[1], 1) + timedelta(weeks=1)).isocalendar()[:2]


def trajets_termines(user):
    rs = Reservation.objects.filter(user=user, statut="terminee").select_related("depart", "arrivee", "transport")
    return sorted(rs, key=_quand)


def calculer_badges(trajets):
    """Progression de chaque badge. trajets : trajets terminés triés du plus ancien au plus récent."""
    valeurs = {"trajets": 0, "co2": 0.0, "stations": 0, "types": 0, "semaines": 0}
    obtenu_le = {}
    stations, types, semaines = set(), set(), set()
    serie, derniere = 0, None
    for r in trajets:
        d = _quand(r)
        valeurs["trajets"] += 1
        valeurs["co2"] += co2_evite(r)
        stations.add(r.depart_id)
        types.add(r.transport.type)
        valeurs["stations"], valeurs["types"] = len(stations), len(types)
        s = _semaine(d)
        if s not in semaines:
            semaines.add(s)
            serie = serie + 1 if derniere and _semaine_suivante(derniere) == s else 1
            derniere = s
        valeurs["semaines"] = max(valeurs["semaines"], serie)
        for b in BADGES:
            if b["key"] not in obtenu_le and valeurs[b["mesure"]] >= b["seuil"]:
                obtenu_le[b["key"]] = d

    # Série en cours (pour le conseil) : elle tient si le dernier trajet date de cette semaine ou de la précédente.
    maintenant = _semaine(timezone.localtime())
    serie_en_cours = serie if derniere and (derniere == maintenant or _semaine_suivante(derniere) == maintenant) else 0

    badges = []
    for b in BADGES:
        valeur = valeurs[b["mesure"]] if b["mesure"] != "semaines" or b["key"] in obtenu_le else serie_en_cours
        gagne = b["key"] in obtenu_le
        reste = 0 if gagne else max(0.0, b["seuil"] - valeur)
        if b["mesure"] != "co2":
            reste = int(round(reste))
        badges.append(
            {
                "key": b["key"],
                "nom": b["nom"],
                "icone": b["icone"],
                "but": b["but"],
                "gagne": gagne,
                "obtenu_le": obtenu_le[b["key"]].isoformat() if gagne else None,
                "valeur": round(valeur, 1) if b["mesure"] == "co2" else int(valeur),
                "seuil": b["seuil"],
                "progression": 1.0 if gagne else round(min(1.0, valeur / b["seuil"]), 3),
                "reste": round(reste, 1) if b["mesure"] == "co2" else reste,
                "unite": b["unite"][1] if reste != 1 else b["unite"][0],
                "conseil": "" if gagne else CONSEILS[b["mesure"]],
            }
        )
    return badges


def prochain_badge(badges):
    """Le badge pas encore gagné le plus proche (en proportion du chemin parcouru)."""
    restants = [b for b in badges if not b["gagne"]]
    return max(restants, key=lambda b: (b["progression"], -b["seuil"])) if restants else None


def _totaux(rs):
    km = sum(km_trajet(r) for r in rs)
    co2 = sum(co2_evite(r) for r in rs)
    return {"trajets": len(rs), "km": round(km, 1), "co2": round(co2, 2)}


def bilan_coach(user):
    """Tout ce qu'affiche la page « Mon coach éco » (sans le message rédigé par l'IA)."""
    trajets = trajets_termines(user)
    maintenant = timezone.localtime()
    mois = (maintenant.year, maintenant.month)
    precedent = (maintenant.year - 1, 12) if maintenant.month == 1 else (maintenant.year, maintenant.month - 1)
    du = lambda cle: [r for r in trajets if (_quand(r).year, _quand(r).month) == cle]  # noqa: E731

    # Six derniers mois, du plus ancien au plus récent (graphique).
    cles, y, m = [], *mois
    for _ in range(6):
        cles.insert(0, (y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    historique = [{"mois": MOIS_COURT[m - 1], "mois_long": f"{MOIS[m - 1]} {y}", **_totaux(du((y, m)))} for y, m in cles]

    par_type = {}
    for r in trajets:
        par_type.setdefault(r.transport.type, []).append(r)
    total = _totaux(trajets)
    badges = calculer_badges(trajets)
    return {
        "total": {**total, "essence": round(total["km"] * ESSENCE_L_PAR_KM, 1), "arbres": round(total["co2"] / CO2_ARBRE_PAR_AN, 2)},
        "ce_mois": {**_totaux(du(mois)), "nom": f"{MOIS[mois[1] - 1]} {mois[0]}", "court": MOIS_COURT[mois[1] - 1]},
        "mois_dernier": {**_totaux(du(precedent)), "nom": f"{MOIS[precedent[1] - 1]} {precedent[0]}", "court": MOIS_COURT[precedent[1] - 1]},
        "historique": historique,
        "par_vehicule": [{"type": t, "label": rs[0].transport.get_type_display(), **_totaux(rs)} for t, rs in sorted(par_type.items(), key=lambda x: -len(x[1]))],
        "badges": badges,
        "gagnes": sum(b["gagne"] for b in badges),
        "prochain": prochain_badge(badges),
    }


def nouveaux_badges(avant, apres):
    """Noms des badges gagnés entre deux calculs (pour féliciter le citoyen à la fin d'un trajet)."""
    deja = {b["key"] for b in avant if b["gagne"]}
    return [b["nom"] for b in apres if b["gagne"] and b["key"] not in deja]
