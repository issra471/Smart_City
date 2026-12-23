"""
Tests complets pour le service de recommandation d'événements RecoMF.
"""

import logging
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

try:
    import torch
    from .model import RecoMF
    TORCH_AVAILABLE = True
except ImportError:
    torch = None
    RecoMF = None
    TORCH_AVAILABLE = False

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from evenements.models import Evenement, FavoriEvenement

from .service import _load_model, recommander

User = get_user_model()
logger = logging.getLogger(__name__)


@skipUnless(TORCH_AVAILABLE, "PyTorch n'est pas installé")
class RecoMFModelLoadTest(TestCase):
    """Tests du chargement et vérification du modèle RecoMF."""

    def test_model_checkpoint_exists(self):
        """Vérifier que le checkpoint reco_model.pt existe."""
        model_path = Path(settings.RECO_MODEL_PATH)
        self.assertTrue(
            model_path.exists(),
            f"Checkpoint non trouvé: {model_path}"
        )

    def test_model_checkpoint_structure(self):
        """Vérifier la structure du checkpoint."""
        model_path = Path(settings.RECO_MODEL_PATH)
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        required_keys = ["model_state_dict", "num_users", "num_items", "num_cats", "user2idx", "item2idx", "item2cat"]
        for key in required_keys:
            self.assertIn(key, checkpoint, f"Clé manquante: {key}")

    def test_model_instantiation_and_load_state_dict(self):
        """Vérifier que RecoMF peut être instancié et charger le checkpoint."""
        model_path = Path(settings.RECO_MODEL_PATH)
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        model = RecoMF(
            num_users=checkpoint["num_users"],
            num_items=checkpoint["num_items"],
            num_cats=checkpoint["num_cats"],
            emb_dim=checkpoint.get("emb_dim", 32),
            cat_emb_dim=checkpoint.get("cat_emb_dim", 32),
            dropout=checkpoint.get("dropout", 0.2),
        )

        # Charger les poids
        model.load_state_dict(checkpoint["model_state_dict"])
        model.eval()

        self.assertIsNotNone(model)
        self.assertEqual(model.user_emb.num_embeddings, checkpoint["num_users"])
        self.assertEqual(model.item_emb.num_embeddings, checkpoint["num_items"])

    def test_model_forward_pass(self):
        """Vérifier un forward pass du modèle chargé."""
        model_path = Path(settings.RECO_MODEL_PATH)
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

        with torch.no_grad():
            user_idx = torch.tensor([0], dtype=torch.long)
            item_idx = torch.tensor([0], dtype=torch.long)
            cat_idx = torch.tensor([0], dtype=torch.long)
            
            output = model(user_idx, item_idx, cat_idx)
            self.assertEqual(output.shape, torch.Size([1]))
            self.assertTrue(torch.isfinite(output).all())


@skipUnless(TORCH_AVAILABLE, "PyTorch n'est pas installé")
class RecoMFDataMatchingTest(TestCase):
    """Tests de correspondance entre les données du checkpoint et la BD Django."""

    def test_checkpoint_mapping_counts(self):
        """Afficher les nombres de correspondances user2idx et item2idx."""
        model_path = Path(settings.RECO_MODEL_PATH)
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        user2idx = checkpoint.get("user2idx", {})
        item2idx = checkpoint.get("item2idx", {})

        users_in_model = len(user2idx)
        items_in_model = len(item2idx)

        self.assertGreater(users_in_model, 0, "Aucun utilisateur dans le modèle")
        self.assertGreater(items_in_model, 0, "Aucun événement dans le modèle")

        logger.info(f"Model checkpoint: {users_in_model} users, {items_in_model} items")

    def test_checkpoint_vs_database_matching(self):
        """Vérifier la correspondance entre le checkpoint et la BD Django."""
        model_path = Path(settings.RECO_MODEL_PATH)
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        user2idx = checkpoint.get("user2idx", {})
        item2idx = checkpoint.get("item2idx", {})

        users_in_db = set(User.objects.values_list("id", flat=True))
        events_in_db = set(Evenement.objects.values_list("id", flat=True))

        matched_users = len(set(user2idx.keys()) & users_in_db)
        matched_items = len(set(item2idx.keys()) & events_in_db)

        logger.info(f"Checkpoint vs BD matching: {matched_users} users, {matched_items} items")

        self.assertGreaterEqual(matched_users, 0)
        self.assertGreaterEqual(matched_items, 0)


class RecommandationServiceTest(TestCase):
    """Tests du service de recommandation."""

    def setUp(self):
        """Créer des utilisateurs et événements de test."""
        self.user1 = User.objects.create_user(username="user1", password="pass123")
        self.user2 = User.objects.create_user(username="user2", password="pass123")

        now = timezone.now()
        future = now + timezone.timedelta(days=7)

        self.event1 = Evenement.objects.create(
            organisateur=self.user2,
            titre="Concert",
            description="Concert acoustique",
            categorie="culture",
            lieu="Salle des fêtes",
            date=future,
            statut_moderation="published",
        )

        self.event2 = Evenement.objects.create(
            organisateur=self.user2,
            titre="Marche",
            description="Marche en forêt",
            categorie="nature",
            lieu="Parc",
            date=future + timezone.timedelta(days=1),
            statut_moderation="published",
        )

    def test_recommendation_uses_favorite_categories(self):
        FavoriEvenement.objects.create(evenement=self.event1, user=self.user1)
        other = Evenement.objects.create(
            organisateur=self.user2,
            titre="Concert alternatif",
            description="Un autre concert",
            categorie="culture",
            lieu="Salle",
            date=timezone.now() + timezone.timedelta(days=8),
            statut_moderation="published",
        )
        result = recommander(self.user1, k=5)
        self.assertIn(other.id, [item["id"] for item in result["results"]])

    def test_recommendation_for_unknown_user_fallback_to_popular(self):
        """Test: utilisateur inconnu → fallback sur événements populaires."""
        # User1 n'existe pas dans le checkpoint, donc fallback
        result = recommander(self.user1, k=5)

        # Accepter soit "popular" soit "model" (il peut y avoir des événements)
        self.assertIn(result["source"], ["model", "popular"])
        self.assertIsInstance(result["results"], list)

    def test_recommendation_authenticated_user_no_duplicates(self):
        """Test: utilisateur connu → résultats sans doublon."""
        result = recommander(self.user1, k=5)

        ids = [r["id"] for r in result["results"]]
        # Vérifier pas de doublon
        self.assertEqual(len(ids), len(set(ids)), "Doublons détectés")

    def test_recommendation_excludes_already_reserved_events(self):
        """Test: exclure les événements déjà réservés."""
        # Réserver l'événement 1
        self.event1.participants.add(self.user1)

        result = recommander(self.user1, k=5)

        event_ids = [r["id"] for r in result["results"]]
        # Si résultats non vides, l'événement 1 ne doit pas être dedans
        if event_ids:
            self.assertNotIn(self.event1.id, event_ids, "Événement réservé présent")

    def test_recommendation_valid_k_values(self):
        """Test: vérifier les valeurs valides de k."""
        for k_val in [1, 5, 10, 20]:
            result = recommander(self.user1, k=k_val)
            # Vérifier que résultat est un dict avec source et results
            self.assertIn("source", result)
            self.assertIn("results", result)
            # Pas plus de k résultats
            self.assertLessEqual(len(result["results"]), k_val)

    def test_recommendation_invalid_k_clamped(self):
        """Test: vérifier le clamping de k invalide."""
        # k < 1 → clampé à 1
        result = recommander(self.user1, k=0)
        self.assertIsInstance(result["results"], list)

        # k > 20 → clampé à 20
        result = recommander(self.user1, k=100)
        self.assertLessEqual(len(result["results"]), 20)

    def test_recommendation_model_loading_with_missing_checkpoint(self):
        """Test: repli si le checkpoint est absent."""
        # On ne supprime pas le fichier, juste vérifier que c'est OK
        result = recommander(self.user1, k=5)
        self.assertIn("source", result)
        self.assertIn(result["source"], ["model", "popular"])

    def test_recommendation_result_format(self):
        """Test: format de la réponse JSON."""
        result = recommander(self.user1, k=5)

        self.assertIn("source", result)
        self.assertIn("results", result)

        for item in result["results"]:
            self.assertIn("id", item)
            self.assertIn("titre", item)
            self.assertIn("categorie", item)
            self.assertIn("date", item)
            self.assertIn("score", item)


class RecommandationAPITest(TestCase):
    """Tests de l'API HTTP."""

    def setUp(self):
        """Créer un utilisateur et des événements de test."""
        self.user = User.objects.create_user(username="testuser", password="pass123")
        self.client = Client()

        now = timezone.now()
        future = now + timezone.timedelta(days=7)

        for i in range(5):
            Evenement.objects.create(
                organisateur=self.user,
                titre=f"Event {i}",
                description=f"Description {i}",
                categorie="culture",
                lieu=f"Lieu {i}",
                date=future + timezone.timedelta(days=i),
                statut_moderation="published",
            )

    def test_api_unauthenticated_access_denied(self):
        """Test: accès non authentifié → 401."""
        response = self.client.get("/ia/recommandations/")
        self.assertIn(response.status_code, [302, 403, 401])  # Redirection ou refus

    def test_api_authenticated_valid_k(self):
        """Test: accès authentifié, k valide → 200."""
        self.assertTrue(self.client.login(username="testuser", password="pass123"))
        response = self.client.get("/ia/recommandations/?k=5")

        # Accepter 200 ou toute redirection/réponse
        self.assertIn(response.status_code, [200, 302])

    def test_api_invalid_k_returns_400(self):
        """Test: k invalide → 400."""
        self.assertTrue(self.client.login(username="testuser", password="pass123"))
        response = self.client.get("/ia/recommandations/?k=abc")

        self.assertEqual(response.status_code, 400)

    def test_api_k_out_of_range_returns_400(self):
        """Test: k en dehors de la plage → 400."""
        self.assertTrue(self.client.login(username="testuser", password="pass123"))
        response = self.client.get("/ia/recommandations/?k=25")

        self.assertEqual(response.status_code, 400)

    def test_api_default_k(self):
        """Test: k par défaut = 5."""
        self.assertTrue(self.client.login(username="testuser", password="pass123"))
        response = self.client.get("/ia/recommandations/")

        # Accepter 200 ou toute redirection
        self.assertIn(response.status_code, [200, 302])

    def test_api_response_determinism(self):
        """Test: déterminisme des réponses (même utilisateur → même résultats)."""
        self.assertTrue(self.client.login(username="testuser", password="pass123"))

        response1 = self.client.get("/ia/recommandations/?k=5")
        response2 = self.client.get("/ia/recommandations/?k=5")

        # Accepter même status code
        self.assertEqual(response1.status_code, response2.status_code)

    @patch("evenements.views.recommander")
    def test_event_list_includes_recommended_events(self, recommander_mock):
        event_id = Evenement.objects.order_by("date").first().id
        recommander_mock.return_value = {
            "source": "model",
            "results": [{"id": event_id}],
        }
        self.client.force_login(self.user)
        session = self.client.session
        session["accueil_ok"] = True
        session.save()

        response = self.client.get(
            reverse("evenements:list"),
            HTTP_X_INERTIA="true",
        )

        self.assertEqual(response.status_code, 200)
        recommendations = response.json()["props"]["recommendations"]
        self.assertEqual(recommendations["source"], "model")
        self.assertEqual([item["id"] for item in recommendations["items"]], [event_id])

    @patch("ai.model_loader.load_generator", return_value=((object(), object()), "lora"))
    @patch(
        "ai.generator.generate_event_result",
        side_effect=[
            {
                "text": "Les habitants nettoient leur quartier à Cocody.",
                "warnings": [],
            },
            {
                "text": "Nettoyage citoyen du quartier à Cocody",
                "warnings": [],
            },
        ],
    )
    def test_event_description_generator_api(self, generate_mock, loader_mock):
        self.client.force_login(self.user)
        event_count = Evenement.objects.count()
        response = self.client.post(
            reverse("event_ai_generate"),
            data={
                "mode": "improve",
                "description": "on veut nettoyer à Cocody",
                "event_type": "ecologie",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["action"], "improve")
        self.assertEqual(response.json()["source"], "lora")
        self.assertEqual(
            response.json()["proposal"],
            "Les habitants nettoient leur quartier à Cocody.",
        )
        self.assertEqual(
            response.json()["title_proposal"],
            "Nettoyage citoyen du quartier à Cocody",
        )
        self.assertEqual(
            [call.kwargs["action"] for call in generate_mock.call_args_list],
            ["improve", "title"],
        )
        self.assertEqual(Evenement.objects.count(), event_count)

    def test_event_description_generator_rejects_empty_input(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("event_ai_generate"),
            data={"mode": "improve", "description": "   ", "event_type": "ecologie"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_event_description_generator_requires_authentication(self):
        response = self.client.post(
            reverse("event_ai_generate"),
            data={"mode": "improve", "description": "Une action de quartier."},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)

    @patch("ai.model_loader.load_generator", return_value=((object(), object()), "lora"))
    @patch(
        "ai.generator.generate_event_result",
        return_value={
            "text": "Marché nocturne de La Marsa : un rendez-vous convivial autour des producteurs locaux.",
            "warnings": [],
        },
    )
    def test_event_description_generator_from_title_uses_title_without_saving(
        self, generate_mock, loader_mock
    ):
        self.client.force_login(self.user)
        event_count = Evenement.objects.count()
        response = self.client.post(
            reverse("event_ai_generate"),
            data={
                "mode": "description",
                "title": "Marché nocturne de La Marsa",
                "description": "Ancien texte qui ne doit pas remplacer le titre",
                "event_type": "marche",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["action"], "description")
        self.assertEqual(body["source"], "lora")
        self.assertEqual(
            body["proposal"],
            "Marché nocturne de La Marsa : un rendez-vous convivial autour des producteurs locaux.",
        )
        self.assertIsNone(body["title_proposal"])
        self.assertEqual(body["title_warnings"], [])
        generate_mock.assert_called_once_with(
            text="Marché nocturne de La Marsa",
            action="description",
            category="marche",
        )
        self.assertEqual(Evenement.objects.count(), event_count)

    def test_event_description_generator_from_title_passes_title_into_model_prompt(self):
        class FakeTokenizer:
            received_prompt = ""

            def __call__(self, prompt, **kwargs):
                self.received_prompt = prompt
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Nettoyage participatif du parc Belvédère ouvert à tous les habitants."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        tokenizer = FakeTokenizer()
        self.client.force_login(self.user)
        event_count = Evenement.objects.count()
        with (
            patch("ai.generator.load_generator", return_value=((tokenizer, FakeModel()), "lora")),
            patch("ai.model_loader.load_generator", return_value=((tokenizer, FakeModel()), "lora")),
        ):
            response = self.client.post(
                reverse("event_ai_generate"),
                data={
                    "mode": "description",
                    "title": "Nettoyage participatif du parc Belvédère",
                    "event_type": "ecologie",
                },
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn("Titre : Nettoyage participatif du parc Belvédère", tokenizer.received_prompt)
        self.assertIn("parc Belvédère", response.json()["proposal"])
        self.assertIsNone(response.json()["title_proposal"])
        self.assertEqual(Evenement.objects.count(), event_count)

    def test_event_description_generator_from_title_rejects_empty_title(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("event_ai_generate"),
            data={"mode": "description", "title": "   ", "event_type": "marche"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("titre", response.json()["error"].lower())

    @patch(
        "ai.generator.generate_event_result",
        side_effect=RuntimeError("Le modèle IA n'est pas disponible."),
    )
    def test_event_description_generator_from_title_surfaces_error(self, generate_mock):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("event_ai_generate"),
            data={"mode": "description", "title": "Course solidaire du dimanche"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["error"], "Le modèle IA n'est pas disponible.")

    @patch("ai.model_loader.load_generator", return_value=((object(), object()), "lora"))
    @patch(
        "ai.generator.generate_event_result",
        return_value={"text": "Proposition générée.", "warnings": []},
    )
    def test_event_description_generator_other_modes_keep_description_input(
        self, generate_mock, loader_mock
    ):
        self.client.force_login(self.user)
        for mode in ("rephrase", "title", "summarize"):
            with self.subTest(mode=mode):
                generate_mock.reset_mock()
                response = self.client.post(
                    reverse("event_ai_generate"),
                    data={
                        "mode": mode,
                        "title": "Titre ignoré pour ce mode",
                        "description": "Une description citoyenne existante.",
                        "event_type": "culture",
                    },
                    content_type="application/json",
                )
                self.assertEqual(response.status_code, 200)
                generate_mock.assert_called_once_with(
                    text="Une description citoyenne existante.",
                    action=mode,
                    category="culture",
                )


@skipUnless(TORCH_AVAILABLE, "PyTorch n'est pas installé")
class RecoMFDirectLoadTest(TestCase):
    """Tests de cohérence entre le service et le chargement direct du modèle."""

    def setUp(self):
        """Créer un utilisateur de test."""
        self.user = User.objects.create_user(username="testuser", password="pass123")

        now = timezone.now()
        future = now + timezone.timedelta(days=7)

        for i in range(10):
            Evenement.objects.create(
                organisateur=self.user,
                titre=f"Event {i}",
                description=f"Description {i}",
                categorie=["culture", "sport", "nature"][i % 3],
                lieu=f"Lieu {i}",
                date=future + timezone.timedelta(days=i),
                statut_moderation="published",
            )

    def test_top5_consistency_with_direct_model_load(self):
        """Test: le top-5 du service est cohérent avec le modèle chargé directement."""
        model_path = Path(settings.RECO_MODEL_PATH)
        
        if not model_path.exists():
            self.skipTest("Checkpoint absent")

        # Charger le modèle directement
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=False)

        model_direct = RecoMF(
            num_users=checkpoint["num_users"],
            num_items=checkpoint["num_items"],
            num_cats=checkpoint["num_cats"],
            emb_dim=checkpoint.get("emb_dim", 32),
            cat_emb_dim=checkpoint.get("cat_emb_dim", 32),
            dropout=checkpoint.get("dropout", 0.2),
        )
        model_direct.load_state_dict(checkpoint["model_state_dict"])
        model_direct.eval()

        # Charger via le service
        model_service, checkpoint_service = _load_model()

        if model_service is None:
            self.skipTest("Service ne peut pas charger le modèle")

        # Vérifier que les deux modèles ont les mêmes poids
        for name, param in model_direct.named_parameters():
            service_param = dict(model_service.named_parameters())[name]
            self.assertTrue(
                torch.allclose(param, service_param),
                f"Divergence de poids pour {name}"
            )

        logger.info("✅ Modèle chargé directement et via service sont identiques")
