"""Rééquilibrage des stations (sprint 3, administration) : quels véhicules déplacer, d'où et vers où.

1. Prévision : le modèle de demande (prediction.py) donne, heure par heure sur l'horizon choisi, les départs et
   les retours attendus de chaque type de véhicule dans chaque station.
2. Estimation prudente : retours moins départs suivent une loi de Skellam (différence de deux lois de Poisson).
   On en tire, à chaque heure, le stock qu'on aura au moins 8 fois sur 10.
3. Diagnostic sur l'horizon :
     - MANQUE : l'estimation prudente passe sous le seuil de sécurité (`garde`) -> il faut apporter la différence,
       avant l'ÉCHÉANCE (le premier moment où le risque apparaît) ;
     - SURPLUS : même au pire moment, la station garde `garde` + 1 véhicules, et il lui en reste au moins 4
       tout de suite (elle ne devient jamais « bientôt vide ») -> l'excédent peut partir.
4. Affectation : les échéances les plus proches d'abord, chaque manque servi par le surplus le plus proche
   (même type, à moins de RAYON_KM). Un manque sans surplus proche est signalé à part (ajouter des véhicules).
Le bus n'est pas concerné : il est conduit par la ville sur ses lignes.
Une IA rédige ensuite la feuille de route de l'équipe terrain à partir du plan (feuille_de_route).
"""

import hashlib
import json
import math
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from mobilite.models import Station
from . import prediction, service, verification

HORIZONS = (3, 6, 12, 24)
HORIZON_DEFAUT = 12
GARDES = (1, 2, 3)  # seuil de sécurité choisi par l'administration : véhicules à garder au minimum par type
GARDE_DEFAUT = 2
NIVEAU_CONFIANCE = 0.8
TYPES = ("velo", "trottinette", "scooter")
MARGE_DONNEUR = 1  # une station donneuse garde garde + 1 véhicules au pire moment…
RESTE_DONNEUR = Station.SEUIL_BAS + 1  # … et au moins 4 tout de suite : elle ne devient jamais « bientôt vide »
RAYON_KM = 25  # au-delà, on ne déplace pas : il vaut mieux ajouter des véhicules
URGENT = timedelta(hours=3)
NOMS = {"velo": ("vélo", "vélos"), "trottinette": ("trottinette", "trottinettes"), "scooter": ("scooter", "scooters")}
FEMININ = {"trottinette"}
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def km(a, b):
    """Distance à vol d'oiseau entre deux stations (formule de haversine)."""
    p1, p2 = math.radians(a.latitude), math.radians(b.latitude)
    dp, dl = p2 - p1, math.radians(b.longitude - a.longitude)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def vehicules(type_, n):
    """« 1 vélo », « 3 trottinettes »."""
    s, p = NOMS.get(type_, (type_, type_))
    return f"{n} {p if n > 1 else s}"


def plus_que(type_, n):
    """« n'a plus aucun vélo », « n'a plus qu'une trottinette », « n'a plus que 2 vélos »."""
    s = NOMS.get(type_, (type_, type_))[0]
    if n <= 0:
        return f"n'a plus {'aucune' if type_ in FEMININ else 'aucun'} {s}"
    if n == 1:
        return f"n'a plus qu'{'une' if type_ in FEMININ else 'un'} {s}"
    return f"n'a plus que {vehicules(type_, n)}"


def moment(t, maintenant):
    """« maintenant », « vers 18 h 30 », « demain vers 8 h », « samedi vers 8 h »."""
    t = timezone.localtime(t)
    if t - maintenant < timedelta(minutes=20):
        return "maintenant"
    t = t.replace(minute=0, second=0, microsecond=0) + timedelta(minutes=round(t.minute / 30) * 30)  # à la demi-heure
    jours = (t.date() - maintenant.date()).days
    jour = "" if jours == 0 else "demain " if jours == 1 else f"{JOURS[t.weekday()]} "
    return f"{jour}vers {t.hour} h{' 30' if t.minute else ''}"


def _prudent(base, retours, departs):
    """Stock qu'on aura au moins, 8 fois sur 10 : retours moins départs suivent une loi de Skellam
    (différence de deux lois de Poisson) ; on prend son quantile à 20 %."""
    from scipy.stats import skellam

    return int(base + skellam.ppf(1 - NIVEAU_CONFIANCE, max(retours, 1e-9), max(departs, 1e-9)))


def _diagnostic(ligne, maintenant, garde):
    """Creux prévu d'une station pour un type, ce qu'il faut y apporter ou ce qu'on peut y prendre."""
    actuel = int(ligne["actuel"])
    points = [{"t": maintenant, "attendu": float(actuel), "prudent": actuel, "departs": 0.0, "retours": 0.0}]
    for pt in ligne["points"]:
        points.append(
            {
                "t": pt["fin"].to_pydatetime(),
                "attendu": pt["dispo"],
                "prudent": max(0, _prudent(pt["base"], pt["retours_prevus"], pt["departs"])),
                "departs": pt["departs"],
                "retours": pt["base"] - actuel + pt["retours_prevus"],
            }
        )
    creux = min(points, key=lambda c: (round(c["attendu"], 1), c["t"]))  # disponibilité attendue la plus basse
    pire = min(c["prudent"] for c in points)  # estimation prudente la plus basse de l'horizon
    besoin = max(0, garde - pire)
    # Échéance : le premier moment où la station risque de passer sous le seuil de sécurité.
    echeance = next((c for c in points if c["prudent"] < garde), None)
    excedent = 0 if besoin else max(0, min(pire - garde - MARGE_DONNEUR, actuel - RESTE_DONNEUR))
    return {"creux": creux, "pire": pire, "echeance": echeance, "besoin": besoin, "excedent": excedent, "recu": 0, "donne": 0}


def _point_station(s):
    return {"id": s.pk, "name": s.nom, "lat": s.latitude, "lng": s.longitude}


def _pluriel(n, mot):
    n = round(n)
    return f"{n} {mot}{'s' if n > 1 else ''}"


def _pourquoi(m, maintenant):
    """Pourquoi la station manque de ce type (première phrase de la raison)."""
    e, nom, type_ = m["echeance"], m["station"].nom, m["type"]
    if e["t"] == maintenant:
        texte = f"{nom} {plus_que(type_, m['actuel'])}"
    else:
        texte = f"{nom} risque de descendre à {vehicules(type_, e['prudent'])} {moment(e['t'], maintenant)}"
        if e["departs"] >= 0.5:
            texte += f" ({_pluriel(e['departs'], 'départ')} prévu{'s' if round(e['departs']) > 1 else ''} pour {_pluriel(e['retours'], 'retour')})"
    if m["transport"].en_maintenance:
        texte += f" ; {vehicules(type_, m['transport'].en_maintenance)} y {'sont' if m['transport'].en_maintenance > 1 else 'est'} en réparation"
    return texte


def plan(horizon=HORIZON_DEFAUT, garde=GARDE_DEFAUT):
    """Plan de rééquilibrage pour les `horizon` prochaines heures (dict prêt pour la page d'administration)."""
    maintenant = timezone.localtime()
    lignes, modele = prediction.projection_reseau(horizon, TYPES)
    diags = [{**ligne, **_diagnostic(ligne, maintenant, garde)} for ligne in lignes]

    # Les échéances les plus proches d'abord, puis les manques les plus profonds.
    manques = sorted((d for d in diags if d["besoin"]), key=lambda d: (d["echeance"]["t"], -d["besoin"]))
    deplacements, non_couverts = [], []
    for m in manques:
        reste = m["besoin"]
        urgent = m["echeance"]["t"] - maintenant <= URGENT
        donneurs = sorted(
            (d for d in diags if d["type"] == m["type"] and d["excedent"] > d["donne"] and d["station"].pk != m["station"].pk),
            key=lambda d: km(d["station"], m["station"]),
        )
        for d in donneurs:
            distance = km(d["station"], m["station"])
            if reste == 0 or distance > RAYON_KM:
                break
            n = min(reste, d["excedent"] - d["donne"])
            reste -= n
            m["recu"] += n
            d["donne"] += n
            deplacements.append(
                {
                    "id": f"{d['station'].pk}-{m['station'].pk}-{m['type']}",
                    "depart": _point_station(d["station"]),
                    "arrivee": _point_station(m["station"]),
                    "type": m["type"],
                    "type_label": m["transport"].get_type_display(),
                    "nombre": n,
                    "disponibles": int(d["actuel"]),  # le maximum qu'on peut prendre au départ
                    "distance_km": round(distance, 1),
                    "urgent": urgent,
                    "avant": m["echeance"]["t"].isoformat(),
                    "avant_texte": moment(m["echeance"]["t"], maintenant),
                    "raison": f"{_pourquoi(m, maintenant)}. {d['station'].nom} en a {d['excedent']} de trop.",
                }
            )
        if reste:
            autres = [km(d["station"], m["station"]) for d in diags if d["type"] == m["type"] and d["excedent"] and d["station"].pk != m["station"].pk]
            loin = f" (le surplus le plus proche est à {round(min(autres))} km)" if autres and min(autres) > RAYON_KM else ""
            non_couverts.append(
                {
                    "station": _point_station(m["station"]),
                    "type": m["type"],
                    "type_label": m["transport"].get_type_display(),
                    "manque": reste,
                    "urgent": urgent,
                    "avant_texte": moment(m["echeance"]["t"], maintenant),
                    "raison": _pourquoi(m, maintenant) + ".",
                    "conseil": f"Aucune station à moins de {RAYON_KM} km n'a de {NOMS[m['type']][1]} en trop{loin} : ajoutez {vehicules(m['type'], reste)} à {m['station'].nom}"
                    + (" ou réparez ceux en maintenance." if m["transport"].en_maintenance else "."),
                }
            )

    deplacements.sort(key=lambda x: (not x["urgent"], x["avant"], -x["nombre"]))
    stations = {}
    for d in diags:
        s = stations.setdefault(d["station"].pk, {**_point_station(d["station"]), "types": []})
        c = d["creux"]
        profil = [{"t": maintenant.isoformat(), "dispo": float(d["actuel"])}] + [{"t": pt["fin"].isoformat(), "dispo": round(pt["dispo"], 1)} for pt in d["points"]]
        s["types"].append(
            {
                "type": d["type"],
                "label": d["transport"].get_type_display(),
                "actuel": int(d["actuel"]),
                "maintenance": d["transport"].en_maintenance,
                "creux": round(c["attendu"], 1),
                "creux_texte": moment(c["t"], maintenant),
                "pire": d["pire"],
                "fin": round(d["prevu"], 1),
                "departs": round(d["departs"], 1),
                "retours": round(d["retours"] + d["connus"], 1),
                "besoin": d["besoin"],
                "excedent": d["excedent"],
                "recu": d["recu"],
                "donne": d["donne"],
                "confiance": d["confiance"],
                "profil": profil,
            }
        )
    for s in stations.values():
        s["types"].sort(key=lambda t: TYPES.index(t["type"]))
        s["etat"] = "manque" if any(t["besoin"] for t in s["types"]) else "surplus" if any(t["excedent"] for t in s["types"]) else "equilibre"
    ordre = {"manque": 0, "surplus": 1, "equilibre": 2}
    liste = sorted(stations.values(), key=lambda s: (ordre[s["etat"]], s["name"]))

    return {
        "horizon": horizon,
        "garde": garde,
        "calcule_le": maintenant.isoformat(),
        "modele": modele,
        "deplacements": deplacements,
        "non_couverts": non_couverts,
        "stations": liste,
        "resume": {
            "deplacements": len(deplacements),
            "vehicules": sum(x["nombre"] for x in deplacements),
            "km": round(sum(x["distance_km"] for x in deplacements), 1),
            "urgents": sum(x["urgent"] for x in deplacements),
            "manques": len(manques),
            "couverts": sum(1 for m in manques if m["recu"] >= m["besoin"]),
            "surplus": sum(d["excedent"] - d["donne"] for d in diags),
        },
        "regles": {"garde": garde, "rayon_km": RAYON_KM, "reste_donneur": RESTE_DONNEUR, "confiance": round(NIVEAU_CONFIANCE * 100)},
    }


# ------------------------------------------------------------------ Feuille de route (IA)

CONSIGNE = """Tu es le régulateur du service de vélos, trottinettes et scooters en libre-service de la ville (Tunisie).
Tu rédiges la feuille de route de l'équipe terrain qui déplace les véhicules avec la camionnette, à partir du plan
calculé par la ville (JSON ci-dessous). Les étapes sont déjà dans le bon ordre de tournée.

Règles :
- Texte brut en français, sans markdown (pas de **, pas de #). Vouvoie l'équipe.
- Première ligne : un titre court commençant par « Tournée ».
- Puis une phrase de contexte : combien de véhicules au total et pourquoi (éviter des stations vides dans les prochaines heures).
- Puis une ligne par étape, numérotée « 1. », « 2. »…, sur ce modèle : « Charger 2 vélos à X et les déposer à Y, tout de suite. »
  L'échéance est recopiée telle quelle à la fin (« tout de suite », « avant demain 13 h »…), sans le mot « échéance ».
  Recopie exactement les noms, les nombres et les échéances. N'ajoute, ne retire et ne fusionne aucune étape.
- S'il y a des manques non couverts, une phrase pour les signaler à la responsable du parc.
- Termine par une consigne de sécurité courte (sangler les véhicules, gilet). 130 mots au maximum."""


def _tournee(deplacements):
    """Ordre de tournée : les étapes urgentes d'abord, puis la plus proche de la dernière station de dépôt."""
    restantes, ordre, position = list(deplacements), [], None
    while restantes:
        candidates = [x for x in restantes if x["urgent"]] or restantes
        if position is None:
            suivante = min(candidates, key=lambda x: x["avant"])
        else:
            suivante = min(candidates, key=lambda x: math.dist((position["lat"], position["lng"]), (x["depart"]["lat"], x["depart"]["lng"])))
        ordre.append(suivante)
        restantes.remove(suivante)
        position = suivante["arrivee"]
    return ordre


def _etapes(p):
    return [
        {
            "charger": vehicules(x["type"], x["nombre"]),
            "a": x["depart"]["name"],
            "deposer_a": x["arrivee"]["name"],
            "distance_km": x["distance_km"],
            "echeance": "tout de suite" if x["avant_texte"] == "maintenant" else f"avant {x['avant_texte'].replace('vers ', '')}",
        }
        for x in _tournee(p["deplacements"])
    ]


def feuille_sans_ia(p):
    """Feuille de route composée sans l'IA (même contenu, phrases fixes)."""
    lignes = [f"Tournée de rééquilibrage ({p['horizon']} prochaines heures)"]
    lignes.append(f"{p['resume']['vehicules']} véhicule{'s' if p['resume']['vehicules'] > 1 else ''} à déplacer pour éviter des stations vides.")
    for i, e in enumerate(_etapes(p), 1):
        lignes.append(f"{i}. Charger {e['charger']} à {e['a']}, déposer à {e['deposer_a']} ({str(e['distance_km']).replace('.', ',')} km), {e['echeance']}.")
    for n in p["non_couverts"]:
        lignes.append(f"À signaler : {n['conseil']}")
    lignes.append("Sanglez bien les véhicules et portez votre gilet.")
    return "\n".join(lignes)


def feuille_de_route(p):
    """Feuille de route de l'équipe terrain, rédigée par l'IA (gardée 30 min). Renvoie (texte, rédigée_par_ia)."""
    if not p["deplacements"]:
        return "Aucun déplacement nécessaire : toutes les stations ont assez de véhicules pour les prochaines heures.", False
    donnees = {
        "horizon_heures": p["horizon"],
        "vehicules_total": p["resume"]["vehicules"],
        "etapes_dans_l_ordre": _etapes(p),
        "manques_non_couverts": [n["conseil"] for n in p["non_couverts"]],
    }
    brut = json.dumps(donnees, ensure_ascii=False, sort_keys=True)
    cle = "mobilite:reequilibrage:" + hashlib.sha1(brut.encode()).hexdigest()
    if (deja := cache.get(cle)) is not None:
        return deja, True
    try:
        texte = service.generer_texte(CONSIGNE, f"Plan de la ville :\n{brut}", temperature=0.3)
    except service.IAIndisponible:
        return feuille_sans_ia(p), False
    texte = texte.replace("**", "").replace("#", "").strip()
    if not texte or verification.inventes(texte, donnees):  # un chiffre absent du plan : on ne prend pas le risque
        return feuille_sans_ia(p), False
    cache.set(cle, texte, 30 * 60)
    return texte, True
