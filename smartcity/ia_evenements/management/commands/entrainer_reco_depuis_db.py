import copy
import os
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.optim as optim
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from torch.utils.data import DataLoader, Dataset

from evenements.models import Evenement, FavoriEvenement
from ia_evenements.model import RecoMF


SEED = 42
NUM_NEGATIVES = 4
NUM_EPOCHS = 50
BATCH_SIZE = 512


class RecoInteractionDataset(Dataset):
    def __init__(self, rows, user2idx, item2idx, item2cat):
        self.user_idxs = [user2idx[int(user_id)] for user_id in rows["user_id"]]
        self.item_idxs = [item2idx[int(event_id)] for event_id in rows["event_id"]]
        self.weights = rows["poids"].astype(float).tolist()
        self.item2cat = item2cat
        self.idx2item = {index: item_id for item_id, index in item2idx.items()}
        self.item_cat_idxs = [
            item2cat[self.idx2item[item_idx]]
            for item_idx in range(len(item2idx))
        ]
        self.num_items = len(item2idx)
        self.user_items = {}
        for user_idx, item_idx in zip(self.user_idxs, self.item_idxs):
            self.user_items.setdefault(user_idx, set()).add(item_idx)

    def __len__(self):
        return len(self.user_idxs)

    def __getitem__(self, index):
        user_idx = self.user_idxs[index]
        item_idx = self.item_idxs[index]
        negatives = []
        for _ in range(100):
            candidate = np.random.randint(0, self.num_items)
            if candidate not in self.user_items.get(user_idx, set()) and len(negatives) < NUM_NEGATIVES:
                negatives.append(candidate)
        while len(negatives) < NUM_NEGATIVES:
            negatives.append(np.random.randint(0, self.num_items))
        return {
            "user_idx": torch.tensor(user_idx, dtype=torch.long),
            "item_idx": torch.tensor(item_idx, dtype=torch.long),
            "cat_idx": torch.tensor(self.item_cat_idxs[item_idx], dtype=torch.long),
            "neg_items": torch.tensor(negatives, dtype=torch.long),
            "neg_cats": torch.tensor(
                [self.item_cat_idxs[item] for item in negatives],
                dtype=torch.long,
            ),
            "weight": torch.tensor(self.weights[index], dtype=torch.float),
        }


def _recall_at_k(model, users, excluded, targets, user2idx, item2idx, item2cat, device, k=5):
    recalls = []
    model.eval()
    with torch.no_grad():
        for user_id in users:
            target_items = targets.get(user_id, set())
            if not target_items:
                continue
            candidates = [
                event_id
                for event_id in item2idx
                if event_id not in excluded.get(user_id, set())
            ]
            if not candidates:
                recalls.append(0.0)
                continue
            user_tensor = torch.full(
                (len(candidates),),
                user2idx[user_id],
                dtype=torch.long,
                device=device,
            )
            item_tensor = torch.tensor(
                [item2idx[event_id] for event_id in candidates],
                dtype=torch.long,
                device=device,
            )
            category_tensor = torch.tensor(
                [item2cat[event_id] for event_id in candidates],
                dtype=torch.long,
                device=device,
            )
            scores = model(user_tensor, item_tensor, category_tensor).cpu().tolist()
            ranked = sorted(
                zip(candidates, scores),
                key=lambda pair: pair[1],
                reverse=True,
            )[:k]
            recalls.append(
                len({event_id for event_id, _ in ranked} & target_items)
                / len(target_items)
            )
    return sum(recalls) / len(recalls) if recalls else 0.0


class Command(BaseCommand):
    help = "Entraîne RecoMF depuis les participations et favoris présents en base Django."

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
                "Entraînement refusé : cette commande est réservée à la base SQLite locale de développement."
            )

        model_path = Path(settings.RECO_MODEL_PATH).resolve()
        original_checkpoint = (
            settings.BASE_DIR.parent
            / "ml"
            / "e3_recommandation"
            / "reco_model.pt"
        ).resolve()
        if model_path == original_checkpoint:
            raise CommandError(
                "Le checkpoint reco_model.pt est protégé. Configurez RECO_MODEL_PATH "
                "vers reco_model_from_db.pt avant l'entraînement."
            )

        User = get_user_model()
        users_in_db = set(User.objects.values_list("pk", flat=True))
        event_rows = list(Evenement.objects.order_by("pk").values_list("pk", "categorie"))
        if not users_in_db or not event_rows:
            raise CommandError("La base doit contenir des utilisateurs et des événements.")

        interaction_weights = {}
        for user_id, event_id in Evenement.participants.through.objects.values_list(
            "user_id", "evenement_id"
        ):
            interaction_weights[(int(user_id), int(event_id))] = 1.0
        for user_id, event_id in FavoriEvenement.objects.values_list(
            "user_id", "evenement_id"
        ):
            pair = (int(user_id), int(event_id))
            interaction_weights[pair] = max(interaction_weights.get(pair, 0.0), 0.5)

        if not interaction_weights:
            raise CommandError(
                "Aucune interaction trouvée : il faut des participations ou des favoris."
            )

        item_ids = [int(event_id) for event_id, _ in event_rows]
        category_by_event = {
            int(event_id): category for event_id, category in event_rows
        }
        category_ids = {
            category: index
            for index, category in enumerate(sorted(set(category_by_event.values())))
        }
        item2cat = {
            event_id: category_ids[category_by_event[event_id]]
            for event_id in item_ids
        }
        user_ids = sorted({user_id for user_id, _ in interaction_weights})
        user2idx = {user_id: index for index, user_id in enumerate(user_ids)}
        item2idx = {event_id: index for index, event_id in enumerate(item_ids)}

        rows = pd.DataFrame(
            [
                {"user_id": user_id, "event_id": event_id, "poids": weight}
                for (user_id, event_id), weight in interaction_weights.items()
            ]
        ).sort_values(
            ["poids", "user_id", "event_id"],
            ascending=[False, True, True],
        ).reset_index(drop=True)

        train_rows, validation_rows, test_rows = [], [], []
        for user_id in user_ids:
            user_rows = rows[rows["user_id"] == user_id].copy()
            user_rows = user_rows.sample(frac=1.0, random_state=SEED).reset_index(drop=True)
            count = len(user_rows)
            train_count = max(int(count * 0.8), 1)
            validation_count = max(int(count * 0.1), 1)
            train_rows.append(user_rows.iloc[:train_count])
            validation_rows.append(
                user_rows.iloc[train_count:train_count + validation_count]
            )
            test_rows.append(user_rows.iloc[train_count + validation_count:])

        train_data = pd.concat(train_rows, ignore_index=True)
        validation_data = pd.concat(validation_rows, ignore_index=True)
        test_data = pd.concat(test_rows, ignore_index=True)
        train_pairs = set(zip(train_data["user_id"], train_data["event_id"]))
        validation_pairs = set(
            zip(validation_data["user_id"], validation_data["event_id"])
        )
        test_pairs = set(zip(test_data["user_id"], test_data["event_id"]))
        validation_users = sorted(set(validation_data["user_id"]))
        test_users = sorted(set(test_data["user_id"]))
        validation_excluded = {
            user_id: {
                event_id for pair_user, event_id in train_pairs if pair_user == user_id
            }
            for user_id in validation_users
        }
        test_excluded = {
            user_id: {
                event_id
                for pair_user, event_id in train_pairs | validation_pairs
                if pair_user == user_id
            }
            for user_id in test_users
        }
        validation_targets = {
            user_id: {
                event_id
                for pair_user, event_id in validation_pairs
                if pair_user == user_id
            }
            for user_id in validation_users
        }
        test_targets = {
            user_id: {
                event_id for pair_user, event_id in test_pairs if pair_user == user_id
            }
            for user_id in test_users
        }

        random.seed(SEED)
        np.random.seed(SEED)
        torch.manual_seed(SEED)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(SEED)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dataset = RecoInteractionDataset(
            train_data, user2idx, item2idx, item2cat
        )
        loader = DataLoader(dataset, batch_size=BATCH_SIZE, shuffle=True)
        model = RecoMF(
            num_users=len(user2idx),
            num_items=len(item2idx),
            num_cats=len(category_ids),
        ).to(device)
        optimizer = optim.Adam(model.parameters(), lr=5e-3, weight_decay=1e-5)
        loss_function = nn.BCEWithLogitsLoss(reduction="none")
        best_recall = float("-inf")
        best_epoch = 0
        best_state = None
        patience = 0

        self.stdout.write(
            f"Interactions: {len(rows)} | utilisateurs: {len(user2idx)} | "
            f"événements: {len(item2idx)} | appareil: {device}"
        )
        for epoch in range(NUM_EPOCHS):
            model.train()
            total_loss = 0.0
            for batch in loader:
                user_tensor = batch["user_idx"].to(device)
                item_tensor = batch["item_idx"].to(device)
                category_tensor = batch["cat_idx"].to(device)
                negative_items = batch["neg_items"].to(device)
                negative_categories = batch["neg_cats"].to(device)
                weights = batch["weight"].to(device)

                positive_logits = model(user_tensor, item_tensor, category_tensor)
                negative_logits = model(
                    user_tensor.unsqueeze(1)
                    .expand(-1, NUM_NEGATIVES)
                    .reshape(-1),
                    negative_items.reshape(-1),
                    negative_categories.reshape(-1),
                ).reshape(user_tensor.shape[0], NUM_NEGATIVES)
                positive_loss = (
                    loss_function(positive_logits, torch.ones_like(positive_logits))
                    * weights
                )
                negative_loss = loss_function(
                    negative_logits, torch.zeros_like(negative_logits)
                ).mean(dim=1)
                batch_loss = (positive_loss + negative_loss).mean()
                optimizer.zero_grad()
                batch_loss.backward()
                optimizer.step()
                total_loss += batch_loss.item()

            current_recall = _recall_at_k(
                model,
                validation_users,
                validation_excluded,
                validation_targets,
                user2idx,
                item2idx,
                item2cat,
                device,
            )
            if current_recall > best_recall:
                best_recall = current_recall
                best_epoch = epoch + 1
                best_state = copy.deepcopy(model.state_dict())
                patience = 0
            else:
                patience += 1

            if epoch == 0 or (epoch + 1) % 5 == 0:
                self.stdout.write(
                    f"Époque {epoch + 1}/{NUM_EPOCHS} | "
                    f"perte={total_loss / len(loader):.4f} | "
                    f"Recall@5 validation={current_recall:.4f}"
                )
            if patience >= 5:
                self.stdout.write(f"Arrêt anticipé à l'époque {epoch + 1}.")
                break

        if best_state is None:
            raise CommandError("L'entraînement n'a produit aucun modèle valide.")
        model.load_state_dict(best_state)
        model.eval()
        model_test_recall = _recall_at_k(
            model,
            test_users,
            test_excluded,
            test_targets,
            user2idx,
            item2idx,
            item2cat,
            device,
        )
        popularity = train_data["event_id"].value_counts().to_dict()
        popular_recalls = []
        for user_id in test_users:
            targets = test_targets.get(user_id, set())
            if not targets:
                continue
            candidates = [
                event_id
                for event_id in item_ids
                if event_id not in test_excluded.get(user_id, set())
            ]
            top_items = sorted(
                candidates,
                key=lambda event_id: popularity.get(event_id, 0),
                reverse=True,
            )[:5]
            popular_recalls.append(
                len(set(top_items) & targets) / len(targets)
            )
        popular_test_recall = (
            sum(popular_recalls) / len(popular_recalls) if popular_recalls else 0.0
        )

        checkpoint = {
            "model_state_dict": {
                name: tensor.detach().cpu()
                for name, tensor in model.state_dict().items()
            },
            "user2idx": user2idx,
            "item2idx": item2idx,
            "item2cat": item2cat,
            "num_users": len(user2idx),
            "num_items": len(item2idx),
            "num_cats": len(category_ids),
            "emb_dim": 32,
            "cat_emb_dim": 32,
            "dropout": 0.2,
            "ensemble_weights": {"a": 1.0, "b": 0.0, "c": 0.0},
            "test_metrics": {
                "popular": popular_test_recall,
                "recmf": model_test_recall,
            },
            "best_epoch": best_epoch,
            "seed": SEED,
            "training_source": "Django participants and FavoriEvenement",
        }
        model_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = model_path.with_name(model_path.name + ".tmp")
        try:
            torch.save(checkpoint, temporary_path)
            os.replace(temporary_path, model_path)
        finally:
            temporary_path.unlink(missing_ok=True)

        self.stdout.write(self.style.SUCCESS("Entraînement RecoMF depuis Django terminé."))
        self.stdout.write(f"Checkpoint créé : {model_path}")
        self.stdout.write(f"Source : {checkpoint['training_source']}")
        self.stdout.write(
            f"Interactions : {len(rows)} "
            f"(participations={sum(weight >= 1 for weight in interaction_weights.values())}, "
            f"favoris={sum(weight < 1 for weight in interaction_weights.values())})"
        )
        self.stdout.write(f"Meilleure époque : {best_epoch}")
        self.stdout.write(f"Recall@5 test RecoMF : {model_test_recall:.4f}")
        self.stdout.write(f"Recall@5 test populaires : {popular_test_recall:.4f}")
