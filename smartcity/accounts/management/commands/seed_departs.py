"""Clients fictifs pour tester la prédiction des départs.

    python manage.py seed_departs               # 24 clients (6 par profil), puis compare avec la prédiction
    python manage.py seed_departs --verifier    # compare seulement
    python manage.py seed_departs --clear       # retire uniquement ces clients

Les comptes s'appellent « depart_<profil>_<n> » et n'ont pas de mot de passe : personne ne peut s'y connecter.
"""
import random
from collections import Counter
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.ia.departs import predire
from accounts.models import ConnectionLog, UserProfile
from core.models import Habitant, Message, Quartier

from .seed_kmeans import NOMS, PRENOMS, TEXTES, VILLES

PREFIXE = "depart_"
# Profil -> (risques acceptés, connexions par semaine, de la plus ancienne à la dernière). Écrits à la main,
# indépendamment de la simulation qui sert à l'apprentissage.
PROFILS = {
    "fidele": ({"faible"}, [3, 4, 3, 5, 4, 3, 4, 4, 3, 5, 4, 3]),
    "de_retour": ({"faible"}, [4, 3, 4, 2, 0, 0, 0, 1, 3, 4, 3, 4]),
    "en_baisse": ({"moyen", "eleve"}, [6, 6, 5, 5, 4, 4, 3, 2, 1, 1, 0, 0]),
    "arrete": ({"eleve"}, [4, 5, 4, 4, 5, 4, 5, 0, 0, 0, 0, 0]),
}


class Command(BaseCommand):
    help = "Ajoute (ou retire avec --clear) des clients fictifs pour tester la prédiction des départs."

    def add_arguments(self, parser):
        parser.add_argument("--verifier", action="store_true", help="Compare sans rien ajouter.")
        parser.add_argument("--clear", action="store_true", help="Retire les clients créés par ce script.")

    def handle(self, *args, **options):
        existants = get_user_model().objects.filter(username__startswith=PREFIXE)
        if options["clear"]:
            with transaction.atomic():
                n = existants.count()
                Message.objects.filter(auteur__in=existants).delete()  # sinon conservés sans auteur
                existants.delete()
            self.stdout.write(self.style.SUCCESS(f"{n} clients fictifs retirés."))
            return
        if options["verifier"]:
            if not existants.exists():
                raise CommandError("Aucun client fictif : lancez d'abord « python manage.py seed_departs ».")
        else:
            if existants.exists():
                raise CommandError("Ces clients existent déjà. Utilisez --verifier, ou --clear puis relancez.")
            self.creer()
        self.verifier()

    @transaction.atomic
    def creer(self, par_profil=6):
        quartiers = list(Quartier.objects.all())
        if not quartiers:
            raise CommandError("Il faut au moins un quartier : lancez d'abord « python manage.py migrate ».")
        rng = random.Random(7)
        maintenant = timezone.now()
        logs, messages = [], []

        def moment(semaines_passees):
            return maintenant - timedelta(weeks=semaines_passees, days=rng.uniform(0.1, 6.9))

        for profil, (_, semaines) in PROFILS.items():
            for i in range(par_profil):
                u = get_user_model().objects.create_user(
                    f"{PREFIXE}{profil}_{i + 1}", first_name=rng.choice(PRENOMS), last_name=rng.choice(NOMS), date_joined=maintenant - timedelta(days=rng.randint(100, 300)),
                )
                UserProfile.objects.create(user=u, city=rng.choice(VILLES))
                Habitant.objects.create(user=u, accueil_fait=True)
                for s, prevu in enumerate(semaines):
                    n = max(0, prevu + rng.choice([-1, 0, 0, 1])) if prevu else 0
                    for _ in range(n):
                        date = moment(len(semaines) - 1 - s)
                        logs.append((ConnectionLog(user=u), date))
                        if rng.random() < 0.4:
                            messages.append((Message(quartier=rng.choice(quartiers), auteur=u, texte=rng.choice(TEXTES)), date))
        for modele, champ, paires in ((ConnectionLog, "logged_in_at", logs), (Message, "created_at", messages)):
            objets = modele.objects.bulk_create([o for o, _ in paires])
            for o, (_, date) in zip(objets, paires):  # bulk_create met la date du jour
                setattr(o, champ, date)
            modele.objects.bulk_update(objets, [champ], batch_size=200)
        self.stdout.write(f"{par_profil * len(PROFILS)} clients créés : {len(logs)} connexions, {len(messages)} messages.")

    def verifier(self):
        trouves = {p: Counter() for p in PROFILS}
        for c in predire()[1]:
            nom = c["user"].username
            if nom.startswith(PREFIXE):
                trouves[nom.removeprefix(PREFIXE).rpartition("_")[0]][c["niveau"]] += 1
        self.stdout.write(f"\n{'Profil créé':<14}Risque de départ trouvé")
        for profil, compte in trouves.items():
            detail = ", ".join(f"{n} {niv}{'' if niv in PROFILS[profil][0] else ' (inattendu)'}" for niv, n in compte.most_common()) or "aucun"
            self.stdout.write(f"{profil:<14}{detail}")
        justes = sum(n for p, c in trouves.items() for niv, n in c.items() if niv in PROFILS[p][0])
        self.stdout.write(self.style.SUCCESS(f"{justes} clients sur {sum(c.total() for c in trouves.values())} avec le risque attendu."))
