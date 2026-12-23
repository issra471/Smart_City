from django.core.management.base import BaseCommand, CommandError

from mobilite.ia import rag
from mobilite.ia.service import IAIndisponible


class Command(BaseCommand):
    help = "Indexe les documents de mobilite/ia/connaissances/ pour le RAG (à relancer après chaque modification)."

    def handle(self, *args, **options):
        try:
            total, recalcules = rag.indexer()
        except IAIndisponible as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"{total} sections indexées ({recalcules} vecteurs recalculés)."))
