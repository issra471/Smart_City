import csv
import os
import sys
import unicodedata
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path

import torch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from evenements.models import Evenement, FavoriEvenement


DEMO_PASSWORD = "smartcity-demo"
SYNTHETIC_USERNAME_PREFIX = "reco_synthetic_"


def _read_csv(path, required_columns):
    if not path.is_file():
        raise CommandError(f"Fichier CSV introuvable : {path}")
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = set(required_columns) - set(reader.fieldnames or ())
        if missing:
            raise CommandError(
                f"Colonnes manquantes dans {path.name} : {', '.join(sorted(missing))}"
            )
        return list(reader)


def _category_code(category):
    normalized = unicodedata.normalize("NFKD", category.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return {
        "culture": "culture",
        "famille": "famille",
        "gastronomie": "gastronomie",
        "loisirs": "loisirs",
        "patrimoine": "patrimoine",
        "sensibilisation": "sensibilisation",
        "sport & nature": "sport_nature",
        "ecologie": "ecologie",
    }.get(normalized, "autre")


def _as_id(value, path, row_number, column):
    try:
        return int(value)
    except (TypeError, ValueError) as error:
        raise CommandError(
            f"Identifiant invalide dans {path.name}, ligne {row_number}, colonne {column}."
        ) from error


class Command(BaseCommand):
    help = "Importe le catalogue synthétique de recommandation dans la base locale de développement."

    def handle(self, *args, **options):
        database_name = str(connection.settings_dict["NAME"])
        database_basename = database_name.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if (
            not settings.DEBUG
            or connection.vendor != "sqlite"
            or "test" in sys.argv[1:2]
            or "PYTEST_CURRENT_TEST" in os.environ
            or database_name == ":memory:"
            or database_name.startswith("file:memory")
            or database_basename.startswith(("test_", "test."))
        ):
            raise CommandError(
                "Import refusé : cette commande est réservée à la base SQLite locale de développement."
            )

        data_dir = settings.BASE_DIR.parent / "ml" / "e3_recommandation" / "data"
        catalogue_path = data_dir / "evenements_catalogue.csv"
        users_path = data_dir / "utilisateurs_synthetiques.csv"
        interactions_path = data_dir / "interactions_synthetiques.csv"

        catalogue_rows = _read_csv(catalogue_path, {"event_id", "titre", "categorie", "date"})
        user_rows = _read_csv(users_path, {"user_id", "profil"})
        interaction_rows = _read_csv(
            interactions_path, {"user_id", "event_id", "poids"}
        )

        events = {}
        for row_number, row in enumerate(catalogue_rows, start=2):
            event_id = _as_id(row["event_id"], catalogue_path, row_number, "event_id")
            if event_id in events:
                raise CommandError(f"Identifiant événement dupliqué : {event_id}")
            try:
                event_date = date.fromisoformat(row["date"])
            except (TypeError, ValueError) as error:
                raise CommandError(
                    f"Date invalide dans {catalogue_path.name}, ligne {row_number}."
                ) from error
            events[event_id] = {
                "titre": row["titre"].strip() or f"Événement synthétique {event_id}",
                "categorie_source": row["categorie"].strip(),
                "date": event_date,
            }

        users = {}
        for row_number, row in enumerate(user_rows, start=2):
            user_id = _as_id(row["user_id"], users_path, row_number, "user_id")
            if user_id in users:
                raise CommandError(f"Identifiant utilisateur dupliqué : {user_id}")
            users[user_id] = row["profil"].strip()

        interaction_weights = {}
        participation_pairs = set()
        favorite_pairs = set()
        for row_number, row in enumerate(interaction_rows, start=2):
            user_id = _as_id(row["user_id"], interactions_path, row_number, "user_id")
            event_id = _as_id(row["event_id"], interactions_path, row_number, "event_id")
            try:
                weight = float(row["poids"])
            except (TypeError, ValueError) as error:
                raise CommandError(
                    f"Poids invalide dans {interactions_path.name}, ligne {row_number}."
                ) from error
            if user_id not in users or event_id not in events:
                raise CommandError(
                    f"Interaction vers un utilisateur ou événement absent, ligne {row_number}."
                )
            if weight <= 0:
                continue
            pair = (user_id, event_id)
            interaction_weights[pair] = max(weight, interaction_weights.get(pair, weight))

        for pair, weight in interaction_weights.items():
            (participation_pairs if weight >= 1 else favorite_pairs).add(pair)

        source_checkpoint_path = (
            settings.BASE_DIR.parent / "ml" / "e3_recommandation" / "reco_model.pt"
        )
        checkpoint = torch.load(
            source_checkpoint_path, map_location="cpu", weights_only=False
        )
        if set(map(int, checkpoint["item2idx"])) != set(events):
            raise CommandError("Les identifiants du catalogue ne correspondent pas à item2idx.")
        if set(map(int, checkpoint["user2idx"])) != set(users):
            raise CommandError("Les identifiants utilisateurs ne correspondent pas à user2idx.")

        if not users:
            raise CommandError("Le CSV utilisateurs ne contient aucun utilisateur.")

        User = get_user_model()
        first_user_id = min(users)
        username_by_id = {
            user_id: f"{SYNTHETIC_USERNAME_PREFIX}{user_id}" for user_id in users
        }

        for user_id, username in username_by_id.items():
            existing_user = User.objects.filter(pk=user_id).first()
            if existing_user and existing_user.get_username() != username:
                raise CommandError(
                    f"L'identifiant utilisateur {user_id} appartient déjà à un compte non synthétique."
                )
            username_owner = User.objects.filter(username=username).exclude(pk=user_id).first()
            if username_owner:
                raise CommandError(f"Le nom d'utilisateur synthétique {username} est déjà utilisé.")

        organizer_id = first_user_id
        for event_id in events:
            existing_event = Evenement.objects.filter(pk=event_id).first()
            if existing_event and (
                existing_event.organisateur_id != organizer_id
                or existing_event.titre != events[event_id]["titre"]
            ):
                raise CommandError(
                    f"L'identifiant événement {event_id} appartient déjà à un événement non synthétique."
                )

        earliest_event_date = min(item["date"] for item in events.values())
        shift_days = max(
            0,
            (timezone.localdate() + timedelta(days=1) - earliest_event_date).days,
        )
        organizer = None
        created_users = 0
        created_events = 0
        created_participations = 0
        created_favorites = 0

        with transaction.atomic():
            for user_id, profile in users.items():
                user, created = User.objects.update_or_create(
                    pk=user_id,
                    defaults={
                        "username": username_by_id[user_id],
                        "first_name": profile[:150],
                        "last_name": "Synthétique",
                    },
                )
                if created or not user.check_password(DEMO_PASSWORD):
                    user.set_password(DEMO_PASSWORD)
                    user.save(update_fields=["password"])
                created_users += int(created)
                if user_id == organizer_id:
                    organizer = user

            for event_id, item in events.items():
                event_datetime = datetime.combine(
                    item["date"] + timedelta(days=shift_days), time(hour=12)
                )
                if timezone.is_aware(timezone.now()):
                    event_datetime = timezone.make_aware(
                        event_datetime, timezone.get_current_timezone()
                    )
                _, created = Evenement.objects.update_or_create(
                    pk=event_id,
                    defaults={
                        "organisateur": organizer,
                        "titre": item["titre"][:150],
                        "description": (
                            f"Événement synthétique de catégorie "
                            f"{item['categorie_source'] or 'autre'}."
                        ),
                        "categorie": _category_code(item["categorie_source"]),
                        "lieu": "À définir",
                        "date": event_datetime,
                        "statut_moderation": "published",
                        "est_reporte": False,
                    },
                )
                created_events += int(created)

            participation_users_by_event = defaultdict(list)
            for user_id, event_id in participation_pairs:
                participation_users_by_event[event_id].append(user_id)
            through = Evenement.participants.through
            existing_participations = set(
                through.objects.filter(
                    evenement_id__in=events,
                    user_id__in=users,
                ).values_list("evenement_id", "user_id")
            )
            new_participations = [
                through(evenement_id=event_id, user_id=user_id)
                for event_id, user_ids in participation_users_by_event.items()
                for user_id in user_ids
                if (event_id, user_id) not in existing_participations
            ]
            through.objects.bulk_create(
                new_participations, ignore_conflicts=True, batch_size=1000
            )
            created_participations = len(new_participations)

            existing_favorites = set(
                FavoriEvenement.objects.filter(
                    evenement_id__in=events,
                    user_id__in=users,
                ).values_list("evenement_id", "user_id")
            )
            new_favorites = [
                FavoriEvenement(evenement_id=event_id, user_id=user_id)
                for user_id, event_id in favorite_pairs
                if (event_id, user_id) not in existing_favorites
            ]
            FavoriEvenement.objects.bulk_create(
                new_favorites, ignore_conflicts=True, batch_size=1000
            )
            created_favorites = len(new_favorites)

        self.stdout.write(self.style.SUCCESS("Import synthétique terminé."))
        self.stdout.write(f"Événements créés : {created_events}")
        self.stdout.write(f"Utilisateurs créés : {created_users}")
        self.stdout.write(f"Réservations/participations créées : {created_participations}")
        self.stdout.write(f"Favoris créés : {created_favorites}")
        self.stdout.write(f"Décalage des dates appliqué : {shift_days} jour(s)")
        self.stdout.write(f"Mot de passe de démonstration commun : {DEMO_PASSWORD}")
