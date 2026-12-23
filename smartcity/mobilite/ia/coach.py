"""Coach éco (sprint 3) : l'IA rédige chaque jour un message personnel à partir du bilan calculé par la ville.

Les chiffres et les badges viennent de mobilite/badges.py (calcul déterministe) : l'IA ne fait que les mettre
en mots et choisir un conseil dans les documents de la ville (RAG). Le message est gardé en cache pour la journée
(tant que le citoyen ne termine pas de nouveau trajet) afin d'économiser le quota gratuit de l'IA.
Si l'IA est indisponible, un message est composé sans elle.
"""

import json

from django.core.cache import cache
from django.utils import timezone

from . import rag, service

CONSIGNE = """Tu es le coach éco de l'application Smart City (Tunisie). Tu écris au citoyen {prenom} un court message personnel
sur ses déplacements écologiques, à partir de son bilan (données JSON ci-dessous, calculées par la ville).

Règles :
- 4 phrases courtes au maximum (70 mots environ), chaleureuses et motivantes, en vouvoyant le citoyen. Pas de titre, pas de liste, pas de tableau.
- Recopie les chiffres exactement (format français : virgule décimale). N'invente aucun chiffre, badge ou service.
- Seul le vélo n'émet aucun CO₂ ; la trottinette, le scooter et le bus électriques en émettent un peu (mais bien moins qu'une voiture).
- 1) Le mois en cours : trajets et CO₂ évité, comparés au mois dernier (progrès ou baisse, sans culpabiliser).
- 2) Une équivalence parlante (arbres, litres d'essence) si elle est significative.
- 3) Le prochain badge : son nom et ce qu'il reste, en recopiant « reste_texte » tel quel (par exemple « plus que 2 trajets »).
- 4) Un conseil concret tiré des documents, adapté à ce prochain badge ou à ses habitudes.
- S'il n'a encore aucun trajet terminé, encourage-le à faire son premier trajet pour gagner « Premier pas ».

Documents de la ville :
{documents}

Bilan du citoyen :
{bilan}"""


def _nombre(x):
    """12.0 -> « 12 », 4.96 -> « 5 », 4.5 -> « 4,5 » (format français)."""
    if isinstance(x, float):
        return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(x)


def message_sans_ia(prenom, bilan):
    """Message de secours composé par la ville, si l'IA ne répond pas."""
    m, p = bilan["ce_mois"], bilan["prochain"]
    phrases = []
    if bilan["total"]["trajets"] == 0:
        phrases.append(f"Bienvenue {prenom} ! Terminez votre premier trajet pour gagner le badge « Premier pas ».")
    else:
        if m["trajets"]:
            phrases.append(f"Ce mois-ci, {prenom}, vous avez fait {m['trajets']} trajet{'s' if m['trajets'] > 1 else ''} et évité {_nombre(m['co2'])} kg de CO₂.")
        else:
            phrases.append(f"Pas encore de trajet ce mois-ci, {prenom} : le prochain vous attend !")
        phrases.append(f"Depuis le début, cela fait {_nombre(bilan['total']['co2'])} kg de CO₂ évités.")
    if p:
        phrases.append(f"Prochain badge : « {p['nom']} », plus que {_nombre(p['reste'])} {p['unite']}. {p['conseil']}")
    return " ".join(phrases)


def message_du_coach(user, bilan):
    """Message du jour (rédigé par l'IA, gardé en cache). Renvoie (texte, rédigé_par_ia)."""
    prenom = user.first_name or user.username
    cle = f"mobilite:coach:{user.pk}:{timezone.localdate()}:{bilan['total']['trajets']}"
    if (deja := cache.get(cle)) is not None:
        return deja, True
    sujet = bilan["prochain"]["nom"] if bilan["prochain"] else "badges"
    documents = rag.contexte(f"conseils pour se déplacer de façon écologique et gagner le badge {sujet}", k=3, sources=["badges", "conseils_eco", "co2"])
    donnees = {
        "ce_mois": bilan["ce_mois"],
        "mois_dernier": bilan["mois_dernier"],
        "depuis_le_debut": bilan["total"],
        "badges_gagnes": [b["nom"] for b in bilan["badges"] if b["gagne"]],
        "prochain_badge": {"nom": bilan["prochain"]["nom"], "but": bilan["prochain"]["but"], "reste_texte": f"plus que {_nombre(bilan['prochain']['reste'])} {bilan['prochain']['unite']}"} if bilan["prochain"] else None,
        "vehicules": [{k: v[k] for k in ("label", "trajets", "co2")} for v in bilan["par_vehicule"]],
    }
    try:
        texte = service.generer_texte(CONSIGNE.format(prenom=prenom, documents=documents, bilan=json.dumps(donnees, ensure_ascii=False)), "Écris le message du coach.", temperature=0.5)
    except service.IAIndisponible:
        return message_sans_ia(prenom, bilan), False
    texte = texte.strip().strip('"')
    if not texte:
        return message_sans_ia(prenom, bilan), False
    cache.set(cle, texte, 24 * 3600)
    return texte, True
