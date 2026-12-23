"""Rapport du bilan écologique pour le conseil municipal (sprint 3, administration), rédigé par l'IA.

Les chiffres viennent du bilan (stats.py) et des emplacements conseillés (emplacements.py) ; l'IA ne fait que les mettre
en mots, en suivant les documents de la ville (calcul du CO₂, présentation d'une recommandation d'emplacement).
Pour le mois en cours, la comparaison se fait à date égale (du 1er au même jour du mois précédent) et le mois est
projeté « à ce rythme » jusqu'à sa fin : comparer un mois commencé à un mois complet n'aurait pas de sens.
"""

import calendar
import hashlib
import json
from datetime import datetime

from django.core.cache import cache
from django.utils import timezone

from mobilite import stats
from mobilite.models import Reservation
from . import emplacements, rag, service, verification

SECTIONS = ("En bref", "Les chiffres", "Ce qui évolue", "Où ouvrir de nouvelles stations", "Proposition au conseil")
MOIS = stats.MOIS


def _nb(x):
    return f"{x:,.0f}".replace(",", " ") if abs(x) >= 100 else f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _totaux(debut, fin):
    """Km, CO₂ évité, trajets et citoyens des trajets terminés commencés entre debut et fin."""
    km = co2 = 0.0
    trajets, citoyens = 0, set()
    for r in Reservation.objects.filter(statut="terminee").select_related("depart", "arrivee", "transport"):
        t = r.debut or r.date_depart
        if debut <= t < fin:
            km += stats.km_trajet(r)
            co2 += stats.co2_evite(r)
            trajets += 1
            citoyens.add(r.user_id)
    return {"km": km, "co2": co2, "trajets": trajets, "citoyens": len(citoyens)}


def _variation(maintenant, avant):
    return round((maintenant - avant) * 100 / avant) if avant else None


def a_date_egale(cle):
    """Mois en cours : chiffres du 1er à aujourd'hui, comparés à la même période du mois précédent, et projection."""
    maintenant = timezone.localtime()
    if cle != f"{maintenant.year}-{maintenant.month:02d}":
        return None
    tz = maintenant.tzinfo
    debut = datetime(maintenant.year, maintenant.month, 1, tzinfo=tz)
    annee, mois = (maintenant.year, maintenant.month - 1) if maintenant.month > 1 else (maintenant.year - 1, 12)
    debut_avant = datetime(annee, mois, 1, tzinfo=tz)
    ecoule = maintenant - debut
    fin_avant = min(debut_avant + ecoule, debut)
    courant, avant = _totaux(debut, maintenant), _totaux(debut_avant, fin_avant)
    jours = calendar.monthrange(maintenant.year, maintenant.month)[1]
    facteur = jours * 86400 / max(ecoule.total_seconds(), 3600)
    return {
        "jusqu_au": f"{maintenant.day} {MOIS[maintenant.month - 1]}",
        "periode_comparee": f"du 1er au {maintenant.day} {MOIS[mois - 1]}",
        "courant": {k: round(v, 1) for k, v in courant.items()},
        "meme_periode_mois_precedent": {k: round(v, 1) for k, v in avant.items()},
        "variation_pourcent": {k: _variation(courant[k], avant[k]) for k in ("km", "co2", "trajets")},
        "projection_fin_de_mois": {"km": round(courant["km"] * facteur), "co2": round(courant["co2"] * facteur), "trajets": round(courant["trajets"] * facteur)},
    }


def donnees(b, a):
    """Ce que l'IA reçoit : les chiffres du bilan `b` (stats.bilan) et les emplacements conseillés `a` (emplacements.analyse)."""
    t = b["totals"]
    egale = a_date_egale(b["month"])
    d = {
        "mois": b["month_label"],
        "mois_en_cours": egale is not None,
        "chiffres": {
            "km_parcourus": t["km"],
            "co2_evite_kg": t["co2"],
            "essence_economisee_litres": t["fuel"],
            "arbres_equivalents_un_an": str(t["trees"]).replace(".", ","),
            "trajets_termines": t["trips"],
            "citoyens_actifs": t["citizens"],
        },
        "repartition_des_km": [f"{m['label']} : {m['share']} %" for m in b["modes"]],
        "station_la_plus_verte": f"{b['green_station']['name']} ({b['green_station']['km']} km au départ)" if b["green_station"] else None,
        "co2_evite_six_derniers_mois_kg": {s["label"]: s["co2"] for s in b["series"]},
        "emplacements_conseilles": emplacements.resume(a),
    }
    if egale:
        d["au"] = egale["jusqu_au"]
        d["comparaison_a_date_egale"] = {
            "periode_du_mois_precedent": egale["periode_comparee"],
            "variation_pourcent": egale["variation_pourcent"],
            "projection_fin_de_mois_a_ce_rythme": egale["projection_fin_de_mois"],
        }
    else:
        d["variation_vs_mois_precedent_pourcent"] = {"km": b["changes"]["km"], "co2": b["changes"]["co2"], "trajets": b["changes"]["trips"]}
    return d


CONSIGNE = f"""Tu es chargé de mission mobilité de la ville (Tunisie). Tu rédiges le rapport mensuel du bilan écologique du service
de vélos, trottinettes, scooters et bus électriques, pour le conseil municipal, à partir des chiffres calculés par la ville
(JSON ci-dessous) et des documents de référence fournis.

Règles :
- Texte brut en français, sans markdown (pas de **, pas de #). Style d'une note administrative claire, phrases courtes.
- Première ligne : « Bilan mobilité verte — <mois> », suivi de « (mois en cours, au <date>) » si le mois n'est pas fini.
- Puis exactement ces cinq sections, chacune annoncée par son titre seul sur sa ligne : {" / ".join(SECTIONS)}.
- En bref : deux phrases, le résultat principal du mois.
- Les chiffres : 4 à 6 lignes commençant par « - » (km parcourus, CO₂ évité et son équivalence en arbres, essence économisée,
  trajets, citoyens actifs, véhicule le plus utilisé).
- Ce qui évolue : la comparaison avec le mois précédent (à date égale si le mois est en cours, en le disant) et, seulement si
  elle est fournie, la projection à ce rythme. Parle toujours de « CO₂ évité », jamais d'« émissions » : une hausse est une
  bonne nouvelle. Seule une baisse est « à surveiller », sans lui donner de cause absente des données.
- Où ouvrir de nouvelles stations : une ligne numérotée « 1. », « 2. »… par emplacement, dans l'ordre donné : le lieu, les trajets
  concernés, la station la plus proche et sa distance, le stock conseillé, recopiés tels quels. S'il n'y en a aucun, écris
  « Aucun emplacement à proposer pour le moment. »
- Proposition au conseil : une ou deux phrases qui demandent une décision (par exemple étudier l'ouverture du premier emplacement).
- Recopie exactement les nombres. Ne fais aucun calcul : pas de projection, pas d'extrapolation, pas de nouveau pourcentage.
  N'invente aucun chiffre ni aucun lieu. 230 mots au maximum."""


def rapport_sans_ia(d):
    """Rapport composé sans l'IA (mêmes chiffres, phrases fixes)."""
    c = d["chiffres"]
    titre = f"Bilan mobilité verte — {d['mois']}" + (f" (mois en cours, au {d['au']})" if d["mois_en_cours"] else "")
    lignes = [titre, "En bref"]
    lignes.append(f"Les habitants ont parcouru {c['km_parcourus']} km en mobilité verte et évité {c['co2_evite_kg']} kg de CO₂, autant que ce qu'absorbent {c['arbres_equivalents_un_an']} arbres en un an.")
    lignes.append("Les chiffres")
    lignes += [
        f"- {c['km_parcourus']} km parcourus en vélo, trottinette, scooter ou bus électrique",
        f"- {c['co2_evite_kg']} kg de CO₂ évités, soit {c['arbres_equivalents_un_an']} arbres pendant un an",
        f"- {c['essence_economisee_litres']} litres d'essence économisés",
        f"- {c['trajets_termines']} trajets terminés par {c['citoyens_actifs']} citoyens",
    ]
    if d["repartition_des_km"]:
        lignes.append(f"- Véhicule le plus utilisé : {d['repartition_des_km'][0]} des km")
    lignes.append("Ce qui évolue")
    if d["mois_en_cours"]:
        v, p = d["comparaison_a_date_egale"]["variation_pourcent"], d["comparaison_a_date_egale"]["projection_fin_de_mois_a_ce_rythme"]
        if v["co2"] is not None:
            lignes.append(f"À date égale ({d['comparaison_a_date_egale']['periode_du_mois_precedent']}), le CO₂ évité varie de {v['co2']:+d} % et les trajets de {v['trajets']:+d} %.")
        lignes.append(f"À ce rythme, le mois finirait vers {p['co2']} kg de CO₂ évités pour {p['trajets']} trajets.")
    else:
        v = d["variation_vs_mois_precedent_pourcent"]
        lignes.append(f"Par rapport au mois précédent : CO₂ évité {v['co2']:+d} %, trajets {v['trajets']:+d} %." if v["co2"] is not None else "Premier mois de mesure : pas encore de comparaison.")
    lignes.append("Où ouvrir de nouvelles stations")
    for e in d["emplacements_conseilles"]:
        lignes.append(f"{e['rang']}. {e['lieu']} : {e['trajets_concernes']}, station la plus proche {e['station_la_plus_proche']} ; commencer avec {e['stock_conseille']}.")
    if not d["emplacements_conseilles"]:
        lignes.append("Aucun emplacement à proposer pour le moment.")
    lignes.append("Proposition au conseil")
    lignes.append(
        f"Étudier l'ouverture d'une station près de {d['emplacements_conseilles'][0]['lieu']}." if d["emplacements_conseilles"] else "Poursuivre le suivi mensuel du service."
    )
    return "\n".join(lignes)


def rapport(b, a):
    """Rapport pour le conseil municipal, rédigé par l'IA (gardé 6 h). Renvoie (texte, rédigé_par_ia)."""
    d = donnees(b, a)
    brut = json.dumps(d, ensure_ascii=False, sort_keys=True)
    cle = "mobilite:rapport:" + hashlib.sha1(brut.encode()).hexdigest()
    if (deja := cache.get(cle)) is not None:
        return deja, True
    try:
        documents, _ = rag.contexte("Équivalences du CO₂ évité et comment présenter une recommandation d'emplacement de station", k=3, sources=["co2", "emplacements"])
    except service.IAIndisponible:
        documents = ""
    demande = f"Documents de la ville :\n{documents}\n\nChiffres calculés par la ville :\n{brut}"
    for _ in range(2):  # une seconde chance si l'IA a écrit un chiffre absent des données
        try:
            texte = service.generer_texte(CONSIGNE, demande, temperature=0.3).replace("**", "").replace("#", "").strip()
        except service.IAIndisponible:
            break
        faux = verification.inventes(texte, [d, documents])  # les nombres des documents de la ville sont permis (hypothèses)
        if texte and not faux:
            cache.set(cle, texte, 6 * 3600)
            return texte, True
        liste = ", ".join(f"{x:g}" for x in faux[:6])
        demande += f"\n\nAttention : ta version précédente contenait des nombres absents des données ({liste}). Réécris le rapport en n'utilisant que les nombres fournis."
    return rapport_sans_ia(d), False
