"""python manage.py evaluer_knn : mesure KNN (citoyens similaires) sur la population simulée."""
from django.core.management.base import BaseCommand

from accounts.ia.similaires import K, evaluer


class Command(BaseCommand):
    help = "Mesure si les plus proches voisins d'un citoyen ont le même profil que lui."

    def handle(self, *args, **options):
        m = evaluer()
        self.stdout.write(f"{m['citoyens']} citoyens SIMULÉS, validation croisée en 5 parties. Profil retrouvé grâce aux voisins :")
        for k, s in m["exactitude"].items():
            self.stdout.write(f"  k={k:<3} {100 * s:.1f} %{'  <- utilisé' if k == K else ''}")
        self.stdout.write(f"  Toujours répondre le profil le plus fréquent : {100 * m['hasard']:.1f} %")
