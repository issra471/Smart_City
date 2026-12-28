"""Citoyens fictifs pour tester la segmentation K-Means.

    python manage.py seed_kmeans                # 72 citoyens (12 par profil), puis compare les groupes trouvés
    python manage.py seed_kmeans --par-profil 5
    python manage.py seed_kmeans --verifier     # compare seulement, sans rien ajouter
    python manage.py seed_kmeans --clear        # retire uniquement ces citoyens et leurs activités

Les comptes s'appellent « kmeans_<profil>_<n> » et n'ont pas de mot de passe : personne ne peut s'y connecter.
"""
import random
from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.ia.niveaux import NIVEAUX, classer
from accounts.ia.segmentation import JOURS, segmenter
from accounts.models import ConnectionLog, UserProfile
from core.models import Habitant, Message, Quartier
from infrastructures.models import Signalement
from marketplace.models import Commande, Produit
from mobilite.models import Reservation, Transport

PREFIXE = "kmeans_"
# Profil -> (groupe attendu, (min, max) d'actions sur 90 jours). Choisis à la main, indépendamment
# des données simulées de l'entraînement : sinon le test ne ferait que confirmer la simulation.
PROFILS = {
    "non_actif": ("Sans préférence nette", {"connexions": (0, 1), "trajets": (0, 0), "signalements": (0, 0), "messages": (0, 0), "marche": (0, 0)}),
    "peu_actif": ("Sans préférence nette", {"connexions": (3, 9), "trajets": (0, 1), "signalements": (0, 1), "messages": (0, 1), "marche": (0, 1)}),
    "mobilite": ("Usagers de la mobilité", {"connexions": (15, 40), "trajets": (10, 30), "signalements": (0, 2), "messages": (0, 2), "marche": (0, 1)}),
    "sentinelle": ("Sentinelles du quartier", {"connexions": (10, 30), "trajets": (0, 3), "signalements": (6, 15), "messages": (0, 4), "marche": (0, 1)}),
    "vie_locale": ("Acteurs de la vie locale", {"connexions": (15, 40), "trajets": (0, 3), "signalements": (0, 2), "messages": (8, 25), "marche": (0, 2)}),
    "marche": ("Habitués du marché local", {"connexions": (12, 35), "trajets": (0, 2), "signalements": (0, 1), "messages": (0, 3), "marche": (6, 18)}),
}
NIVEAU_ATTENDU = {"non_actif": "Non actifs", "peu_actif": "Peu actifs"}  # les autres profils : « Actifs »
PRENOMS = ["Amine", "Sarra", "Youssef", "Mariem", "Hamza", "Ines", "Khalil", "Nour", "Skander", "Yasmine", "Emna", "Wassim", "Salma", "Mehdi", "Hela", "Bilel", "Asma", "Rania"]
NOMS = ["Trabelsi", "Gharbi", "Jaziri", "Ayari", "Ben Salah", "Mabrouk", "Haddad", "Hammami", "Mejri", "Ferchichi", "Sassi", "Riahi", "Khelifi", "Zouari", "Dridi", "Mhiri"]
VILLES = ["Tunis", "La Marsa", "Carthage", "Le Lac", "La Goulette", ""]
APPAREILS = ["Mozilla/5.0 (Windows NT 10.0) Chrome", "Mozilla/5.0 (Linux; Android 15) Chrome Mobile", "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0) Safari"]
TITRES = [("Nid-de-poule", "voirie"), ("Lampadaire en panne", "eclairage"), ("Dépôt sauvage", "dechets"), ("Fuite d'eau", "eau"), ("Banc cassé", "mobilier")]
TEXTES = ["Bonjour à tous !", "Quelqu'un sait quand passe le camion ?", "Merci à l'équipe, c'est réparé.", "Qui vient au nettoyage du jardin samedi ?", "Belle initiative du quartier !"]
PRODUITS = [("Huile d'olive", "alimentaire", 18), ("Miel de thym", "alimentaire", 25), ("Panier en osier", "artisanat", 30), ("Poterie de Nabeul", "artisanat", 22)]


class Command(BaseCommand):
    help = "Ajoute (ou retire avec --clear) des citoyens fictifs pour tester K-Means."

    def add_arguments(self, parser):
        parser.add_argument("--par-profil", type=int, default=12, help="Nombre de citoyens par profil (12 par défaut).")
        parser.add_argument("--verifier", action="store_true", help="Compare les groupes trouvés sans rien ajouter.")
        parser.add_argument("--clear", action="store_true", help="Retire les citoyens créés par ce script.")

    def handle(self, *args, **options):
        existants = get_user_model().objects.filter(username__startswith=PREFIXE)
        if options["clear"]:
            with transaction.atomic():
                n = existants.count()
                Message.objects.filter(auteur__in=existants).delete()  # sinon conservés sans auteur
                existants.delete()  # et, en cascade, leurs trajets, signalements, produits et commandes
            self.stdout.write(self.style.SUCCESS(f"{n} citoyens fictifs retirés."))
            return
        if not options["verifier"]:
            if existants.exists():
                raise CommandError("Ces citoyens existent déjà. Utilisez --verifier, ou --clear puis relancez.")
            if not 1 <= options["par_profil"] <= 200:
                raise CommandError("--par-profil doit être entre 1 et 200.")
            self.creer(options["par_profil"])
        elif not existants.exists():
            raise CommandError("Aucun citoyen fictif : lancez d'abord « python manage.py seed_kmeans ».")
        self.verifier()

    @transaction.atomic
    def creer(self, par_profil):
        transports = list(Transport.stock().select_related("station"))
        quartiers = list(Quartier.objects.all())
        if not transports or not quartiers:
            raise CommandError("Il faut au moins un transport et un quartier : lancez d'abord « python manage.py migrate ».")
        rng = random.Random(42)  # mêmes citoyens à chaque lancement
        maintenant = timezone.now()

        def moment():
            jour = timezone.localtime(maintenant - timedelta(days=rng.randint(1, JOURS - 2)))
            return jour.replace(hour=rng.choices(range(7, 23), weights=[3, 6, 5, 3, 3, 4, 4, 3, 3, 4, 6, 8, 8, 6, 4, 2])[0], minute=rng.randrange(60), second=0, microsecond=0)

        def dater(modele, objets, champ="created_at"):
            """bulk_create met la date du jour : on répartit ensuite les activités sur la période."""
            objets = modele.objects.bulk_create(objets)
            for o in objets:
                setattr(o, champ, moment())
            modele.objects.bulk_update(objets, [champ], batch_size=200)

        User = get_user_model()
        citoyens = {}
        for profil in PROFILS:
            citoyens[profil] = [
                User.objects.create_user(
                    f"{PREFIXE}{profil}_{i + 1}", first_name=rng.choice(PRENOMS), last_name=rng.choice(NOMS),
                    date_joined=maintenant - timedelta(days=rng.randint(JOURS, 300)),
                )
                for i in range(par_profil)
            ]
        tous = [u for us in citoyens.values() for u in us]
        UserProfile.objects.bulk_create(UserProfile(user=u, city=rng.choice(VILLES)) for u in tous)
        Habitant.objects.bulk_create(Habitant(user=u, accueil_fait=True) for u in tous)

        logs, trajets, signalements, messages, produits, commandes = [], [], [], [], [], []
        for profil, us in citoyens.items():
            bornes = PROFILS[profil][1]
            for u in us:
                n = {action: rng.randint(*b) for action, b in bornes.items()}
                logs += [ConnectionLog(user=u, ip_address=f"10.0.{rng.randrange(256)}.{rng.randrange(1, 255)}", user_agent=rng.choice(APPAREILS)) for _ in range(n["connexions"])]
                for _ in range(n["trajets"]):
                    t, date = rng.choice(transports), moment()
                    # Créés directement « terminés » : le stock des stations ne change pas.
                    trajets.append(Reservation(user=u, depart=t.station, arrivee=rng.choice(transports).station, transport=t, date_depart=date, debut=date, fin=date + timedelta(minutes=rng.randint(8, 45)), statut="terminee"))
                for _ in range(n["signalements"]):
                    (titre, cat), q = rng.choice(TITRES), rng.choice(quartiers)
                    signalements.append(Signalement(user=u, titre=titre, categorie=cat, description="Signalement fictif (test K-Means).", adresse=q.nom, latitude=q.latitude, longitude=q.longitude, quartier=q, statut="resolu"))
                messages += [Message(quartier=rng.choice(quartiers), auteur=u, texte=rng.choice(TEXTES)) for _ in range(n["messages"])]
                for _ in range(n["marche"]):
                    titre, cat, prix = rng.choice(PRODUITS)
                    if rng.random() < 0.5:
                        # « Vendu » : n'encombre pas les produits proposés sur le marché.
                        produits.append(Produit(vendeur=u, titre=titre, description="Produit fictif (test K-Means).", categorie=cat, prix=prix, statut="vendu", quantite=0))
                    else:
                        vendeur = rng.choice([v for v in tous if v != u])
                        commandes.append(Commande(acheteur=u, vendeur=vendeur, statut="remise", total=prix))
        Reservation.objects.bulk_create(trajets)
        dater(ConnectionLog, logs, "logged_in_at")
        for modele, objets in ((Signalement, signalements), (Message, messages), (Produit, produits), (Commande, commandes)):
            dater(modele, objets)
        self.stdout.write(
            f"{len(tous)} citoyens créés : {len(logs)} connexions, {len(trajets)} trajets, {len(signalements)} signalements, "
            f"{len(messages)} messages, {len(produits)} produits, {len(commandes)} commandes."
        )

    def verifier(self):
        paquet, citoyens = classer()
        self.comparer("NIVEAU D'ACTIVITÉ", paquet, [(u, NIVEAUX[n]) for u, _, _, n in citoyens], {p: NIVEAU_ATTENDU.get(p, "Actifs") for p in PROFILS})
        paquet, affectations = segmenter()
        self.comparer("PROFIL D'USAGE", paquet, [(u, paquet["groupes"][g]["nom"]) for u, g in affectations], {p: attendu for p, (attendu, _) in PROFILS.items()})

    def comparer(self, titre, paquet, resultats, attendus):
        trouves = {p: Counter() for p in PROFILS}
        for user, groupe in resultats:
            if user.username.startswith(PREFIXE):
                profil = user.username.removeprefix(PREFIXE).rpartition("_")[0]
                if profil in trouves:
                    trouves[profil][groupe] += 1
        self.stdout.write(f"\n{titre} (modèle entraîné sur : {paquet['metriques']['source']})\n{'Profil créé':<14}Groupes trouvés par K-Means")
        justes = total = 0
        for profil, compte in trouves.items():
            attendu = attendus[profil]
            justes, total = justes + compte[attendu], total + compte.total()
            detail = ", ".join(f"{n} {nom}{'' if nom == attendu else ' (autre)'}" for nom, n in compte.most_common()) or "aucun"
            self.stdout.write(f"{profil:<14}{detail}")
        if total:
            self.stdout.write(self.style.SUCCESS(f"{justes} citoyens sur {total} dans le groupe attendu ({100 * justes / total:.0f} %)."))
