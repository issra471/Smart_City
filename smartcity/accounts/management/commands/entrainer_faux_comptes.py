"""python manage.py entrainer_faux_comptes : détection de faux comptes à l'inscription (Random Forest)."""
from django.core.management.base import BaseCommand

from accounts.ia import faux_comptes


class Command(BaseCommand):
    help = "Entraîne la détection de faux comptes sur des inscriptions simulées et affiche ses mesures."

    def handle(self, *args, **options):
        m = faux_comptes.entrainer()
        self.stdout.write(f"{m['inscriptions']} inscriptions SIMULÉES, dont {m['test']} jamais vues pendant l'apprentissage :")
        for nom, cle in (("Forêt, risque élevé", "eleve"), ("Forêt, moyen ou élevé", "moyen_ou_plus"), ("Règles simples", "regles")):
            c = m[cle]
            self.stdout.write(f"  {nom:<22} précision {c['precision']:.3f}  rappel {c['rappel']:.3f}  F1 {c['f1']:.3f}")
        self.stdout.write(f"  AUC {m['auc']:.3f}, précision moyenne {m['precision_moyenne']:.3f}")
        self.stdout.write("Part classée en risque élevé, par type d'inscription :")
        for t, part in m["alertes_par_type"].items():
            self.stdout.write(f"  {t:<10} {100 * part:.1f} %")
        self.stdout.write(f"Vrais citoyens signalés (moyen ou élevé) : {100 * m['citoyens_signales']:.1f} %")
        self.stdout.write("Calibration (score moyen annoncé -> part réelle de faux comptes) :")
        for annonce, reel, nombre in m["calibration"]:
            self.stdout.write(f"  {100 * annonce:.0f} % -> {100 * reel:.0f} %  ({nombre} inscriptions)")
        self.stdout.write("Importance des variables :")
        for v, i in m["importances"].items():
            self.stdout.write(f"  {v:<20} {i:.3f}")
        self.stdout.write(self.style.SUCCESS("Modèle enregistré."))
