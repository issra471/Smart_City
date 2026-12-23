"""Tri des véhicules proposés par les citoyens (sprint 3, administration).

1. À l'envoi, Gemini regarde la photo : véhicule visible, type, nombre de véhicules visibles, état, problèmes
   visibles, photo prise sur place ou image trouvée sur internet. Les erreurs évidentes (aucun véhicule, mauvais
   type) sont signalées tout de suite au citoyen, qui reprend sa photo.
2. Pour l'administration, la ville combine cette analyse avec ses données : besoin de la station (stock actuel
   du type et départs prévus par le modèle de demande sur 7 jours) et fiabilité du citoyen (propositions déjà
   acceptées ou refusées). Elle en tire un avis (accepter, vérifier, refuser) avec ses raisons et, pour un refus,
   un motif déjà rédigé pour le citoyen. L'administrateur décide toujours.
Règles : document « pannes » de la ville, section « Accepter un véhicule proposé » (RAG).
"""

import hashlib
import math

from django.core.cache import cache
from django.utils import timezone

from mobilite.models import Station, Transport
from . import prediction, rag, service
from .reequilibrage import RAYON_KM, km, plus_que, vehicules

TYPES_VEHICULE = ["velo", "trottinette", "scooter", "bus", "autre", "aucun"]
ETATS = ["bon", "use", "abime", "dangereux"]
PROBLEMES = {"frein": "frein", "pneu": "pneu", "chaine": "chaîne", "batterie": "batterie", "eclairage": "éclairage", "cadre": "cadre ou guidon", "rouille": "rouille", "autre": "autre défaut"}
NOMS = {"velo": "un vélo", "trottinette": "une trottinette électrique", "scooter": "un scooter électrique", "bus": "un bus électrique", "autre": "un autre véhicule"}
NOMS_PLURIEL = {"velo": "vélos", "trottinette": "trottinettes", "scooter": "scooters", "bus": "bus"}
CONFIANCE_MIN = 0.6  # en dessous, l'IA ne bloque pas le citoyen sur le type
STOCK_LARGE = 8  # avec au moins 8 unités et 4 fois plus de stock que de départs par semaine : la station en a assez
RATIO_LARGE = 4


# ------------------------------------------------------------------ 1. Analyse de la photo (Gemini)


def analyser_photo(photo_jpeg, type_annonce, nombre):
    """Ce que montre la photo d'une proposition. Lève service.IAIndisponible si l'IA ne répond pas."""
    regles = rag.contexte("accepter un véhicule proposé par un citoyen : état, type, photo", k=2, sources=["pannes"])
    schema = {
        "type": "object",
        "properties": {
            "vehicule_visible": {"type": "boolean"},
            "type_detecte": {"type": "string", "enum": TYPES_VEHICULE},
            "nombre_visible": {"type": "integer", "description": "Nombre de véhicules de ce type entièrement ou clairement visibles"},
            "etat": {"type": "string", "enum": ETATS},
            "problemes": {"type": "array", "items": {"type": "string", "enum": list(PROBLEMES)}},
            "photo_reelle": {"type": "boolean", "description": "Vraie photo prise sur place (pas une image d'internet, de catalogue, une capture d'écran ou un dessin)"},
            "description": {"type": "string"},
            "confiance": {"type": "number"},
        },
        "required": ["vehicule_visible", "type_detecte", "nombre_visible", "etat", "problemes", "photo_reelle", "description", "confiance"],
    }
    consigne = (
        f"Tu es le responsable du parc de véhicules partagés d'une ville. Un citoyen propose de mettre {nombre} × {NOMS.get(type_annonce, type_annonce)} "
        "à disposition dans une station et envoie cette photo.\n"
        "Règles :\n"
        "- type_detecte : le type de véhicule principal sur la photo (« aucun » s'il n'y a pas de véhicule).\n"
        "- nombre_visible : combien de véhicules de ce type on voit vraiment. Ne devine pas ceux qui sont cachés.\n"
        "- etat : « bon » si rien d'anormal n'est visible ; « use » pour une usure sans danger ; « abime » si une pièce est cassée ou manquante ; "
        "« dangereux » si rouler serait risqué (frein arraché, pneu éclaté, cadre fissuré).\n"
        "- problemes : seulement ce qui est réellement visible. Liste vide si tout semble en ordre.\n"
        "- photo_reelle : faux pour une image de catalogue, de site marchand, avec filigrane, une capture d'écran ou un dessin.\n"
        "- description : une ou deux phrases factuelles en français, 200 caractères au maximum.\n"
        "- confiance : entre 0 et 1.\n\n"
        f"Documents de la ville :\n{regles}"
    )
    r = service.analyser_image(photo_jpeg, "image/jpeg", consigne, schema)
    try:
        confiance = max(0.0, min(1.0, float(r.get("confiance", 0.5))))
    except (TypeError, ValueError):
        confiance = 0.5
    try:
        nombre_visible = max(0, int(r.get("nombre_visible", 0)))
    except (TypeError, ValueError):
        nombre_visible = 0
    type_detecte = r.get("type_detecte") if r.get("type_detecte") in TYPES_VEHICULE else "autre"
    visible = bool(r.get("vehicule_visible")) and type_detecte != "aucun"
    return {
        "vehicule_visible": visible,
        "type_detecte": type_detecte if visible else "aucun",
        "nombre_visible": nombre_visible if visible else 0,
        "etat": r.get("etat") if r.get("etat") in ETATS else "use",
        "problemes": [p for p in r.get("problemes", []) if p in PROBLEMES] if visible else [],
        "photo_reelle": bool(r.get("photo_reelle", True)),
        "description": str(r.get("description", "")).strip()[:300],
        "confiance": round(confiance, 2),
        "le": timezone.now().isoformat(),
    }


def analyser_en_cache(photo_jpeg, type_annonce, nombre):
    """Même analyse, gardée 1 h : un formulaire renvoyé pour une autre erreur ne rappelle pas l'IA. {} si l'IA ne répond pas."""
    cle = f"mobilite:proposition:{hashlib.sha1(photo_jpeg).hexdigest()}:{type_annonce}:{nombre}"
    if (deja := cache.get(cle)) is not None:
        return deja
    try:
        analyse = analyser_photo(photo_jpeg, type_annonce, nombre)
    except service.IAIndisponible:
        return {}
    cache.set(cle, analyse, 3600)
    return analyse


def probleme_bloquant(analyse, type_annonce):
    """Erreur évidente à signaler tout de suite au citoyen (il reprend sa photo), ou None."""
    if not analyse:
        return None
    if not analyse["vehicule_visible"]:
        return "L'IA ne voit aucun véhicule sur cette photo. Reprenez-la en cadrant les véhicules que vous proposez."
    t = analyse["type_detecte"]
    if t not in (type_annonce, "autre") and analyse["confiance"] >= CONFIANCE_MIN:
        return f"La photo semble montrer {NOMS.get(t, t)}, pas {NOMS.get(type_annonce, type_annonce)}. Choisissez le bon type ou changez de photo."
    if not analyse["photo_reelle"] and analyse["confiance"] >= CONFIANCE_MIN:
        return "Cette image ressemble à une photo trouvée sur internet. Prenez une photo des véhicules sur place."
    return None


# ------------------------------------------------------------------ 2. Avis de la ville pour l'administration


def _demande_semaine(station_id, type_):
    """Départs prévus par le modèle de demande sur les 7 prochains jours (None sans modèle)."""
    import pandas as pd

    paquet = prediction._charger()
    if not paquet:
        return None
    debut = pd.Timestamp(timezone.localtime()).floor("h")
    flux = prediction._flux(paquet, station_id, [type_], pd.date_range(debut, periods=7 * 24, freq="h"))
    return float(flux["departs"].sum())


def _station_en_manque(station, type_):
    """Station la plus proche (moins de RAYON_KM) qui a peu ou pas de ce type : où proposer plutôt."""
    stocks = {t.station_id: t.unites_disponibles for t in Transport.stock().filter(type=type_)}
    candidates = [(km(station, s), s, stocks.get(s.pk, 0)) for s in Station.objects.exclude(pk=station.pk) if stocks.get(s.pk, 0) <= Station.SEUIL_BAS and s.pk in stocks]
    candidates = [c for c in candidates if c[0] <= RAYON_KM]
    return min(candidates, key=lambda c: c[0]) if candidates else None


def besoin_station(t):
    """La station a-t-elle besoin de ces véhicules ? (stock actuel du type, demande prévue, autre station en manque)."""
    stock = Transport.stock().filter(station=t.station_id, type=t.type).exclude(pk=t.pk).first()
    actuel = stock.unites_disponibles if stock else 0
    demande = _demande_semaine(t.station_id, t.type) if stock else None
    pluriel = NOMS_PLURIEL.get(t.type, t.type)
    if not stock:
        return {"niveau": "nouveau", "actuel": 0, "demande": None, "texte": f"Pas encore de {pluriel} à {t.station.nom} : un nouveau service pour la station.", "ailleurs": None}
    demande_txt = f"environ {math.ceil(demande)} départ{'s' if math.ceil(demande) > 1 else ''} prévu{'s' if math.ceil(demande) > 1 else ''} par semaine" if demande is not None else "demande encore inconnue"
    if actuel <= Station.SEUIL_BAS:
        return {"niveau": "fort", "actuel": actuel, "demande": demande, "texte": f"{t.station.nom} {plus_que(t.type, actuel).replace('plus ', '', 1)} ({demande_txt}) : elle en manque.", "ailleurs": None}
    if demande is not None and actuel >= STOCK_LARGE and actuel >= RATIO_LARGE * max(demande, 0.5):
        ailleurs = _station_en_manque(t.station, t.type)
        return {
            "niveau": "faible",
            "actuel": actuel,
            "demande": demande,
            "texte": f"{t.station.nom} a déjà {actuel} {pluriel} pour {demande_txt} : bien plus de stock que de demande.",
            "ailleurs": {
                "id": ailleurs[1].pk,
                "nom": ailleurs[1].nom,
                "km": round(ailleurs[0], 1),
                "texte": f"Plutôt à {ailleurs[1].nom} ({str(round(ailleurs[0], 1)).replace('.', ',')} km), qui "
                + (f"n'a que {vehicules(t.type, ailleurs[2])}." if ailleurs[2] else "n'en a plus aucun."),
            }
            if ailleurs
            else None,
        }
    return {"niveau": "normal", "actuel": actuel, "demande": demande, "texte": f"{t.station.nom} a {actuel} {pluriel} pour {demande_txt}.", "ailleurs": None}


def fiabilite(t):
    """Propositions précédentes du même citoyen."""
    autres = Transport.objects.filter(propose_par=t.propose_par_id).exclude(pk=t.pk)
    acceptees, refusees = autres.filter(statut="approuve").count(), autres.filter(statut="refuse").count()
    if not acceptees and not refusees:
        texte = "Première proposition de ce citoyen."
    else:
        texte = f"{acceptees} proposition{'s' if acceptees > 1 else ''} acceptée{'s' if acceptees > 1 else ''}, {refusees} refusée{'s' if refusees > 1 else ''} auparavant."
    douteux = refusees >= 2 and refusees > acceptees
    if douteux:
        texte = f"Attention : {refusees} propositions refusées sur {acceptees + refusees} auparavant pour ce citoyen."
    return {"acceptees": acceptees, "refusees": refusees, "texte": texte, "douteux": douteux}


def _liste(problemes):
    noms = [PROBLEMES[p] for p in problemes if p in PROBLEMES]
    return ", ".join(noms)


def avis(t):
    """Avis de la ville sur une proposition en attente : verdict, raisons (ok / attention / bloquant), motif de refus prêt."""
    raisons, motifs = [], []
    a = t.analyse_ia or {}
    nom, pluriel = NOMS.get(t.type, t.type), NOMS_PLURIEL.get(t.type, t.type)

    if not t.photo:
        raisons.append(("attention", "Pas de photo : proposition envoyée avant la vérification par l'IA."))
    elif not a:
        raisons.append(("attention", "Photo pas encore analysée par l'IA (indisponible à l'envoi)."))
    else:
        if not a["vehicule_visible"]:
            raisons.append(("bloquant", "Aucun véhicule visible sur la photo."))
            motifs.append("votre photo ne montre pas les véhicules proposés")
        else:
            if a["type_detecte"] == t.type:
                raisons.append(("ok", f"Type confirmé : {nom}."))
            elif a["type_detecte"] == "autre":
                raisons.append(("attention", "Type difficile à confirmer sur la photo."))
            else:
                raisons.append(("bloquant", f"La photo montre {NOMS.get(a['type_detecte'], a['type_detecte'])}, pas {nom}."))
                motifs.append(f"votre photo montre {NOMS.get(a['type_detecte'], a['type_detecte'])}, pas {nom}")
            n = a["nombre_visible"]
            if n >= t.unites_disponibles:
                raisons.append(("ok", f"{n} véhicule{'s' if n > 1 else ''} visible{'s' if n > 1 else ''} pour {t.unites_disponibles} annoncé{'s' if t.unites_disponibles > 1 else ''}."))
            else:
                raisons.append(("attention", f"Seulement {n} visible{'s' if n > 1 else ''} sur la photo pour {t.unites_disponibles} annoncé{'s' if t.unites_disponibles > 1 else ''}."))
            details = f" ({_liste(a['problemes'])})" if a["problemes"] else ""
            if a["etat"] == "bon":
                raisons.append(("ok", "Bon état visible."))
            elif a["etat"] == "use":
                raisons.append(("attention", f"Usure visible{details} : à contrôler à la livraison."))
            else:
                raisons.append(("bloquant", f"{'Dangereux' if a['etat'] == 'dangereux' else 'Abîmé'}{details}."))
                motifs.append(f"les véhicules semblent {'dangereux' if a['etat'] == 'dangereux' else 'abîmés'}{details} : ils ne seraient pas sûrs pour les autres citoyens")
            if not a["photo_reelle"]:
                raisons.append(("bloquant", "L'image ressemble à une photo trouvée sur internet."))
                motifs.append("la photo doit être prise sur place, pas trouvée sur internet")
        if a.get("confiance", 1) < 0.5:
            raisons.append(("attention", f"L'IA n'est pas sûre d'elle (confiance {round(a['confiance'] * 100)} %)."))

    besoin = besoin_station(t)
    if besoin["niveau"] == "faible":
        raisons.append(("bloquant", besoin["texte"]))
        suite = f" ; {besoin['ailleurs']['nom']}, à {str(besoin['ailleurs']['km']).replace('.', ',')} km, en manque : vous pouvez les y proposer" if besoin["ailleurs"] else ""
        motifs.append(f"{t.station.nom} a déjà assez de {pluriel}{suite}")
    else:
        raisons.append(("ok", besoin["texte"]))

    f = fiabilite(t)
    raisons.append(("attention" if f["douteux"] else "ok", f["texte"]))

    tons = {r[0] for r in raisons}
    verdict = "refuser" if "bloquant" in tons else "verifier" if "attention" in tons else "accepter"
    motif = ""
    if motifs:
        motif = "Merci pour votre proposition, mais " + " ; ".join(motifs) + ". N'hésitez pas à en envoyer une nouvelle."
    return {
        "verdict": verdict,
        "raisons": [{"ton": ton, "texte": texte} for ton, texte in raisons],
        "motif": motif[:500],
        "besoin": besoin,
        "fiabilite": f,
    }
