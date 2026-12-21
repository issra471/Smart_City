"""
Service de recommandation d'événements.
Charge le modèle RecoMF depuis reco_model.pt et fournit des recommandations.
"""

import logging
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from evenements.models import Evenement, FavoriEvenement

User = get_user_model()

logger = logging.getLogger(__name__)

# Singleton pour le modèle
_model_instance = None
_model_data = None


def _load_model():
    """
    Charge le checkpoint une seule fois de manière paresseuse.
    Retourne (model, checkpoint_dict) ou (None, None) si erreur.
    """
    global _model_instance, _model_data

    if _model_instance is not None:
        return _model_instance, _model_data

    model_path = getattr(settings, "RECO_MODEL_PATH", Path(__file__).parent.parent.parent / "ml" / "e3_recommandation" / "reco_model.pt")
    model_path = Path(model_path)

    if not model_path.exists():
        logger.warning(f"Modèle RecoMF non trouvé: {model_path}")
        return None, None

    try:
        import torch
        from .model import RecoMF

        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        model = RecoMF(
            num_users=checkpoint["num_users"],
            num_items=checkpoint["num_items"],
            num_cats=checkpoint["num_cats"],
            emb_dim=checkpoint.get("emb_dim", 32),
            cat_emb_dim=checkpoint.get("cat_emb_dim", 32),
            dropout=checkpoint.get("dropout", 0.2),
        )
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()

        _model_instance = model
        _model_data = checkpoint

        # Compter les correspondances
        user2idx = checkpoint.get("user2idx", {})
        item2idx = checkpoint.get("item2idx", {})
        users_in_db = set(User.objects.values_list("id", flat=True))
        events_in_db = set(Evenement.objects.values_list("id", flat=True))
        
        matched_users = len(set(user2idx.keys()) & users_in_db)
        matched_items = len(set(item2idx.keys()) & events_in_db)
        
        logger.info(
            f"Modèle RecoMF chargé: {checkpoint['num_users']} users, {checkpoint['num_items']} items. "
            f"Correspondances BD: {matched_users} users, {matched_items} items"
        )
        return model, checkpoint

    except Exception as e:
        logger.error(f"Erreur lors du chargement du modèle RecoMF: {e}")
        return None, None


def recommander(user_id, k=5):
    """
    Recommande k événements à un utilisateur.

    Args:
        user_id: ID utilisateur Django (int) ou objet User
        k: nombre de recommandations (1-20)

    Returns:
        {
            "source": "model" ou "popular",
            "results": [
                {"id": event_id, "titre": str, "categorie": str, "date": str, "score": float},
                ...
            ]
        }
    """
    k = max(1, min(20, int(k)))
    
    # Normaliser user_id
    if hasattr(user_id, "id"):
        user_id = user_id.id

    model, checkpoint = _load_model()

    # Récupérer les événements à venir, non annulés, publiés
    now = timezone.now()
    events_query = Evenement.objects.filter(
        date__gt=now,
        statut_moderation="published",
        est_reporte=False
    ).exclude(
        organisateur__username__startswith="reco_synthetic_"
    ).values("id", "titre", "categorie", "date")
    
    if not events_query.exists():
        return {"source": "popular", "results": []}

    # Chercher l'utilisateur dans le modèle
    if model is not None and user_id in checkpoint.get("user2idx", {}):
        try:
            import torch

            user_idx = checkpoint["user2idx"][user_id]
            item2idx = checkpoint["item2idx"]
            item2cat = checkpoint["item2cat"]

            # Récupérer les événements réservés par l'utilisateur
            excluded_events = set(
                Evenement.objects.filter(participants=user_id).values_list("id", flat=True)
            )

            scores = {}
            with torch.no_grad():
                for eid in item2idx.keys():
                    # Ignorer si l'événement n'existe pas ou est déjà réservé
                    if eid not in events_query.values_list("id", flat=True) or eid in excluded_events:
                        continue
                    
                    item_idx = item2idx[eid]
                    cat_idx = item2cat.get(eid, 0)

                    u_idx = torch.tensor(user_idx, dtype=torch.long)
                    i_idx = torch.tensor(item_idx, dtype=torch.long)
                    c_idx = torch.tensor(cat_idx, dtype=torch.long)

                    score = model(u_idx.unsqueeze(0), i_idx.unsqueeze(0), c_idx.unsqueeze(0)).item()
                    scores[eid] = score

            # Classer et prendre top-k
            if scores:
                candidates = sorted(scores.items(), key=lambda x: x[1], reverse=True)
                top_k = candidates[:k]

                # Chercher les événements en base
                top_ids = [eid for eid, _ in top_k]
                events_dict = {e["id"]: e for e in events_query.filter(id__in=top_ids)}

                results = []
                for eid, score in top_k:
                    if eid in events_dict:
                        evt = events_dict[eid]
                        results.append({
                            "id": evt["id"],
                            "titre": evt["titre"],
                            "categorie": evt["categorie"],
                            "date": evt["date"].isoformat(),
                            "score": float(score),
                        })

                if results:
                    return {"source": "model", "results": results}

        except Exception as e:
            logger.error(f"Erreur lors de la recommandation avec le modèle pour user {user_id}: {e}")

    # Fallback: événements populaires
    personalized = _personalized_events(user_id, k, events_query)
    if personalized["results"]:
        return personalized
    return _popular_events(user_id, k, events_query)


def _personalized_events(user_id, k, events_query):
    """Recommandation hybride légère pour les nouveaux comptes.

    Elle utilise les catégories des participations et favoris pour proposer
    des événements pertinents avant qu'un entraînement RecoMF complet soit possible.
    """
    excluded = set(
        Evenement.objects.filter(participants=user_id).values_list("id", flat=True)
    )

    category_weights = {}
    participating_categories = (
        Evenement.objects.filter(participants=user_id)
        .values_list("categorie", flat=True)
    )
    favorite_categories = (
        Evenement.objects.filter(favoris__user_id=user_id)
        .values_list("categorie", flat=True)
    )
    for category in participating_categories:
        category_weights[category] = category_weights.get(category, 0.0) + 2.0
    for category in favorite_categories:
        category_weights[category] = category_weights.get(category, 0.0) + 1.5

    if not category_weights:
        return {"source": "popular", "results": []}

    candidates = list(events_query.exclude(id__in=excluded))
    ranked = sorted(
        candidates,
        key=lambda event: (
            category_weights.get(event["categorie"], 0.0),
            event["date"],
        ),
        reverse=True,
    )

    results = [
        {
            "id": event["id"],
            "titre": event["titre"],
            "categorie": event["categorie"],
            "date": event["date"].isoformat(),
            "score": float(category_weights.get(event["categorie"], 0.0)),
        }
        for event in ranked[:k]
    ]
    return {"source": "model", "results": results}


def _popular_events(user_id, k, events_query=None):
    """
    Retourne les k événements les plus populaires.
    Popularité = nombre de participants.
    """
    if events_query is None:
        now = timezone.now()
        events_query = Evenement.objects.filter(
            date__gt=now,
            statut_moderation="published",
            est_reporte=False
        ).values("id", "titre", "categorie", "date")

    # Exclure ceux de l'utilisateur
    excluded = set(
        Evenement.objects.filter(participants=user_id).values_list("id", flat=True)
    )

    # Classer par nombre de participants
    events = events_query.exclude(id__in=excluded)
    popular = []

    for evt in events:
        try:
            nb_participants = Evenement.objects.get(id=evt["id"]).nb_participants
            popular.append((evt, nb_participants))
        except Evenement.DoesNotExist:
            continue

    popular.sort(key=lambda x: x[1], reverse=True)

    results = []
    for evt, _ in popular[:k]:
        results.append({
            "id": evt["id"],
            "titre": evt["titre"],
            "categorie": evt["categorie"],
            "date": evt["date"].isoformat(),
            "score": 0.0,
        })

    return {"source": "popular", "results": results}

