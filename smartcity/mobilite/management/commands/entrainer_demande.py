"""python manage.py entrainer_demande : entraîne la prédiction des départs et retours de véhicules."""

from django.core.management.base import BaseCommand, CommandError

from mobilite.ia import prediction


class Command(BaseCommand):
    help = "Entraîne les modèles de prédiction de la demande (départs et retours par station, type et heure) et affiche leur précision."

    def add_arguments(self, parser):
        parser.add_argument("--jours-test", type=int, default=28, help="Semaines les plus récentes gardées pour l'évaluation (en jours).")

    def handle(self, *args, **options):
        try:
            m = prediction.entrainer(jours_test=options["jours_test"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"{m['reservations']} réservations, {m['creneaux']} créneaux station × type × heure.")
        self.stdout.write(f"Évaluation du {m['test_du']} au {m['test_au']} ({m['jours_test']} jours jamais vus pendant l'apprentissage) :")
        for cible in ("departs", "retours"):
            c = m[cible]
            gain = 100 * (1 - c["deviance_modele"] / c["deviance_reference"]) if c["deviance_reference"] else 0
            self.stdout.write(f"  {cible.capitalize()} :")
            self.stdout.write(f"    déviance de Poisson      {c['deviance_modele']:.4f}  (référence « moyenne des 8 dernières semaines » : {c['deviance_reference']:.4f}, soit {gain:.0f} % d'erreur en moins)")
            self.stdout.write(f"    erreur par station/sem.  {c['mae_semaine_modele']:.2f} véhicule  (référence : {c['mae_semaine_reference']:.2f} ; en moyenne {c['moyenne_semaine']:.2f} par station et par semaine)")
            self.stdout.write(f"    profil des heures        corrélation {c['correlation_horaire']:.2f} avec la réalité (heures de pointe)")
            self.stdout.write(f"    total sur la période     réel {c['total_reel']:.0f}, prévu {c['total_prevu']:.0f}")
        self.stdout.write(self.style.SUCCESS(f"Modèle enregistré : {prediction.FICHIER}"))
