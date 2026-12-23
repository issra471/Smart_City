"""
Commande Django pour exporter les interactions (participations + favoris) depuis la base.

Crée deux CSV :
  - ml/e3_recommandation/data/interactions_reelles.csv (user_id, event_id, poids, source)
  - ml/e3_recommandation/data/evenements_reels.csv (event_id, categorie, titre)

Poids :
  - Participation seule = 1.0
  - Favori seul = 0.5
  - Participation + Favori = 1.0
"""

import csv
import os
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from evenements.models import Evenement, FavoriEvenement


class Command(BaseCommand):
    help = "Exporte les interactions (participations + favoris) pour le modèle de recommandation."

    def add_arguments(self, parser):
        # Option pour filtrer par statut_moderation (défaut : published)
        parser.add_argument(
            '--statut',
            type=str,
            default='published',
            help='Filtrer par statut_moderation (default: published). Valeurs : pending, published, rejected.',
        )

    def handle(self, *args, **options):
        statut = options.get('statut', 'published')

        # Vérifier que le statut est valide
        statuts_valides = ['pending', 'published', 'rejected']
        if statut not in statuts_valides:
            raise CommandError(f"Statut invalide. Doit être l'un de : {', '.join(statuts_valides)}")

        # Créer le dossier de sortie s'il n'existe pas
        output_dir = Path(__file__).resolve().parent.parent.parent.parent.parent / "ml" / "e3_recommandation" / "data"
        output_dir.mkdir(parents=True, exist_ok=True)

        interactions_file = output_dir / "interactions_reelles.csv"
        evenements_file = output_dir / "evenements_reels.csv"

        try:
            # --- 1. Exporter interactions (participations + favoris) ---
            self.stdout.write(f"Exportation des interactions (statut: {statut})...")

            # Dictionnaire : (user_id, event_id) -> poids
            interactions = {}

            # Charger les événements filtrés
            evenements_qs = Evenement.objects.filter(statut_moderation=statut)

            # Enregistrer poids des participations
            for evenement in evenements_qs:
                for participant in evenement.participants.all():
                    key = (participant.id, evenement.id)
                    interactions[key] = interactions.get(key, 0) + 1.0  # poids participation = 1.0

            # Enregistrer poids des favoris (additionner ou remplacer)
            for favori in FavoriEvenement.objects.filter(evenement__statut_moderation=statut):
                key = (favori.user_id, favori.evenement_id)
                # Si participation + favori -> poids = 1.0
                # Si favori seul -> poids = 0.5
                if key in interactions:
                    # Les deux existent : poids reste 1.0
                    pass
                else:
                    # Favori seul
                    interactions[key] = 0.5

            # Écrire interactions_reelles.csv
            with open(interactions_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['user_id', 'event_id', 'poids', 'source'])

                for (user_id, event_id), poids in sorted(interactions.items()):
                    # Déterminer la source
                    if poids == 1.0:
                        source = 'participation'
                    else:
                        source = 'favori'
                    writer.writerow([user_id, event_id, poids, source])

            nb_interactions = len(interactions)
            self.stdout.write(
                self.style.SUCCESS(f"✓ {nb_interactions} interactions exportées dans {interactions_file}")
            )

            # --- 2. Exporter catalogue d'événements ---
            self.stdout.write("Exportation du catalogue d'événements...")

            with open(evenements_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['event_id', 'categorie', 'titre'])

                for evenement in evenements_qs.values('id', 'categorie', 'titre'):
                    writer.writerow([
                        evenement['id'],
                        evenement['categorie'],
                        evenement['titre'],
                    ])

            nb_evenements = evenements_qs.count()
            self.stdout.write(
                self.style.SUCCESS(f"✓ {nb_evenements} événements exportés dans {evenements_file}")
            )

            self.stdout.write(
                self.style.SUCCESS(f"\n✓ Données prêtes pour l'entraînement du modèle de recommandation.")
            )

        except Exception as e:
            raise CommandError(f"Erreur lors de l'export : {e}")
