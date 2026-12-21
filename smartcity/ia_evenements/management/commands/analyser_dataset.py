"""
Commande Django pour analyser le CSV Haute-Garonne.

Affiche :
  - Les colonnes
  - 5 lignes d'exemple
  - Le nombre de lignes
  - Le séparateur et l'encodage détectés

Usage :
  python manage.py analyser_dataset
"""

import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Analyse le CSV Haute-Garonne (colonnes, séparateur, encodage, aperçu)."

    def handle(self, *args, **options):
        project_root = Path(__file__).resolve().parent.parent.parent.parent.parent
        ml_dir = project_root / "ml" / "e3_recommandation"
        data_dir = ml_dir / "data"

        input_file = data_dir / "haute_garonne" / "lagenda-de-haute-garonne-environnement.csv"

        if not input_file.exists():
            raise CommandError(f"❌ Fichier source non trouvé : {input_file}")

        self.stdout.write(f"📖 Analyse de {input_file}...\n")

        # Essayer différents séparateurs et encodages
        for sep in [',', ';', '\t']:
            for enc in ['utf-8', 'latin-1', 'iso-8859-1']:
                try:
                    rows = []
                    with open(input_file, 'r', encoding=enc) as f:
                        reader = csv.DictReader(f, delimiter=sep)
                        for idx, row in enumerate(reader):
                            if idx < 5:
                                rows.append(row)
                            else:
                                nb_lines = idx + 1
                                break
                        else:
                            nb_lines = len(rows)

                    # Succès !
                    self.stdout.write(self.style.SUCCESS(f"✓ Séparateur détecté : {repr(sep)}"))
                    self.stdout.write(self.style.SUCCESS(f"✓ Encodage détecté : {enc}\n"))

                    # Afficher les colonnes
                    columns = list(reader.fieldnames) if rows else []
                    if not columns and rows:
                        columns = list(rows[0].keys())

                    self.stdout.write(f"📊 Colonnes ({len(columns)}):")
                    for col in columns:
                        self.stdout.write(f"  - {col}")

                    # Afficher les 5 lignes
                    self.stdout.write(f"\n📋 Premières 5 lignes :")
                    for idx, row in enumerate(rows, 1):
                        self.stdout.write(f"\n  Ligne {idx}:")
                        for key, value in row.items():
                            # Tronquer les valeurs longues
                            val_str = str(value)[:80]
                            self.stdout.write(f"    {key}: {val_str}")

                    # Afficher le nombre de lignes
                    self.stdout.write(f"\n📈 Total : {nb_lines} lignes")

                    return

                except (UnicodeDecodeError, ValueError):
                    continue

        raise CommandError("❌ Impossible de lire le fichier (séparateur/encodage non trouvé)")
