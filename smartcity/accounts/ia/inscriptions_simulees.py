"""Inscriptions simulées pour entraîner la détection de faux comptes.

Aucune vraie inscription frauduleuse n'est disponible : ces données traduisent des HYPOTHÈSES sur les fraudeurs.
Elles se recouvrent volontairement (citoyens pressés, noms rares, fraudeurs soigneux) pour ne pas donner un
problème artificiellement facile.
"""
import numpy as np

PRENOMS = "Amine Sarra Youssef Mariem Hamza Ines Oussama Rania Khalil Nour Skander Yasmine Aziz Emna Wassim Salma Mehdi Hela Bilel Asma Mohamed Ahmed Fatma Aïcha Ghassen Chiheb Rym Wijdène Slim Sghaier Hsan Mhamed Kmar Lotfi Zied Zeineb Khouloud Montassar Tasnim Yosr Anis Olfa Sami Leïla Marie Pierre Giulia Chloé Krzysztof Jean-Paul Li Ng".split()
NOMS = ["Ben Youssef", "Trabelsi", "Gharbi", "Jaziri", "Ayari", "Ben Salah", "Chaouch", "Mabrouk", "Haddad", "Hammami", "Mejri", "Ferchichi", "Bouazizi", "Sassi", "Riahi", "Khelifi", "Kammoun", "Zouari", "Dridi", "Mhiri", "Ktari", "Hmida", "Mzoughi", "Chtourou", "Sfaxi", "Bchir", "Ghannouchi", "Mnif", "Tlili", "Ltaief", "Guesmi", "Jlassi", "Dupont", "Martin", "Schwartz", "Rossi", "Wang", "Nowak"]
VILLES = ["Tunis", "La Marsa", "Carthage", "Ariana", "Sfax", "Sousse", "Nabeul"]
LETTRES = list("abcdefghijklmnopqrstuvwxyz")


def _hasard(rng, a, b):
    return "".join(rng.choice(LETTRES, rng.integers(a, b)))


def _telephone(rng):
    return str(rng.choice([2, 5, 9])) + "".join(map(str, rng.integers(0, 10, 7)))


def _email(rng, prenom, nom):
    p, n = prenom.lower().replace("ï", "i").replace("é", "e").replace("è", "e"), nom.lower().replace(" ", "")
    local = rng.choice([f"{p}.{n}", f"{p}{n}", f"{n}.{p}", f"{p[0]}{n}", f"{p}"])
    if rng.random() < 0.45:
        local += str(rng.integers(1, 2010))
    return local


def _profil(rng, chances):
    """Champs facultatifs, chacun rempli selon sa probabilité (téléphone, naissance, adresse, ville)."""
    tel, naissance, adresse, ville = rng.random(4) < np.array(chances)
    return {"phone_number": _telephone(rng) if tel else "", "date_of_birth": "1995-01-01" if naissance else "", "address": "Rue du Lac" if adresse else "", "city": str(rng.choice(VILLES)) if ville else ""}


def citoyen(rng):
    prenom, nom = str(rng.choice(PRENOMS)), str(rng.choice(NOMS))
    r = rng.random()
    # Certains ont un e-mail sans rapport avec leur nom (surnom, adresse d'un proche).
    local = _email(rng, prenom, nom) if r < 0.82 else str(rng.choice(["sunset", "gamer", "foufou", "kingtn", "dr"])) + _hasard(rng, 0, 4) + str(rng.integers(0, 9999))
    rapide = rng.random() < 0.1  # remplissage automatique du navigateur
    return {
        "first_name": prenom, "last_name": nom, "email": f"{local}@gmail.com", **_profil(rng, (0.6, 0.55, 0.4, 0.55)),
        "duree": float(rng.uniform(6, 22) if rapide else rng.lognormal(4.3, 0.5)),
        # Adresse IP partagée : famille, université, café.
        "inscriptions_ip": int(rng.poisson(5) if rng.random() < 0.08 else rng.poisson(0.15)),
        "alias": int(rng.random() < 0.01),
        "visage": bool(rng.random() < 0.2),
    }


def robot(rng):
    """Script : noms au hasard, formulaire rempli en quelques secondes."""
    prenom, nom = _hasard(rng, 3, 10).title(), _hasard(rng, 4, 12).title()
    if rng.random() < 0.3:
        prenom, nom = str(rng.choice(PRENOMS)), str(rng.choice(NOMS))
    return {
        "first_name": prenom, "last_name": nom, "email": f"{_hasard(rng, 6, 12)}{rng.integers(0, 99999)}@gmail.com", **_profil(rng, (0.3, 0.2, 0.1, 0.15)),
        "duree": float(rng.lognormal(1.3, 0.8)), "inscriptions_ip": int(rng.poisson(4)), "alias": int(rng.random() < 0.15), "visage": False,
    }


def serie(rng):
    """Une personne qui crée beaucoup de comptes à la main, souvent avec la même boîte Gmail."""
    prenom, nom = str(rng.choice(PRENOMS)), str(rng.choice(NOMS))
    p = _profil(rng, (0.4, 0.25, 0.1, 0.2))
    if p["phone_number"] and rng.random() < 0.4:
        p["phone_number"] = str(rng.choice(["11111111", "12345678", "22222222", "00000000", "99999999"]))
    return {
        "first_name": prenom, "last_name": nom if rng.random() < 0.8 else prenom, "email": f"{str(rng.choice(['compte', 'test', 'boite'])) + _hasard(rng, 1, 5) + str(rng.integers(0, 99))}@gmail.com" if rng.random() < 0.6 else f"{_email(rng, prenom, nom)}@gmail.com", **p,
        "duree": float(rng.lognormal(3.2, 0.5)), "inscriptions_ip": int(rng.poisson(4)), "alias": int(rng.poisson(1.2)), "visage": False,
    }


def soigneux(rng):
    """Fraudeur prudent : presque impossible à distinguer d'un citoyen à l'inscription."""
    c = citoyen(rng)
    return {**c, "duree": float(rng.lognormal(3.9, 0.5)), "inscriptions_ip": int(rng.poisson(0.6)), "visage": False}


def simuler(n=8000, part_faux=0.2, graine=0):
    """(inscriptions, étiquettes 0/1, type de chaque inscription)."""
    rng = np.random.default_rng(graine)
    types = np.where(rng.random(n) < part_faux, rng.choice(["robot", "serie", "soigneux"], n, p=[0.45, 0.4, 0.15]), "citoyen")
    fabrique = {"citoyen": citoyen, "robot": robot, "serie": serie, "soigneux": soigneux}
    return [fabrique[t](rng) for t in types], (types != "citoyen").astype(int), types
