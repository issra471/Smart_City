"""Maintenance prédictive (sprint 3, administration) : quels véhicules réviser cette semaine, avant qu'ils tombent en panne.

Modèle : les pannes arrivent au fil des kilomètres (loi de Poisson), avec une estimation bayésienne par station.
1. Usure = kilomètres. Chaque trajet terminé use les véhicules ; une panne signalée en fin de trajet est rattachée
   au type du véhicule et à la station d'où il est parti (là où l'équipe peut le contrôler avant le prochain départ).
2. Taux du réseau : pannes par km de chaque type, les mois récents comptant davantage (demi-vie de DEMI_VIE jours).
3. Taux de la station (loi Gamma-Poisson) : ses propres pannes et ses km, complétés par PRIOR pannes « fictives »
   au taux du réseau. Peu d'historique -> proche du réseau ; beaucoup de km -> son propre taux.
4. Usage de la semaine : départs prévus par le modèle de demande (prediction.py) × km moyen d'un trajet depuis la station.
5. Pannes attendues λ = taux × km prévus ; risque d'au moins une panne dans les 7 jours = 1 − e^(−λ).
6. Problèmes probables : répartition des problèmes de ce type sur le réseau, ajustée par ceux de la station.
Pannes à répétition : sur FENETRE_REPETITION jours, un même problème bien plus fréquent que ce que prévoit le taux du réseau
dans une station (test de Poisson, p < 5 %) : il y a sans doute une cause commune à chercher sur place.
Contrôle : pour chacune des dernières semaines, on refait la prévision avec les seules données d'avant et on compare
aux pannes réellement signalées (controle()).
Une IA rédige ensuite l'ordre de travail de l'équipe d'entretien (ordre_de_travail).
"""

import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from core.inertia_utils import display_name
from mobilite.models import Panne, Reservation, Revision, Station, Transport
from . import prediction, rag, service, verification
from .reequilibrage import FEMININ, NOMS, km, vehicules

TYPES = ("velo", "trottinette", "scooter")  # le bus est entretenu par la ville : pas de panne signalée par les citoyens
DETOUR = 1.3  # comme le bilan écologique : les rues rallongent d'environ 30 % la distance à vol d'oiseau
DEMI_VIE = 90  # jours : une panne d'il y a 3 mois compte moitié moins qu'une panne d'aujourd'hui
PRIOR = 4  # pannes « fictives » au taux du réseau ajoutées à chaque station (mesuré : 1 à 8 donnent le même classement)
SEMAINE = timedelta(days=7)
RISQUE_ELEVE, RISQUE_MOYEN = 0.35, 0.15  # probabilité d'au moins une panne dans la semaine
FENETRE_REPETITION = 60  # jours
P_REPETITION = 0.05
MIN_REPETITION = 3  # au moins 3 pannes du même problème
REVISION_VALABLE = SEMAINE  # une ligne révisée il y a moins de 7 jours sort de la liste « à réviser »
NIVEAU_PIECES = 0.8  # pièces de rechange : de quoi couvrir la semaine 8 fois sur 10
SEMAINES_CONTROLE = 16
SECOURS_TAUX = {"scooter": "trottinette"}  # sans historique, le scooter (électrique) prend le taux de la trottinette

PIECES = {
    "pneu": ("chambre à air ou pneu", "chambres à air ou pneus"),
    "frein": ("jeu de patins ou de plaquettes", "jeux de patins ou de plaquettes"),
    "chaine": ("chaîne", "chaînes"),
    "batterie": ("batterie", "batteries"),
    "eclairage": ("éclairage (phare ou feu)", "éclairages (phares ou feux)"),
    "autre": ("petite pièce (selle, béquille, poignée)", "petites pièces (selles, béquilles, poignées)"),
}
CAUSES = {
    "pneu": "cherchez du verre ou des débris sur les pistes autour de la station et contrôlez la pression de tous les pneus",
    "frein": "vérifiez le réglage des câbles et l'usure des patins ; une forte pente sur les trajets habituels peut l'expliquer",
    "chaine": "graissez et retendez les chaînes de tous les vélos de la station",
    "batterie": "vérifiez la recharge à la station et l'âge des batteries",
    "eclairage": "vérifiez les fixations des phares ; si la station est peu éclairée la nuit, du vandalisme est possible",
    "autre": "lisez les commentaires des citoyens pour trouver le point commun",
}
LIBELLES = dict(Panne.PROBLEMES)


# ------------------------------------------------------------------ Historique


def _historique(jusqua=None):
    """Trajets terminés (km parcourus par les véhicules) et pannes signalées, avant `jusqua`."""
    trajets = Reservation.objects.filter(statut="terminee", transport__type__in=TYPES).select_related("depart", "arrivee", "transport")
    pannes = Panne.objects.filter(type__in=TYPES).select_related("reservation__depart")
    if jusqua is not None:
        trajets, pannes = trajets.filter(date_depart__lt=jusqua), pannes.filter(created_at__lt=jusqua)
    km_trajets = [
        {"station": r.depart_id, "type": r.transport.type, "t": r.debut or r.date_depart, "km": km(r.depart, r.arrivee) * DETOUR, "vehicules": r.nombre}
        for r in trajets
    ]
    liste_pannes = [{"station": p.reservation.depart_id, "type": p.type, "t": p.created_at, "problemes": p.problemes or ["autre"]} for p in pannes]
    return km_trajets, liste_pannes


def _poids(t, ref):
    return 0.5 ** (max(0.0, (ref - t).total_seconds()) / 86400 / DEMI_VIE)


def _taux(km_trajets, pannes, ref):
    """Taux de pannes au km : du réseau par type, et de chaque (station, type) avec l'estimation bayésienne."""
    km_type, n_type = Counter(), Counter()
    km_ligne, n_ligne = Counter(), Counter()
    for x in km_trajets:
        w = _poids(x["t"], ref) * x["km"] * x["vehicules"]
        km_type[x["type"]] += w
        km_ligne[(x["station"], x["type"])] += w
    for p in pannes:
        w = _poids(p["t"], ref)
        n_type[p["type"]] += w
        n_ligne[(p["station"], p["type"])] += w
    reseau = {t: n_type[t] / km_type[t] for t in TYPES if km_type[t] > 0 and n_type[t] > 0}
    for t, secours in SECOURS_TAUX.items():
        if t not in reseau and secours in reseau:
            reseau[t] = reseau[secours]

    def ligne(station, type_):
        r = reseau.get(type_)
        if r is None:
            return None
        return (n_ligne[(station, type_)] + PRIOR) / (km_ligne[(station, type_)] + PRIOR / r)

    return reseau, ligne, km_ligne, n_ligne


def _repartition(pannes, type_, station=None, ref=None):
    """Part de chaque problème dans les pannes de ce type (lissée : chaque problème possible garde un peu de poids)."""
    possibles = Panne.PAR_TYPE.get(type_, ["autre"])
    reseau = Counter({p: 0.5 for p in possibles})
    ici = Counter()
    for p in pannes:
        if p["type"] != type_:
            continue
        w = _poids(p["t"], ref) / len(p["problemes"]) if ref else 1 / len(p["problemes"])
        for pb in p["problemes"]:
            reseau[pb] += w
            if p["station"] == station:
                ici[pb] += w
    total = sum(reseau.values())
    parts = {pb: n / total for pb, n in reseau.items()}
    if station is not None and ici:
        k = 3  # la station pèse autant que 3 pannes « moyennes » du réseau
        n_ici = sum(ici.values())
        parts = {pb: (ici[pb] + k * parts.get(pb, 0)) / (n_ici + k) for pb in set(parts) | set(ici)}
    return dict(sorted(parts.items(), key=lambda x: -x[1]))


# ------------------------------------------------------------------ Usage prévu


def _km_par_trajet(km_trajets):
    """Km moyen d'un véhicule qui part de chaque station, par type (et en secours par type, puis sur tout le réseau)."""
    somme, nombre = defaultdict(float), Counter()
    for x in km_trajets:
        for cle in ((x["station"], x["type"]), x["type"], "reseau"):
            somme[cle] += x["km"] * x["vehicules"]
            nombre[cle] += x["vehicules"]
    moyenne = {cle: somme[cle] / nombre[cle] for cle in nombre}

    def km_moyen(station, type_):
        return moyenne.get((station, type_)) or moyenne.get(type_) or moyenne.get("reseau") or 3.0

    return km_moyen


def _departs_prevus(stations, maintenant, km_trajets):
    """Véhicules qui partiront de chaque station dans les 7 jours, par type : modèle de demande, sinon les 4 dernières semaines."""
    import pandas as pd

    paquet = prediction._charger()
    if paquet:
        heures = pd.date_range(pd.Timestamp(maintenant).floor("h"), periods=7 * 24, freq="h")
        prevus = {}
        for s in stations:
            flux = prediction._flux(paquet, s.pk, list(TYPES), heures)
            for type_, n in flux.groupby("type")["departs"].sum().items():
                prevus[(s.pk, type_)] = float(n)
        return prevus, True
    debut = maintenant - 4 * SEMAINE
    recents = Counter()
    for x in km_trajets:
        if x["t"] >= debut:
            recents[(x["station"], x["type"])] += x["vehicules"] / 4
    return dict(recents), False


# ------------------------------------------------------------------ Textes


def _nb(x, decimales=1):
    return f"{x:.{decimales}f}".rstrip("0").rstrip(",.").replace(".", ",") if decimales else str(round(x))


def _jours(delta):
    j = delta.days
    return "aujourd'hui" if j == 0 else "hier" if j == 1 else f"il y a {j} jours"


def _pluriel(n, mot, pluriel=None):
    return f"{n} {mot if n <= 1 else pluriel or mot + 's'}"


def _niveau(risque):
    return "eleve" if risque >= RISQUE_ELEVE else "moyen" if risque >= RISQUE_MOYEN else "faible"


def _poisson_sf(n, lam):
    """P(X >= n) pour X qui suit une loi de Poisson de moyenne lam."""
    from scipy.stats import poisson

    return float(poisson.sf(n - 1, max(lam, 1e-9)))


def _repetitions(km_trajets, pannes, reseau, parts_reseau, stations, maintenant):
    """Problèmes bien plus fréquents que prévu dans une station sur les derniers jours (cause commune probable)."""
    debut = maintenant - timedelta(days=FENETRE_REPETITION)
    km_recent = Counter()
    for x in km_trajets:
        if x["t"] >= debut:
            km_recent[(x["station"], x["type"])] += x["km"] * x["vehicules"]
    vus = Counter()
    for p in pannes:
        if p["t"] >= debut:
            for pb in p["problemes"]:
                vus[(p["station"], p["type"], pb)] += 1
    alertes = []
    for (station, type_, pb), n in vus.items():
        if n < MIN_REPETITION or type_ not in reseau or station not in stations:
            continue
        attendu = km_recent[(station, type_)] * reseau[type_] * parts_reseau[type_].get(pb, 0.05)
        p = _poisson_sf(n, attendu)
        if p < P_REPETITION:
            s = stations[station]
            nom = NOMS[type_][1]
            alertes.append(
                {
                    "station": {"id": s.pk, "name": s.nom},
                    "type": type_,
                    "probleme": pb,
                    "probleme_label": LIBELLES.get(pb, pb),
                    "nombre": n,
                    "attendu": round(attendu, 1),
                    "fois": round(n / attendu, 1) if attendu > 0.05 else None,
                    "texte": f"{n} pannes de {LIBELLES.get(pb, pb).lower()} sur les {nom} de {s.nom} en {FENETRE_REPETITION} jours"
                    + (f", {_nb(n / attendu)} fois plus que prévu" if attendu > 0.05 else ""),
                    "conseil": CAUSES.get(pb, CAUSES["autre"]).capitalize() + ".",
                    "p": round(p, 4),
                }
            )
    return sorted(alertes, key=lambda a: a["p"])


# ------------------------------------------------------------------ Prévision de la semaine


def plan():
    """Risque de panne de chaque (station, type) pour les 7 prochains jours (dict prêt pour la page d'administration)."""
    maintenant = timezone.now()
    km_trajets, pannes = _historique()
    reseau, taux_ligne, km_ligne, n_ligne = _taux(km_trajets, pannes, maintenant)
    km_moyen = _km_par_trajet(km_trajets)
    stations = {s.pk: s for s in Station.objects.all()}
    prevus, modele = _departs_prevus(stations.values(), maintenant, km_trajets)
    stock = {(t.station_id, t.type): t for t in Transport.stock().filter(type__in=TYPES)}
    a_reparer = Counter(Panne.objects.filter(statut="a_reparer").values_list("station_id", "type"))
    revisions = {}
    for r in Revision.objects.filter(created_at__gte=maintenant - REVISION_VALABLE).select_related("par"):
        revisions.setdefault((r.station_id, r.type), r)
    parts_reseau = {t: _repartition(pannes, t, ref=maintenant) for t in TYPES}
    repetitions = _repetitions(km_trajets, pannes, reseau, parts_reseau, stations, maintenant)
    rep_par_ligne = defaultdict(list)
    for a in repetitions:
        rep_par_ligne[(a["station"]["id"], a["type"])].append(a)
    derniere = {}
    for p in sorted(pannes, key=lambda p: p["t"]):
        derniere[(p["station"], p["type"])] = p

    lignes = []
    for (station_id, type_), t in stock.items():
        s = stations[station_id]
        flotte = t.unites_disponibles + t.en_maintenance
        taux = taux_ligne(station_id, type_)
        if taux is None or flotte == 0:
            continue
        departs = prevus.get((station_id, type_), 0.0)
        km_semaine = departs * km_moyen(station_id, type_)
        lam = taux * km_semaine
        risque = 1 - math.exp(-lam)
        parts = _repartition(pannes, type_, station_id, maintenant)
        facteur = taux / reseau[type_]
        nom_s, nom_p = NOMS[type_]
        raisons = []
        if departs >= 0.5:
            raisons.append(f"≈ {_pluriel(round(departs), 'départ')} prévu{'s' if round(departs) > 1 else ''} cette semaine, soit ≈ {_nb(km_semaine, 0)} km")
        else:
            raisons.append("Presque aucun départ prévu cette semaine")
        n_ici = sum(1 for p in pannes if p["station"] == station_id and p["type"] == type_)
        if facteur >= 1.3:
            raisons.append(f"{_nb(facteur)} fois plus de pannes au km que les autres {nom_p} du réseau ({_pluriel(n_ici, 'panne')} signalée{'s' if n_ici > 1 else ''} ici)")
        elif facteur <= 0.75 and km_ligne[(station_id, type_)] > 0:
            raisons.append(f"Moins de pannes au km que les autres {nom_p} du réseau ({_pluriel(n_ici, 'panne')} ici)")
        if (d := derniere.get((station_id, type_))) is not None:
            quoi = ", ".join(LIBELLES.get(pb, pb).lower() for pb in d["problemes"])
            raisons.append(f"Dernière panne {_jours(maintenant - d['t'])} ({quoi})")
        for a in rep_par_ligne[(station_id, type_)]:
            raisons.append(f"Pannes de {a['probleme_label'].lower()} à répétition ({a['nombre']} en {FENETRE_REPETITION} jours)")
        if t.en_maintenance:
            raisons.append(f"{vehicules(type_, t.en_maintenance)} déjà en réparation")
        rev = revisions.get((station_id, type_))
        lignes.append(
            {
                "id": f"{station_id}-{type_}",
                "station": {"id": s.pk, "name": s.nom, "lat": s.latitude, "lng": s.longitude},
                "type": type_,
                "type_label": t.get_type_display(),
                "flotte": flotte,
                "disponibles": t.unites_disponibles,
                "maintenance": t.en_maintenance,
                "a_reparer": a_reparer[(station_id, type_)],
                "departs": round(departs, 1),
                "km": round(km_semaine, 1),
                "taux_1000km": round(taux * 1000, 2),
                "facteur": round(facteur, 2),
                "pannes_prevues": round(lam, 2),
                "risque": round(risque, 3),
                "niveau": _niveau(risque),
                "problemes": [{"code": pb, "label": LIBELLES.get(pb, pb), "part": round(x, 2)} for pb, x in list(parts.items())[:3]],
                "raisons": raisons,
                "repetition": bool(rep_par_ligne[(station_id, type_)]),
                "revision": {"date": rev.created_at.isoformat(), "par": display_name(rev.par) if rev.par else "", "trouves": rev.en_reparation} if rev else None,
                "_parts": parts,
            }
        )
    lignes.sort(key=lambda x: (-x["risque"], x["station"]["name"]))

    # Pièces de rechange : pannes attendues de chaque problème, cumulées sur les lignes pas encore révisées.
    from scipy.stats import poisson

    attendu = Counter()
    for x in lignes:
        for pb, part in x.pop("_parts").items():
            attendu[pb] += x["pannes_prevues"] * part
    pieces = []
    for pb, lam in attendu.most_common():
        n = int(poisson.ppf(NIVEAU_PIECES, lam)) if lam > 0 else 0
        if n:
            s, p = PIECES.get(pb, PIECES["autre"])
            pieces.append({"probleme": pb, "label": LIBELLES.get(pb, pb), "attendu": round(lam, 2), "prevoir": n, "piece": s if n == 1 else p})

    a_reviser = [x for x in lignes if x["niveau"] != "faible" and not x["revision"]]
    total = sum(x["pannes_prevues"] for x in lignes)
    return {
        "calcule_le": timezone.localtime(maintenant).isoformat(),
        "modele": modele,
        "lignes": lignes,
        "repetitions": repetitions,
        "pieces": pieces,
        "resume": {
            "pannes_prevues": round(total, 1),
            "risque_reseau": round(1 - math.exp(-total), 2),
            "a_reviser": len(a_reviser),
            "vehicules_a_reviser": sum(x["flotte"] for x in a_reviser),
            "revisees": sum(1 for x in lignes if x["revision"]),
            "a_reparer": sum(a_reparer.values()),
            "repetitions": len(repetitions),
        },
        "regles": {
            "demi_vie": DEMI_VIE,
            "prior": PRIOR,
            "eleve": round(RISQUE_ELEVE * 100),
            "moyen": round(RISQUE_MOYEN * 100),
            "fenetre": FENETRE_REPETITION,
            "pieces": round(NIVEAU_PIECES * 100),
            "taux_reseau": {t: round(r * 1000, 2) for t, r in reseau.items()},
        },
    }


# ------------------------------------------------------------------ Contrôle sur le passé


def controle(semaines=SEMAINES_CONTROLE):
    """Prévision refaite chaque semaine passée avec les seules données d'avant, comparée aux pannes signalées ensuite.
    L'usage de la semaine est celui des 4 semaines précédentes (le modèle de demande a son propre contrôle)."""
    cle = f"mobilite:maintenance:controle:{semaines}:{Panne.objects.count()}:{Reservation.objects.filter(statut='terminee').count()}"
    if (deja := cache.get(cle)) is not None:
        return deja
    km_tous, pannes_toutes = _historique()
    if not km_tous or not pannes_toutes:
        return None
    lundi = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    lundi -= timedelta(days=lundi.weekday())
    serie, paires = [], []
    for k in range(semaines, 0, -1):
        debut = lundi - k * SEMAINE
        avant_km = [x for x in km_tous if x["t"] < debut]
        avant_pannes = [p for p in pannes_toutes if p["t"] < debut]
        reseau, taux_ligne, _, _ = _taux(avant_km, avant_pannes, debut)
        if not reseau:
            continue
        usage = Counter()
        for x in avant_km:
            if x["t"] >= debut - 4 * SEMAINE:
                usage[(x["station"], x["type"])] += x["km"] * x["vehicules"] / 4
        vues = Counter((p["station"], p["type"]) for p in pannes_toutes if debut <= p["t"] < debut + SEMAINE)
        lignes = set(usage) | set(vues)
        prevu = 0.0
        for ligne in lignes:
            taux = taux_ligne(*ligne)
            lam = (taux or 0) * usage[ligne]
            prevu += lam
            paires.append((1 - math.exp(-lam), vues[ligne] > 0))
        serie.append({"semaine": debut.date().isoformat(), "prevues": round(prevu, 2), "observees": sum(vues.values())})
    if not paires or not any(o for _, o in paires) or all(o for _, o in paires):
        return None
    from sklearn.metrics import roc_auc_score

    auc = roc_auc_score([o for _, o in paires], [r for r, _ in paires])
    # Part des pannes tombées dans les lignes que le modèle classait parmi le tiers le plus à risque de leur semaine.
    tiers = sorted(paires, key=lambda x: -x[0])[: max(1, len(paires) // 3)]
    captees = sum(o for _, o in tiers) / sum(o for _, o in paires)
    resultat = {
        "serie": serie,
        "prevues": round(sum(s["prevues"] for s in serie), 1),
        "observees": sum(s["observees"] for s in serie),
        "auc": round(auc, 2),
        "tiers": round(captees, 2),
        "semaines": len(serie),
    }
    cache.set(cle, resultat, 6 * 3600)
    return resultat


# ------------------------------------------------------------------ Ordre de travail (IA)

CONSIGNE = """Tu es responsable de l'entretien du parc de vélos, trottinettes et scooters en libre-service de la ville (Tunisie).
Tu rédiges l'ordre de travail de la semaine pour l'équipe d'entretien, à partir de la prévision calculée par la ville
(JSON ci-dessous) et des fiches techniques fournies.

Règles :
- Texte brut en français, sans markdown (pas de **, pas de #). Vouvoie l'équipe.
- Première ligne : un titre court commençant par « Révisions de la semaine ».
- Puis une phrase de contexte : combien de véhicules contrôler et pourquoi (éviter des pannes pendant les trajets des citoyens).
- Puis une ligne par révision, numérotée « 1. », « 2. »…, dans l'ordre donné, sur ce modèle :
  « La Marsa : contrôler les 6 trottinettes, en priorité les freins et les pneus (risque élevé). »
  Pour les points à contrôler, appuie-toi sur les fiches techniques (signes à vérifier). Recopie exactement les noms et les nombres.
- S'il y a des pannes à répétition, une ligne « Attention : » par alerte, avec la piste de cause fournie.
- Puis une ligne « À emporter : » avec la liste des pièces et leur nombre, recopiés tels quels.
- Termine par une consigne courte : mettre en réparation tout véhicule dangereux et le noter dans l'application.
- 170 mots au maximum. N'invente aucune station, aucun chiffre, aucune pièce."""

RISQUE_TEXTE = {"eleve": "risque élevé", "moyen": "risque moyen", "faible": "risque faible"}


def _revisions_a_faire(p):
    return [
        {
            "station": x["station"]["name"],
            "controler": f"les {vehicules(x['type'], x['flotte'])}" if x["flotte"] > 1 else f"{'la' if x['type'] in FEMININ else 'le'} {NOMS[x['type']][0]}",
            "en_priorite": [pb["label"].lower() for pb in x["problemes"][:2]],
            "risque": RISQUE_TEXTE[x["niveau"]],
        }
        for x in p["lignes"]
        if x["niveau"] != "faible" and not x["revision"]
    ]


def ordre_sans_ia(p):
    """Ordre de travail composé sans l'IA (même contenu, phrases fixes)."""
    a_faire = _revisions_a_faire(p)
    lignes = ["Révisions de la semaine"]
    n = p["resume"]["vehicules_a_reviser"]
    lignes.append(f"{_pluriel(n, 'véhicule')} à contrôler pour éviter des pannes pendant les trajets des citoyens.")
    for i, x in enumerate(a_faire, 1):
        lignes.append(f"{i}. {x['station']} : contrôler {x['controler']}, en priorité {' et '.join(x['en_priorite'])} ({x['risque']}).")
    for a in p["repetitions"]:
        lignes.append(f"Attention : {a['texte']}. {a['conseil']}")
    if p["pieces"]:
        lignes.append("À emporter : " + ", ".join(f"{x['prevoir']} {x['piece']}" for x in p["pieces"]) + ".")
    lignes.append("Mettez en réparation tout véhicule dangereux et notez-le dans l'application.")
    return "\n".join(lignes)


def ordre_de_travail(p):
    """Ordre de travail de l'équipe d'entretien, rédigé par l'IA (gardé 1 h). Renvoie (texte, rédigé_par_ia)."""
    a_faire = _revisions_a_faire(p)
    if not a_faire and not p["repetitions"]:
        return "Aucune révision urgente cette semaine : le risque de panne est faible partout. Continuez les contrôles habituels.", False
    donnees = {
        "vehicules_a_controler": p["resume"]["vehicules_a_reviser"],
        "revisions_dans_l_ordre": a_faire,
        "pannes_a_repetition": [f"{a['texte']}. Piste : {a['conseil']}" for a in p["repetitions"]],
        "pieces_a_emporter": [f"{x['prevoir']} {x['piece']}" for x in p["pieces"]],
    }
    brut = json.dumps(donnees, ensure_ascii=False, sort_keys=True)
    cle = "mobilite:maintenance:ordre:" + hashlib.sha1(brut.encode()).hexdigest()
    if (deja := cache.get(cle)) is not None:
        return deja, True
    problemes = sorted({pb for x in a_faire for pb in x["en_priorite"]})
    try:
        fiches, _ = rag.contexte("Révision préventive : contrôler " + ", ".join(problemes), k=3, sources=["pannes"])
    except service.IAIndisponible:
        fiches = ""
    try:
        texte = service.generer_texte(CONSIGNE, f"Fiches techniques :\n{fiches}\n\nPrévision de la ville :\n{brut}", temperature=0.3)
    except service.IAIndisponible:
        return ordre_sans_ia(p), False
    texte = texte.replace("**", "").replace("#", "").strip()
    if not texte or verification.inventes(texte, [donnees, fiches]):  # un chiffre absent de la prévision : on ne prend pas le risque
        return ordre_sans_ia(p), False
    cache.set(cle, texte, 3600)
    return texte, True
