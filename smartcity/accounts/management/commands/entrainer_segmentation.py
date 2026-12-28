"""python manage.py entrainer_segmentation : regroupe les citoyens par comportement (K-Means)."""
from django.core.management.base import BaseCommand, CommandError

from accounts.ia import niveaux, segmentation


class Command(BaseCommand):
    help = "Entraîne la segmentation K-Means des citoyens et affiche ses mesures."

    def add_arguments(self, parser):
        parser.add_argument("--source", choices=["auto", "base", "simulation"], default="auto", help="Données d'apprentissage (auto : la base si elle est assez remplie).")

    def handle(self, *args, **options):
        try:
            m, groupes = segmentation.entrainer(options["source"])
            n = niveaux.entrainer(options["source"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"Données : {m['source']} ({m['citoyens']} citoyens)")
        for k, s in m["silhouettes"].items():
            self.stdout.write(f"  k={k}  silhouette {s:.3f}{'  <- retenu' if k == m['k'] else ''}")
        if m["rand_ajuste"] is not None:
            self.stdout.write(f"Accord avec les profils simulés (Rand ajusté) : {m['rand_ajuste']:.3f}")
        for g in groupes:
            self.stdout.write(f"  {g['nom']} : {g['moyennes']}")
        self.stdout.write(f"\nNiveaux d'activité (k=3) : silhouette {n['silhouette']:.3f}" + (f", Rand ajusté {n['rand_ajuste']:.3f}" if n["rand_ajuste"] is not None else ""))
        for nom, (connexions, actions) in n["moyennes"].items():
            self.stdout.write(f"  {nom} : {connexions} connexions et {actions} actions en moyenne")
        self.stdout.write(self.style.SUCCESS("Modèles enregistrés."))
