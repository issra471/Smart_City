from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import patch
import importlib.util

from django.test import SimpleTestCase, tag

from ai.config import ADAPTER_DIR
from ai.generator import (
    _invented_number_tokens,
    correct,
    generate_description_from_title,
    generate_event_result,
    generate_event_text,
    generate_title,
    summarize,
)
from ai.model_loader import load_generator
from ai.prompts import build_prompt

ML_AVAILABLE = (
    importlib.util.find_spec("torch") is not None
    and importlib.util.find_spec("transformers") is not None
    and importlib.util.find_spec("peft") is not None
)


class EventTextGeneratorTests(SimpleTestCase):
    def test_empty_input_is_rejected_before_model_load(self):
        with patch("ai.generator.load_generator") as load_model:
            with self.assertRaises(ValueError):
                generate_event_text("   ")
        load_model.assert_not_called()

    def test_long_input_is_truncated_and_reported(self):
        class FakeTokenizer:
            received = ""

            def __call__(self, prompt, **kwargs):
                self.received = prompt
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Une activité citoyenne est proposée."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        tokenizer = FakeTokenizer()
        with patch("ai.generator.load_generator", return_value=((tokenizer, FakeModel()), "lora")):
            result = generate_event_result("A" * 6500)

        self.assertIn("tronquée", result["warnings"][0])
        self.assertLessEqual(len(tokenizer.received), 6200)

    def test_post_filter_detects_numbers_not_in_source(self):
        self.assertEqual(_invented_number_tokens("Nettoyage à Cocody.", "Rendez-vous à 15 h."), ["15"])

    def test_generation_reports_unprovided_number(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Rendez-vous à 15 h pour le nettoyage."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        with patch(
            "ai.generator.load_generator",
            return_value=((FakeTokenizer(), FakeModel()), "lora"),
        ):
            result = generate_event_result("Nettoyage à Cocody.")
        self.assertTrue(any("Vérifiez les chiffres" in warning for warning in result["warnings"]))

    def test_generation_uses_fast_action_specific_output_limits(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Proposition citoyenne."

        class FakeModel:
            calls = []

            def generate(self, **kwargs):
                self.calls.append(kwargs)
                return [object()]

        model = FakeModel()
        with patch("ai.generator.load_generator", return_value=((FakeTokenizer(), model), "lora")):
            generate_event_result("Nettoyage à Cocody.", action="title")
            generate_event_result("Nettoyage à Cocody.", action="summarize")

        self.assertEqual([call["num_beams"] for call in model.calls], [1, 1])
        self.assertEqual([call["max_new_tokens"] for call in model.calls], [40, 96])

    def test_low_quality_generation_uses_fact_preserving_event_fallback(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Cocody, les habitants prennent part à la nettoyage."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        with patch(
            "ai.generator.load_generator",
            return_value=((FakeTokenizer(), FakeModel()), "lora"),
        ):
            result = generate_event_result(
                "on fait nettoyage de quartier a Cocody et les gens du coin participe",
                action="rephrase",
                category="ecologie",
            )

        self.assertEqual(
            result["text"],
            "À Cocody, les habitants se mobilisent pour nettoyer le quartier.",
        )

    def test_tree_generation_rejects_malformed_action_for_every_mode(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Les habitants mettent en oeuvre les arbres à Yopougon."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        expected = {
            "improve": "À Yopougon, les habitants participent à la plantation d'arbres.",
            "rephrase": "À Yopougon, les habitants se mobilisent pour planter des arbres.",
            "title": "Plantation participative d'arbres à Yopougon",
            "summarize": "Plantation d'arbres avec les habitants à Yopougon.",
        }
        with patch(
            "ai.generator.load_generator",
            return_value=((FakeTokenizer(), FakeModel()), "lora"),
        ):
            for action, proposal in expected.items():
                with self.subTest(action=action):
                    result = generate_event_result(
                        "On veut planter des arbres avec les habitants de Yopougon pour rendre le quartier plus vert.",
                        action=action,
                        category="ecologie",
                    )
                    self.assertEqual(result["text"], proposal)

    def test_tree_fallback_preserves_unlisted_quartier_name(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Les habitants mettent en oeuvre les arbres."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        with patch(
            "ai.generator.load_generator",
            return_value=((FakeTokenizer(), FakeModel()), "lora"),
        ):
            result = generate_event_result(
                "l'evenement consiste au nettoyage de quartier ariena soghra",
                action="improve",
            )

        self.assertEqual(
            result["text"],
            "À Ariena Soghra, une opération de nettoyage du quartier est proposée.",
        )

    def test_title_keeps_place_from_generated_description(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Les habitants mettent en oeuvre le quartier."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        with patch(
            "ai.generator.load_generator",
            return_value=((FakeTokenizer(), FakeModel()), "lora"),
        ):
            result = generate_event_result(
                "À Ariena Soghra, une opération de nettoyage du quartier est proposée.",
                action="title",
            )

        self.assertEqual(
            result["text"],
            "Nettoyage citoyen du quartier à Ariena Soghra",
        )

    def test_title_summary_and_correction_modes(self):
        with patch("ai.generator.generate_event_text") as generate:
            generate_title("Description")
            summarize("Description")
            correct("Description")
        self.assertEqual(
            [call.kwargs["action"] for call in generate.call_args_list],
            ["title", "summarize", "correct"],
        )

    def test_prompts_match_training_instructions(self):
        self.assertEqual(
            build_prompt("rephrase", "Texte", "ecologie"),
            "Reformule clairement cette description sans ajouter d'information. "
            "Catégorie : ecologie.\nDescription : Texte",
        )
        self.assertEqual(
            build_prompt("title", "Texte", "ecologie"),
            "Génère un titre court à partir de cette description. "
            "Catégorie : ecologie.\nDescription : Texte",
        )
        self.assertEqual(
            build_prompt("description", "Marché nocturne de La Marsa", "marche"),
            "Génère une description citoyenne claire à partir de ce titre sans ajouter de fait. "
            "Catégorie : marche.\nTitre : Marché nocturne de La Marsa",
        )

    def test_description_from_title_uses_title_in_prompt_and_output(self):
        class FakeTokenizer:
            received = ""

            def __call__(self, prompt, **kwargs):
                self.received = prompt
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Venez découvrir les artisans locaux lors du marché nocturne de La Marsa."

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        tokenizer = FakeTokenizer()
        with patch("ai.generator.load_generator", return_value=((tokenizer, FakeModel()), "lora")):
            result = generate_event_result(
                "Marché nocturne de La Marsa",
                action="description",
                category="marche",
            )

        self.assertIn("Titre : Marché nocturne de La Marsa", tokenizer.received)
        self.assertIn("Catégorie : marche.", tokenizer.received)
        self.assertEqual(
            result["text"],
            "Venez découvrir les artisans locaux lors du marché nocturne de La Marsa.",
        )

    def test_description_from_title_fallback_preserves_title_when_model_echoes_title(self):
        class FakeTokenizer:
            def __call__(self, prompt, **kwargs):
                return {"input_ids": object()}

            def decode(self, _output, **kwargs):
                return "Atelier de cuisine zéro déchet"

        class FakeModel:
            def generate(self, **kwargs):
                return [object()]

        with patch("ai.generator.load_generator", return_value=((FakeTokenizer(), FakeModel()), "lora")):
            result = generate_description_from_title(
                "Atelier de cuisine zéro déchet",
                event_type="atelier",
            )

        self.assertIn("Atelier de cuisine zéro déchet", result)
        self.assertNotEqual(result, "Atelier de cuisine zéro déchet")
        self.assertGreaterEqual(len(result), 10)

    def test_description_from_title_rejects_empty_title_before_model_load(self):
        with patch("ai.generator.load_generator") as load_model:
            with self.assertRaisesRegex(ValueError, "titre"):
                generate_event_result("   ", action="description")
        load_model.assert_not_called()

    def test_loader_reports_missing_adapter(self):
        with TemporaryDirectory() as folder, patch("ai.model_loader.ADAPTER_DIR", Path(folder)):
            with self.assertRaises(FileNotFoundError):
                load_generator()

    def test_loader_explains_missing_ml_dependency(self):
        with TemporaryDirectory() as folder:
            adapter = Path(folder)
            (adapter / "adapter_config.json").write_text("{}", encoding="utf-8")
            with (
                patch("ai.model_loader.ADAPTER_DIR", adapter),
                patch("ai.model_loader._generator", None),
                patch("ai.model_loader._source", None),
                patch.dict("sys.modules", {"peft": None}),
            ):
                with self.assertRaisesRegex(RuntimeError, "Dépendance IA manquante"):
                    load_generator()

    @tag("slow")
    @skipUnless(
        (ADAPTER_DIR / "adapter_config.json").is_file() and ML_AVAILABLE,
        "Adaptateur LoRA ou dépendances ML non disponibles",
    )
    def test_real_model_slow_smoke_generation(self):
        proposal = generate_event_text("Nettoyage citoyen du quartier à Cocody.")
        self.assertTrue(proposal)
