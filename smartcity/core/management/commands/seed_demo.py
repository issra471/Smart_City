"""Données de démonstration pour My City.

    python manage.py seed_demo          # ajoute les données (sans doublons)
    python manage.py seed_demo --clear  # retire uniquement ces données de démonstration
"""
import random
from collections import defaultdict
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from animaux.models import Observation, Partenaire, SuiviAnimal
from evenements.models import Evenement
from infrastructures.models import Equipe, Signalement, Suivi
from marketplace.models import Produit
from mobilite.models import Panne, Reservation, Station, Transport

# Historique de trajets pour les statistiques et le bilan écologique (comptes « demo_… »).
CITOYENS_DEMO = [
    ("amine", "Amine", "Ben Youssef"), ("sarra", "Sarra", "Trabelsi"), ("youssef", "Youssef", "Gharbi"), ("mariem", "Mariem", "Jaziri"),
    ("hamza", "Hamza", "Ayari"), ("ines", "Ines", "Ben Salah"), ("oussama", "Oussama", "Chaouch"), ("rania", "Rania", "Mabrouk"),
    ("khalil", "Khalil", "Haddad"), ("nour", "Nour", "Hammami"), ("skander", "Skander", "Mejri"), ("yasmine", "Yasmine", "Ferchichi"),
    ("aziz", "Aziz", "Bouazizi"), ("emna", "Emna", "Sassi"), ("wassim", "Wassim", "Riahi"), ("salma", "Salma", "Khelifi"),
    ("mehdi", "Mehdi", "Kammoun"), ("hela", "Hela", "Zouari"), ("bilel", "Bilel", "Ben Ammar"), ("asma", "Asma", "Dridi"),
]
# (départ, arrivée, poids) : les trajets domicile-travail reviennent le plus souvent.
TRAJETS_FAVORIS = [
    ("La Marsa", "Le Lac", 9), ("Le Lac", "La Marsa", 8), ("Tunis Centre", "Le Lac", 8), ("Le Lac", "Tunis Centre", 7),
    ("Carthage", "La Marsa", 6), ("La Marsa", "Carthage", 5), ("Gammarth", "La Marsa", 5), ("La Marsa", "Gammarth", 4),
    ("La Goulette", "Carthage", 4), ("Tunis Centre", "La Goulette", 3), ("Carthage", "Tunis Centre", 3), ("La Goulette", "Le Lac", 2),
]
POIDS_HEURE = [0, 0, 0, 0, 0, 1, 2, 6, 10, 5, 3, 3, 4, 4, 3, 3, 4, 9, 10, 5, 3, 2, 1, 0]  # pointes à 8h et 17-18h
POIDS_JOUR = [10, 10, 10, 10, 11, 7, 6]  # lundi → dimanche
POIDS_TYPE = {"velo": 5, "trottinette": 3, "scooter": 1, "bus": 2}
VITESSE = {"velo": 15, "trottinette": 20, "scooter": 35, "bus": 30}
RISQUE_PANNE = {"velo": 0.05, "trottinette": 0.09, "scooter": 0.06}
POIDS_PROBLEME = {"frein": 35, "pneu": 30, "chaine": 20, "batterie": 25, "eclairage": 15, "autre": 5}
JOURS_HISTORIQUE = 180

# Historique des signalements : (catégorie, poids, délai de réparation min-max en jours, titres possibles)
SIGNALEMENTS_TYPES = [
    ("eclairage", 26, (1, 4), ["Lampadaire en panne", "Rue plongée dans le noir", "Lampadaire qui clignote", "Éclairage du passage piéton éteint"]),
    ("voirie", 24, (3, 10), ["Nid-de-poule dangereux", "Trottoir effondré", "Chaussée fissurée", "Plaque d'égout déplacée"]),
    ("dechets", 20, (0.5, 2.5), ["Poubelles débordantes", "Dépôt sauvage", "Conteneur renversé", "Sacs abandonnés sur le trottoir"]),
    ("eau", 14, (0.5, 2), ["Fuite d'eau sur le trottoir", "Bouche d'égout bouchée", "Inondation après la pluie", "Fuite sur une conduite"]),
    ("mobilier", 10, (2, 7), ["Banc cassé", "Panneau de signalisation tordu", "Barrière arrachée", "Abribus endommagé"]),
    ("autre", 6, (1, 6), ["Arbre menaçant de tomber", "Tag sur un mur public", "Grille d'arbre manquante", "Câble qui pend"]),
]
RUES = ["Rue Hédi Nouira", "Avenue de la République", "Rue Ibn Khaldoun", "Avenue Habib Bourguiba", "Rue de Marseille", "Rue des Jasmins", "Avenue Taïeb Mhiri", "Rue du Lac Biwa", "Rue d'Espagne", "Place du marché"]
MESSAGES_VOISINS = [
    "Bonjour à tous ! Quelqu'un sait quand passe le camion poubelle ?",
    "Merci à l'équipe, c'est réparé depuis ce matin 👍",
    "Attention, la rue est glissante près de l'école.",
    "Il y a encore une fuite devant la boulangerie.",
    "Le lampadaire du parc s'est rallumé, enfin !",
    "On organise un nettoyage du jardin samedi, qui vient ?",
    "Les travaux bloquent l'accès au parking, prenez l'autre rue.",
    "Bravo pour la réactivité de la mairie cette semaine.",
    "Quelqu'un a vu un chat perdu tigré vers la place ?",
    "Pensez à soutenir le signalement du trottoir, il est dangereux.",
]
# Points noirs de démonstration : (quartier, rue, catégorie, titre, nombre, décalage nord/est en m depuis le centre du quartier)
POINTS_NOIRS_DEMO = [
    ("La Marsa", "Rue Hédi Nouira", "eau", "Fuite d'eau qui revient", 6, (250, -300)),
    ("Tunis Centre", "Avenue Habib Bourguiba", "voirie", "Nid-de-poule qui se rouvre", 5, (-200, 350)),
    ("Le Lac", "Rue du Lac Biwa", "eclairage", "Lampadaire encore en panne", 4, (300, 200)),
]
SONDAGES_DEMO = [
    ("Où installer le nouveau banc ?", ["Place du marché", "Jardin public", "Arrêt de bus"]),
    ("Quel créneau pour la collecte des encombrants ?", ["Lundi matin", "Mercredi après-midi", "Samedi matin"]),
    ("Faut-il un ralentisseur devant l'école ?", ["Oui", "Non"]),
    ("Que planter dans le square ?", ["Des oliviers", "Des jacarandas", "Des fleurs"]),
]

# (nom, adresse, latitude, longitude, {type: unités approuvées})
STATIONS = [
    ("La Marsa", "Marsa Plage, près de la gare TGM", 36.8782, 10.3247, {"velo": 8, "trottinette": 4}),
    ("Gammarth", "Avenue Taïeb Mhiri", 36.9106, 10.2870, {"velo": 5, "bus": 20}),
    ("La Goulette", "Près de la gare TGM", 36.8183, 10.3050, {"velo": 6}),
    ("Carthage", "Station Carthage Hannibal", 36.8528, 10.3233, {"trottinette": 6, "bus": 24}),
    ("Le Lac", "Les Berges du Lac 1", 36.8325, 10.2330, {"velo": 10, "trottinette": 8}),
    ("Tunis Centre", "Avenue Habib Bourguiba", 36.8002, 10.1858, {"velo": 12, "bus": 30}),
]
# (nom, responsable, téléphone, catégories traitées)
EQUIPES = [
    ("Équipe Éclairage", "Karim Trabelsi", "71 000 101", ["eclairage"]),
    ("Équipe Voirie", "Leïla Ben Salah", "71 000 102", ["voirie", "mobilier"]),
    ("Équipe Eau", "Mehdi Jaziri", "71 000 103", ["eau"]),
    ("Équipe Propreté", "Amira Chaouch", "71 000 104", ["dechets", "autre"]),
]
# (titre, catégorie, description, adresse, statut, priorité, latitude, longitude, message de l'administration)
SIGNALEMENTS = [
    ("Lampadaire en panne", "eclairage", "Le lampadaire devant l'école ne s'allume plus depuis trois jours.", "Rue Hédi Nouira, La Marsa", "ouvert", "moyenne", 36.8812, 10.3221, ""),
    ("Nid-de-poule dangereux", "voirie", "Un trou profond au milieu de la chaussée, les voitures font des écarts.", "Avenue de la République, Carthage", "en_cours", "urgente", 36.8556, 10.3262, "Une équipe de voirie interviendra cette semaine."),
    ("Banc cassé au parc", "mobilier", "Une latte du banc est arrachée, près de l'aire de jeux.", "Parc du Belvédère, Tunis", "resolu", "basse", 36.8236, 10.1772, "Le banc a été réparé. Merci pour votre signalement !"),
    ("Fuite d'eau sur le trottoir", "eau", "De l'eau coule en continu depuis une bouche sous le trottoir.", "Rue du Lac Biwa, Les Berges du Lac", "ouvert", "urgente", 36.8352, 10.2398, ""),
    ("Poubelles débordantes", "dechets", "Les conteneurs n'ont pas été vidés depuis le week-end.", "Avenue Franklin Roosevelt, La Goulette", "en_cours", "moyenne", 36.8160, 10.3045, "Le passage du camion a été demandé."),
]
EVENEMENTS = [  # (titre, description, lieu, catégorie, décalage en jours, heure, lat, lng)
    ("Concert au théâtre", "Une soirée jazz avec des musiciens de la région. Entrée libre.", "Théâtre de My City", "culture", 3, 20, 36.8005, 10.1830),
    ("Marché des producteurs", "Fruits, légumes, miel et pain : les producteurs locaux vous attendent.", "Place du marché, La Marsa", "marche", 6, 9, 36.8775, 10.3253),
    ("Balade nature guidée", "Deux heures de marche pour découvrir les oiseaux du parc.", "Parc du Belvédère, Tunis", "nature", 10, 10, 36.8236, 10.1772),
    ("Atelier réparation de vélos", "Apportez votre vélo, repartez avec un vélo qui roule.", "Station La Marsa", "atelier", 15, 14, 36.8782, 10.3247),
    ("Course solidaire du lac", "5 km autour du lac. Inscription libre, ravitaillement offert.", "Les Berges du Lac", "sport", 20, 8, 36.8325, 10.2330),
    ("Fête des voisins", "Un grand repas partagé entre habitants du quartier.", "Rue des Écoles, La Goulette", "autre", -12, 19, 36.8183, 10.3050),
    ("Campagne de sensibilisation au tri des déchets", "Apprendre à trier les déchets, découvrir les consignes locales et recevoir un kit de tri.", "Maison de quartier, La Marsa", "sensibilisation", 4, 10, 36.8790, 10.3218),
    ("Nettoyage citoyen du parc municipal", "Opération collective de ramassage des déchets avec gants, sacs et matériel fournis.", "Parc du Belvédère, Tunis", "ecologie", 7, 9, 36.8236, 10.1772),
    ("Plantation participative d'arbres et d'arbustes", "Planter et entretenir des arbres locaux pour renforcer la biodiversité urbaine.", "Jardin public, Les Berges du Lac", "ecologie", 12, 8, 36.8320, 10.2310),
    ("Atelier compostage et réduction du gaspillage", "Découvrir le compostage domestique, préparer son lombricomposteur et limiter les déchets.", "Maison des associations, Gammarth", "sensibilisation", 18, 14, 36.9078, 10.2885),
    ("Nettoyage des berges et découverte de la biodiversité", "Nettoyer les berges du lac puis participer à une observation guidée des oiseaux.", "Les Berges du Lac", "ecologie", 24, 8, 36.8325, 10.2330),
]
# (nom, responsable, téléphone, cas traités)
PARTENAIRES = [
    ("Vétérinaire de garde", "Dr Nadia Gharbi", "71 000 201", ["blesse"]),
    ("Association protection animale", "Youssef Mabrouk", "71 000 202", ["errant", "danger"]),
    ("Service d'hygiène", "Hichem Ayari", "71 000 203", ["mort"]),
    ("Service environnement", "Rim Haddad", "71 000 204", []),
]
# (espèce, cas, animal, nombre, description, lieu, lat, lng, statut, résultat, message)
OBSERVATIONS = [
    ("Chat blessé à la patte", "blesse", "chat", 1, "Il boite de la patte arrière et reste caché près des poubelles.", "Rue Hédi Nouira, La Marsa", 36.8798, 10.3236, "en_cours", "", "Le vétérinaire passe cet après-midi."),
    ("Chiens errants", "errant", "chien", 3, "Trois chiens errants près de l'arrêt de bus, ils aboient sur les passants.", "Avenue Habib Bourguiba, Tunis", 36.8008, 10.1820, "ouvert", "", ""),
    ("Tortue sur la route", "danger", "tortue", 1, "Une tortue traverse la route principale, risque d'être écrasée.", "Route de la Corniche, Gammarth", 36.9080, 10.2905, "resolu", "relache", "Tortue déplacée dans le jardin voisin et relâchée. Merci !"),
    ("Flamants roses", "observation", "oiseau", 25, "Un groupe de flamants roses en train de se nourrir au bord du lac.", "Lac de Tunis, Les Berges du Lac", 36.8310, 10.2280, "ouvert", "", ""),
    ("Hérisson", "observation", "petit", 1, "Vu au crépuscule le long de la haie du parc.", "Parc du Belvédère, Tunis", 36.8248, 10.1760, "ouvert", "", ""),
    ("Cigognes blanches", "observation", "oiseau", 2, "Un couple posé sur un lampadaire.", "Carthage Hannibal", 36.8540, 10.3240, "ouvert", "", ""),
]
PRODUITS = [  # (titre, description, prix, catégorie, statut, téléphone)
    ("Composteur en bois", "Composteur artisanal en bois recyclé, idéal pour jardins et balcons.", "35.00", "artisanat", "disponible", "55 123 456"),
    ("Graines bio locales", "Lot de 10 sachets de graines potagères bio adaptées au climat tunisien.", "12.00", "alimentaire", "disponible", "55 234 567"),
    ("Nichoir à oiseaux", "Nichoir fait main en bois de récup, pour mésanges et moineaux.", "22.00", "artisanat", "disponible", "55 345 678"),
    ("Savon naturel olive", "Savon saponifié à froid, huile d'olive locale, zéro déchet.", "8.50", "artisanat", "vendu", "55 456 789"),
    ("Tote bag coton recyclé", "Sac en coton recyclé imprimé « Protégeons nos espèces ».", "15.00", "vetements", "disponible", ""),
    ("Atelier plantation d'arbres", "Participer à une journée de plantation dans le parc municipal.", "0.00", "services", "disponible", "55 567 890"),
    ("Miel bio du Belvédère", "Miel récolté par un apiculteur urbain du parc du Belvédère.", "20.00", "alimentaire", "disponible", "55 678 901"),
    ("Kit hôtel à insectes", "Kit DIY pour construire un refuge à insectes pollinisateurs.", "28.00", "artisanat", "disponible", "55 789 012"),
]


class Command(BaseCommand):
    help = "Ajoute (ou retire avec --clear) des données de démonstration."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Retire les données de démonstration.")

    def handle(self, *args, **options):
        if options["clear"]:
            return self.clear()

        User = get_user_model()
        try:
            citizen = User.objects.get(username="citoyen")
        except User.DoesNotExist:
            raise CommandError("Le compte « citoyen » n'existe pas.")
        admin = User.objects.filter(username="admin").first() or citizen
        now = timezone.now()

        campaign_titles = [item[0] for item in EVENEMENTS if item[3] in ("sensibilisation", "ecologie")][-5:]
        Evenement.objects.filter(
            organisateur__username__startswith="reco_synthetic_"
        ).exclude(titre__in=campaign_titles).delete()

        for nom, adresse, lat, lng, transports in STATIONS:
            station, created = Station.objects.get_or_create(nom=nom, defaults={"adresse": adresse, "latitude": lat, "longitude": lng})
            if created:
                for type_, n in transports.items():
                    Transport.objects.create(station=station, type=type_, unites_disponibles=n, statut="approuve", propose_par=admin)
        marsa = Station.objects.get(nom="La Marsa")
        # Une proposition de citoyen en attente, pour montrer l'approbation par l'administrateur.
        Transport.objects.get_or_create(station=marsa, type="bus", propose_par=citizen, defaults={"unites_disponibles": 12})
        for nom, resp, tel, cats in EQUIPES:
            Equipe.objects.get_or_create(nom=nom, defaults={"responsable": resp, "telephone": tel, "categories": cats})
        for i, (titre, cat, desc, adresse, statut, prio, lat, lng, msg) in enumerate(SIGNALEMENTS):
            auteur = citizen  # seuls les citoyens signalent
            # L'historique (comptes « demo_… ») réutilise certains titres : on ne le compte pas ici.
            s, created = Signalement.objects.exclude(user__username__startswith="demo_").get_or_create(
                titre=titre,
                defaults={"user": auteur, "categorie": cat, "description": desc, "adresse": adresse, "statut": statut, "priorite": prio, "latitude": lat, "longitude": lng, "equipe": Equipe.pour_categorie(cat)},
            )
            if created:
                Suivi.objects.create(signalement=s, statut="ouvert", equipe=s.equipe, auteur=auteur)
                if statut in ("en_cours", "resolu"):
                    Suivi.objects.create(signalement=s, statut="en_cours", equipe=s.equipe, auteur=admin, commentaire="" if statut == "resolu" else msg)
                if statut == "resolu":
                    Suivi.objects.create(signalement=s, statut="resolu", auteur=admin, commentaire=msg)
        # Signalements de démonstration du compte admin : rendus au citoyen (l'administration ne signale pas).
        Signalement.objects.filter(titre__in=[s[0] for s in SIGNALEMENTS], user=admin).update(user=citizen)
        for titre, desc, lieu, cat, days, hour, lat, lng in EVENEMENTS:
            date = (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
            evt, created = Evenement.objects.get_or_create(
                titre=titre,
                defaults={
                    "organisateur": citizen if days > 5 else admin,
                    "description": desc,
                    "lieu": lieu,
                    "adresse": lieu,
                    "categorie": cat,
                    "date": date,
                    "date_fin": date + timedelta(hours=2),
                    "latitude": lat,
                    "longitude": lng,
                    "statut_moderation": "published",
                    "capacite": 80,
                },
            )
            if created and days > 0:
                evt.participants.add(citizen)
        for nom, resp, tel, cas in PARTENAIRES:
            Partenaire.objects.get_or_create(nom=nom, defaults={"responsable": resp, "telephone": tel, "categories": cas})
        for i, (espece, cas, animal, nb, desc, lieu, lat, lng, statut, resultat, msg) in enumerate(OBSERVATIONS):
            o, created = Observation.objects.get_or_create(
                espece=espece,
                defaults={"user": citizen, "cas": cas, "animal": animal, "nombre": nb, "description": desc, "lieu": lieu, "latitude": lat, "longitude": lng, "statut": statut, "resultat": resultat, "vu_le": now - timedelta(hours=2 + i * 5)},
            )
            if created and o.urgence:
                o.priorite, o.partenaire = o.priorite_initiale(), Partenaire.pour_cas(cas)
                o.save()
                SuiviAnimal.objects.create(observation=o, statut="ouvert", partenaire=o.partenaire, auteur=citizen)
                if statut in ("en_cours", "resolu"):
                    SuiviAnimal.objects.create(observation=o, statut="en_cours", auteur=admin, commentaire="" if statut == "resolu" else msg)
                if statut == "resolu":
                    SuiviAnimal.objects.create(observation=o, statut="resolu", auteur=admin, commentaire=msg)
        for i, (titre, desc, prix, cat, statut, tel) in enumerate(PRODUITS):
            Produit.objects.get_or_create(titre=titre, defaults={"vendeur": admin if i % 2 == 0 else citizen, "description": desc, "prix": prix, "categorie": cat, "statut": statut, "telephone": tel})

        if not Reservation.objects.filter(user=citizen).exists():
            gammarth = Station.objects.get(nom="Gammarth")
            centre = Station.objects.get(nom="Tunis Centre")
            velo = Transport.objects.get(station=marsa, type="velo", statut="approuve")
            bus = Transport.objects.get(station=centre, type="bus", statut="approuve")
            Reservation.objects.create(user=citizen, depart=marsa, arrivee=gammarth, transport=velo, nombre=1, date_depart=(now + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0))
            Reservation.objects.create(user=citizen, depart=centre, arrivee=marsa, transport=bus, nombre=2, statut="annulee", date_depart=(now - timedelta(days=4)).replace(hour=17, minute=30, second=0, microsecond=0))

        n = self.historique_mobilite(now)
        if n:
            self.stdout.write(f"Historique de mobilité : {n} trajets sur {JOURS_HISTORIQUE} jours.")
        n = self.historique_signalements(now, admin)
        if n:
            self.stdout.write(f"Historique des signalements : {n[0]} signalements, {n[1]} messages et {n[2]} sondages dans les salons.")
        n = self.points_noirs_demo(now, admin)
        if n:
            self.stdout.write(f"Points noirs de démonstration : {n} signalements récurrents.")

        self.stdout.write(self.style.SUCCESS("Données de démonstration ajoutées."))

    @transaction.atomic
    def historique_mobilite(self, now):
        """Six mois de trajets passés (de plus en plus nombreux) pour les statistiques et le bilan écologique.

        Les réservations sont créées directement : le stock actuel des stations ne change pas.
        """
        User = get_user_model()
        if User.objects.filter(username__startswith="demo_").exists():
            return 0
        rng = random.Random(2026)  # mêmes données à chaque installation
        users = [User.objects.create_user(f"demo_{slug}", first_name=prenom, last_name=nom) for slug, prenom, nom in CITOYENS_DEMO]
        absents = users[:3]  # ces trois-là oublient souvent leurs réservations
        stations = {s.nom: s for s in Station.objects.all()}
        stock = {}
        for t in Transport.stock():
            stock.setdefault(t.station_id, {})[t.type] = t
        trajets = [(stations[a], stations[b], w) for a, b, w in TRAJETS_FAVORIS if a in stations and b in stations and stock.get(stations[a].pk)]
        if not trajets:
            return 0

        def distance_km(a, b):
            h = sin(radians(b.latitude - a.latitude) / 2) ** 2 + cos(radians(a.latitude)) * cos(radians(b.latitude)) * sin(radians(b.longitude - a.longitude) / 2) ** 2
            return 12742 * asin(sqrt(h))

        creees = 0
        for jours in range(JOURS_HISTORIQUE, 0, -1):
            jour = timezone.localtime(now - timedelta(days=jours))
            # De ~1,5 trajet par jour il y a six mois à ~5 aujourd'hui : l'usage progresse.
            moyenne = (1.5 + 3.5 * (JOURS_HISTORIQUE - jours) / JOURS_HISTORIQUE) * POIDS_JOUR[jour.weekday()] / 9.3
            for _ in range(max(0, round(rng.gauss(moyenne, moyenne / 3)))):
                depart, arrivee, _w = rng.choices(trajets, weights=[w for *_, w in trajets])[0]
                types = list(stock[depart.pk])
                type_ = rng.choices(types, weights=[POIDS_TYPE.get(t, 1) for t in types])[0]
                heure = rng.choices(range(24), weights=POIDS_HEURE)[0]
                date = jour.replace(hour=heure, minute=rng.randrange(0, 60, 5), second=0, microsecond=0)
                nombre = rng.choices([1, 2, 3], weights=[85, 12, 3])[0]
                tirage = rng.random()
                statut = "annulee" if tirage < 0.07 else "confirmee" if tirage < 0.15 else "terminee"
                user = rng.choice(absents) if statut == "confirmee" and rng.random() < 0.6 else rng.choice(users)
                r = Reservation(user=user, depart=depart, arrivee=arrivee, transport=stock[depart.pk][type_], date_depart=date, nombre=nombre, statut=statut)
                if statut == "terminee":
                    minutes = distance_km(depart, arrivee) * 1.3 / VITESSE[type_] * 60 * rng.uniform(0.9, 1.4) + rng.randint(0, 4)
                    r.debut = date + timedelta(minutes=rng.uniform(-5, 12))
                    r.fin = r.debut + timedelta(minutes=max(3, minutes))
                r.save()
                creees += 1
                if statut == "terminee" and rng.random() < RISQUE_PANNE.get(type_, 0):
                    possibles = Panne.PAR_TYPE[type_]
                    problemes = sorted(set(rng.choices(possibles, weights=[POIDS_PROBLEME[p] for p in possibles], k=rng.choice([1, 1, 2]))))
                    p = Panne.objects.create(reservation=r, station=arrivee, type=type_, problemes=problemes, statut="reparee", reparee_le=r.fin + timedelta(days=1))
                    Panne.objects.filter(pk=p.pk).update(created_at=r.fin)
        return creees

    @transaction.atomic
    def historique_signalements(self, now, admin):
        """Six mois de signalements (avec suivi et délais réalistes) et de vie dans les salons, faits par les citoyens de démo.

        Créés directement en base : aucune notification n'est envoyée.
        """
        from core.models import Choix, Habitant, Message, Quartier, Sondage, Vote
        from core.salons import resume_resultat

        User = get_user_model()
        users = list(User.objects.filter(username__startswith="demo_"))
        quartiers = list(Quartier.objects.all())
        if not users or not quartiers or Signalement.objects.filter(user__in=users).exists():
            return None
        rng = random.Random(2027)

        # Chaque citoyen de démo suit un ou deux quartiers.
        habitants = defaultdict(list)
        for u in users:
            h, _ = Habitant.objects.get_or_create(user=u)
            h.accueil_fait = True
            h.save()
            for q in rng.sample(quartiers, rng.choice([1, 1, 2])):
                h.quartiers.add(q)
                habitants[q.pk].append(u)

        def position(q):
            angle, dist = rng.uniform(0, 6.283), q.rayon * 0.75 * sqrt(rng.random())
            return q.latitude + dist * sin(angle) / 111320, q.longitude + dist * cos(angle) / (111320 * cos(radians(q.latitude)))

        cree = 0
        for jours in range(JOURS_HISTORIQUE, 0, -1):
            moyenne = 1 + 1.2 * (JOURS_HISTORIQUE - jours) / JOURS_HISTORIQUE
            for _ in range(max(0, round(rng.gauss(moyenne, 0.7)))):
                cat, _w, (dmin, dmax), titres = rng.choices(SIGNALEMENTS_TYPES, weights=[t[1] for t in SIGNALEMENTS_TYPES])[0]
                q = rng.choice(quartiers)
                lat, lng = position(q)
                date = timezone.localtime(now - timedelta(days=jours)).replace(hour=rng.choices(range(24), weights=POIDS_HEURE)[0], minute=rng.randrange(60), second=0, microsecond=0)
                urgent = rng.random() < 0.1
                delai = timedelta(days=rng.uniform(dmin, dmax) * (0.5 if urgent else 1))
                repare = date + delai < now and rng.random() < 0.92
                en_cours = not repare and date + delai * 0.3 < now
                statut = "resolu" if repare else "en_cours" if en_cours else "ouvert"
                s = Signalement.objects.create(
                    user=rng.choice(users),
                    titre=rng.choice(titres),
                    categorie=cat,
                    description="Signalé par un habitant du quartier. Merci d'intervenir rapidement.",
                    adresse=f"{rng.choice(RUES)}, {q.nom}",
                    latitude=lat,
                    longitude=lng,
                    statut=statut,
                    priorite="urgente" if urgent else rng.choice(["basse", "moyenne", "moyenne"]),
                    equipe=Equipe.pour_categorie(cat),
                )
                Signalement.objects.filter(pk=s.pk).update(created_at=date, updated_at=date + delai if repare else date)
                etapes = [("ouvert", date, s.user, "")]
                if statut != "ouvert":
                    etapes.append(("en_cours", date + delai * 0.3, admin, ""))
                if repare:
                    etapes.append(("resolu", date + delai, admin, "Réparé. Merci pour votre signalement !"))
                for st, quand, auteur, texte in etapes:
                    suivi = Suivi.objects.create(signalement=s, statut=st, equipe=s.equipe if st != "resolu" else None, auteur=auteur, commentaire=texte)
                    Suivi.objects.filter(pk=suivi.pk).update(created_at=quand)
                soutiens = [u for u in rng.sample(users, rng.randint(0, 6 if urgent else 3)) if u != s.user]
                s.soutiens.add(*soutiens)
                cree += 1

        # Vie des salons : messages de voisins et sondages votés.
        messages, sondages = 0, 0
        for q in quartiers:
            voisins = habitants.get(q.pk) or users[:3]
            for _ in range(rng.randint(25, 45)):
                m = Message.objects.create(quartier=q, auteur=rng.choice(voisins), texte=rng.choice(MESSAGES_VOISINS))
                Message.objects.filter(pk=m.pk).update(created_at=now - timedelta(days=rng.uniform(0.2, JOURS_HISTORIQUE)))
                messages += 1
            for question, options in rng.sample(SONDAGES_DEMO, 2):
                debut = now - timedelta(days=rng.uniform(10, JOURS_HISTORIQUE))
                sd = Sondage.objects.create(quartier=q, auteur=admin, question=question, officiel=True, fin=debut + timedelta(days=3), resultat_publie=True)
                Sondage.objects.filter(pk=sd.pk).update(created_at=debut)
                choix = [Choix.objects.create(sondage=sd, texte=t, ordre=i) for i, t in enumerate(options)]
                poids = [rng.randint(1, 5) for _ in choix]
                for u in voisins:
                    Vote.objects.create(sondage=sd, user=u, choix=rng.choices(choix, weights=poids)[0])
                Message.objects.filter(pk=Message.objects.create(quartier=q, auteur=admin, type="sondage", sondage=sd, texte=question, officiel=True).pk).update(created_at=debut)
                Message.objects.filter(pk=Message.objects.create(quartier=q, type="resultat", sondage=sd, texte=resume_resultat(sd)).pk).update(created_at=debut + timedelta(days=3))
                sondages += 1
        return cree, messages, sondages

    @transaction.atomic
    def points_noirs_demo(self, now, admin):
        """Trois endroits où le même problème revient environ chaque mois (voir la page admin « Points noirs »)."""
        from core.models import Quartier
        from infrastructures.points_noirs import centre_cellule, cellule

        User = get_user_model()
        users = list(User.objects.filter(username__startswith="demo_"))
        if not users or Signalement.objects.filter(titre__in=[p[3] for p in POINTS_NOIRS_DEMO]).exists():
            return 0
        rng = random.Random(2028)
        cree = 0
        for nom, rue, cat, titre, nombre, (nord, est) in POINTS_NOIRS_DEMO:
            q = Quartier.objects.filter(nom=nom).first()
            if not q:
                continue
            lat = q.latitude + nord / 111320
            lng = q.longitude + est / (111320 * cos(radians(q.latitude)))
            clat, clng = centre_cellule(cellule(lat, lng))  # tous dans le même carré de 200 m
            for k in range(nombre):
                date = timezone.localtime(now - timedelta(days=150 * (nombre - k) / nombre + rng.uniform(0, 6))).replace(hour=rng.choice([8, 9, 18, 19]), minute=0, second=0, microsecond=0)
                dernier = k == nombre - 1
                s = Signalement.objects.create(
                    user=rng.choice(users),
                    titre=titre,
                    categorie=cat,
                    description="Encore le même problème au même endroit. Il a déjà été réparé plusieurs fois.",
                    adresse=f"{rue}, {nom}",
                    latitude=clat + rng.uniform(-35, 35) / 111320,
                    longitude=clng + rng.uniform(-35, 35) / (111320 * cos(radians(clat))),
                    statut="ouvert" if dernier else "resolu",
                    priorite="urgente" if dernier else "moyenne",
                    equipe=Equipe.pour_categorie(cat),
                )
                Signalement.objects.filter(pk=s.pk).update(created_at=date, updated_at=date)
                suivi = Suivi.objects.create(signalement=s, statut="ouvert", equipe=s.equipe, auteur=s.user)
                Suivi.objects.filter(pk=suivi.pk).update(created_at=date)
                if not dernier:
                    fin = Suivi.objects.create(signalement=s, statut="resolu", auteur=admin, commentaire="Réparé.")
                    Suivi.objects.filter(pk=fin.pk).update(created_at=date + timedelta(days=rng.uniform(1, 3)))
                s.soutiens.add(*[u for u in rng.sample(users, 3) if u != s.user])
                cree += 1
        return cree

    def clear(self):
        stations = Station.objects.filter(nom__in=[s[0] for s in STATIONS])
        n = stations.delete()[0]  # retire aussi leurs transports et leurs réservations
        n += Signalement.objects.filter(titre__in=[s[0] for s in SIGNALEMENTS]).exclude(user__username__startswith="demo_").delete()[0]
        n += Equipe.objects.filter(nom__in=[e[0] for e in EQUIPES]).delete()[0]
        n += Evenement.objects.filter(titre__in=[e[0] for e in EVENEMENTS]).delete()[0]
        n += Observation.objects.filter(espece__in=[o[0] for o in OBSERVATIONS]).delete()[0]
        n += Partenaire.objects.filter(nom__in=[p[0] for p in PARTENAIRES]).delete()[0]
        n += Produit.objects.filter(titre__in=[p[0] for p in PRODUITS]).delete()[0]
        from core.models import Message, Sondage

        demo = get_user_model().objects.filter(username__startswith="demo_")
        # Messages et sondages des salons : leur auteur passerait à « vide », on les retire avant les comptes.
        n += Message.objects.filter(auteur__in=demo).delete()[0]
        n += Sondage.objects.filter(votes__user__in=demo).distinct().delete()[0]
        n += demo.delete()[0]  # et leurs trajets, signalements, votes
        self.stdout.write(self.style.SUCCESS(f"{n} élément(s) de démonstration retiré(s)."))
