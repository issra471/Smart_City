"""Garde-fou contre les chiffres inventés par l'IA.

Un texte rédigé par l'IA (rapport, ordre de travail, feuille de route) ne doit contenir que des nombres présents dans les
données de la ville qu'elle a reçues. Les écritures françaises sont reconnues (« 1 415 », « 10,7 », « −25 % ») et un
arrondi est accepté (10,7 écrit 11). Les petits nombres (0 à 10) restent permis : numéros d'étapes, « 2 phrases »…
"""

import re

NOMBRE = re.compile(r"\d+(?:[   ]\d{3})*(?:[.,]\d+)?")


def _valeur(brut):
    try:
        return float(re.sub(r"[   ]", "", brut).replace(",", "."))
    except ValueError:
        return None


def nombres(texte):
    """Nombres écrits dans un texte (valeurs absolues)."""
    return {v for v in (_valeur(m) for m in NOMBRE.findall(texte or "")) if v is not None}


def _connus(donnees):
    if isinstance(donnees, dict):
        for cle, v in donnees.items():
            yield from _connus(cle)
            yield from _connus(v)
    elif isinstance(donnees, (list, tuple, set)):
        for v in donnees:
            yield from _connus(v)
    elif isinstance(donnees, bool) or donnees is None:
        return
    elif isinstance(donnees, (int, float)):
        yield abs(float(donnees))
    elif isinstance(donnees, str):
        yield from nombres(donnees)


def inventes(texte, donnees, permis=range(0, 11)):
    """Nombres du texte absents des données (ni égaux, ni arrondis d'une valeur connue)."""
    connus = set(_connus(donnees)) | {float(p) for p in permis}
    arrondis = {float(round(c)) for c in connus} | {round(c, 1) for c in connus}
    return sorted(x for x in nombres(texte) if x not in connus and x not in arrondis)
