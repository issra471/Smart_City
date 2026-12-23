from django.core.management.base import BaseCommand

from mobilite.ia import lieux
from mobilite.models import Station


class Command(BaseCommand):
    help = "Télécharge depuis OpenStreetMap les lieux qui attirent du monde autour des stations (candidats pour de nouvelles stations)."

    def handle(self, *args, **options):
        n, echecs = lieux.importer(list(Station.objects.all()))
        self.stdout.write(self.style.SUCCESS(f"{n} lieux enregistrés dans {lieux.FICHIER.name}."))
        if echecs:
            self.stdout.write(self.style.WARNING("Non téléchargés (serveur saturé, relancez plus tard) : " + ", ".join(echecs)))
