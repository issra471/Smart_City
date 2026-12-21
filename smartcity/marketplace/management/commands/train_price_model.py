"""Commande Django : réentraînement manuel du modèle d'estimation de prix du Marché local."""
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Exécute le pipeline de données et réentraîne manuellement le modèle d'estimation de prix du Marché local."

    def handle(self, *args, **options):
        from marketplace.ml.train import train_and_evaluate

        self.stdout.write("Démarrage du pipeline de données et de l'entraînement du modèle de prix...")
        meta = train_and_evaluate()
        self.stdout.write(
            self.style.SUCCESS(
                f"Entraînement terminé — modèle retenu : {meta['selected_model_label']} "
                f"(version {meta['version']}, bat baseline : {meta['beats_baseline']})."
            )
        )
