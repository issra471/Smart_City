"""python manage.py entrainer_departs : prédiction des clients qui vont partir (réseau de neurones)."""
from django.core.management.base import BaseCommand

from accounts.ia import departs


class Command(BaseCommand):
    help = "Entraîne le réseau de neurones sur des clients simulés et affiche ses mesures."

    def handle(self, *args, **options):
        m = departs.entrainer()
        self.stdout.write(f"{m['clients']} clients SIMULÉS pour apprendre, {m['test']} autres pour tester ({100 * m['partis']:.0f} % partent).")
        self.stdout.write(f"AUC : réseau {m['auc']:.3f}, régression logistique {m['auc_logistique']:.3f}, durée d'absence seule {m['auc_regle']:.3f}")
        for nom, cle in (("Réseau, risque élevé", "eleve"), ("Réseau, moyen ou élevé", "moyen_ou_plus"), (f"Règle : absent {m['regle_semaines']} sem.", "regle")):
            c = m[cle]
            self.stdout.write(f"  {nom:<24} précision {c['precision']:.3f}  rappel {c['rappel']:.3f}  F1 {c['f1']:.3f}")
        self.stdout.write("Calibration (risque annoncé -> part réellement partie) :")
        for annonce, reel, nombre in m["calibration"]:
            self.stdout.write(f"  {100 * annonce:.0f} % -> {100 * reel:.0f} %  ({nombre} clients)")
        self.stdout.write(self.style.SUCCESS("Modèle enregistré."))
