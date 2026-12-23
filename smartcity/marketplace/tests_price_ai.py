"""Tests unitaires et d'intégration de la fonctionnalité IA d'estimation de prix du Marché local."""
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from core.models import Habitant

from .ml import predictor
from .ml.text_utils import detect_bio, detect_famille, extract_quantity_unit, normalize_text
from .models import EstimationPrix, HistoriqueAdminMarketplace, Produit

User = get_user_model()


class TextUtilsAndThresholdsTests(TestCase):
    def test_extract_quantity_unit_cases(self):
        # Grammes et kilogrammes
        self.assertEqual(extract_quantity_unit("Miel de thym 250g")[:2], (0.25, "kg"))
        self.assertEqual(extract_quantity_unit("Farine complète 1,5 kg")[:2], (1.5, "kg"))
        self.assertEqual(extract_quantity_unit("Couscous 4 légumes sans gluten 400g")[:2], (0.4, "kg"))
        # Litres et millilitres
        self.assertEqual(extract_quantity_unit("Huile d'olive 500 ml")[:2], (0.5, "L"))
        self.assertEqual(extract_quantity_unit("Eau florale 25 cl")[:2], (0.25, "L"))
        self.assertEqual(extract_quantity_unit("Pack 2x500ml huile")[:2], (1.0, "L"))
        # Gélules : ne doit PAS être confondu avec des grammes
        self.assertEqual(extract_quantity_unit("Biotine B8 30 gélules")[:2], (1.0, "piece"))
        # Fallback unité produit (jamais multiplié par le stock)
        self.assertEqual(extract_quantity_unit("Huile artisanale pure", fallback_unite_produit="litre")[:2], (1.0, "L"))
        self.assertEqual(extract_quantity_unit("Oranges fraîches", fallback_unite_produit="kg")[:2], (1.0, "kg"))
        self.assertEqual(extract_quantity_unit("Vase en céramique", fallback_unite_produit="piece")[:2], (1.0, "piece"))

    def test_bio_famille_and_arabic_normalization(self):
        self.assertTrue(detect_bio("Miel biologique de montagne"))
        self.assertTrue(detect_bio("عسل طبيعي عضوي"))
        self.assertFalse(detect_bio("Panier en osier"))
        # Pièges lexicaux corrigés
        self.assertEqual(detect_famille("The Libra Love bracelet Femme"), "bijou")
        self.assertEqual(detect_famille("Rouge à lèvres Mat Violine satiné"), "autre_famille")
        self.assertEqual(detect_famille("Thé vert bio à la menthe"), "tisane_the_cafe")
        # Normalisation arabe
        self.assertIn("توابل", normalize_text("خلطة توابل حوت"))

    def test_evaluer_alerte_prix_thresholds(self):
        est = {
            "statut": "ok",
            "prix_estime": 20.0,
            "prix_bas": 10.0,
            "prix_haut": 40.0,
            "marge_basse": 0.80,
            "marge_haute": 1.25,
        }
        # Normal
        st, ec = predictor.evaluer_alerte_prix(20.0, est)
        self.assertEqual(st, "aucune")
        self.assertEqual(ec, 0.0)
        # Très élevé (> 40 * 1.25 = 50)
        st, ec = predictor.evaluer_alerte_prix(60.0, est)
        self.assertEqual(st, "eleve")
        self.assertGreater(ec, 100.0)
        # Très bas (< 10 * 0.80 = 8)
        st, ec = predictor.evaluer_alerte_prix(5.0, est)
        self.assertEqual(st, "bas")
        self.assertLess(ec, 0.0)
        # Aucune alerte si statut non exploitable
        self.assertEqual(predictor.evaluer_alerte_prix(999.0, {"statut": "pas_assez_de_donnees"})[0], "aucune")
        self.assertEqual(predictor.evaluer_alerte_prix(999.0, {"statut": "indisponible"})[0], "aucune")


class PredictorRobustnessTests(TestCase):
    def setUp(self):
        predictor.reset_predictor_cache()

    def tearDown(self):
        predictor.reset_predictor_cache()

    def test_predictor_normal_case(self):
        res = predictor.estimer_prix(
            titre="Miel de thym bio 250g",
            description="Miel local récolté à la main.",
            categorie="alimentaire",
            quantite=10,  # STOCK : ne doit pas gonfler le prix par ×10 !
            unite="piece",
            bio=True,
        )
        self.assertEqual(res["statut"], "ok")
        self.assertIsNotNone(res["prix_estime"])
        self.assertLess(res["prix_estime"], 200.0)  # prix pour 1 pot de 250g, pas pour 10 pots
        self.assertLessEqual(res["prix_bas"], res["prix_estime"])
        self.assertGreaterEqual(res["prix_haut"], res["prix_estime"])

    def test_predictor_unknown_category_services(self):
        res = predictor.estimer_prix(
            titre="Cours de soutien scolaire",
            description="Mathématiques niveau lycée.",
            categorie="services",
            quantite=1,
            unite="piece",
        )
        self.assertEqual(res["statut"], "pas_assez_de_donnees")
        self.assertIsNone(res["prix_estime"])

    def test_predictor_empty_title(self):
        res = predictor.estimer_prix(titre="", categorie="alimentaire")
        self.assertEqual(res["statut"], "pas_assez_de_donnees")

    def test_predictor_missing_main_model_falls_back_to_degraded(self):
        fake_path = predictor.MODEL_ARTIFACT.with_name("absent_model.joblib")
        with patch.object(predictor, "MODEL_ARTIFACT", fake_path):
            predictor.reset_predictor_cache()
            res = predictor.estimer_prix(
                titre="Miel de fleurs 500g",
                categorie="alimentaire",
                unite="piece",
                bio=False,
            )
            self.assertEqual(res["statut"], "mode_degrade")
            self.assertIsNotNone(res["prix_estime"])

    def test_predictor_both_artifacts_missing_no_exception(self):
        fake_model = predictor.MODEL_ARTIFACT.with_name("absent_model.joblib")
        fake_base = predictor.BASELINE_ARTIFACT.with_name("absent_base.json")
        with patch.object(predictor, "MODEL_ARTIFACT", fake_model), patch.object(predictor, "BASELINE_ARTIFACT", fake_base):
            predictor.reset_predictor_cache()
            res = predictor.estimer_prix(
                titre="Huile d'olive 1L",
                categorie="alimentaire",
                unite="litre",
            )
            self.assertEqual(res["statut"], "indisponible")
            self.assertIsNone(res["prix_estime"])


class PriceAIEndpointsAndFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        predictor.reset_predictor_cache()
        self.vendeur = User.objects.create_user(username="vendeur_ai", password="Password123!")
        self.citoyen = User.objects.create_user(username="citoyen_ai", password="Password123!")
        Habitant.objects.create(user=self.vendeur, accueil_fait=True)
        Habitant.objects.create(user=self.citoyen, accueil_fait=True)
        self.staff = User.objects.create_user(username="admin_ai", password="Password123!", is_staff=True)

    def tearDown(self):
        cache.clear()
        predictor.reset_predictor_cache()

    def test_suggestion_endpoint_permissions_and_validation(self):
        url = reverse("marketplace:estimer_prix")
        payload = '{"titre": "Miel de thym 250g", "categorie": "alimentaire", "unite": "piece", "prix": "25.00"}'

        # Anonyme -> 401
        resp = self.client.post(url, data=payload, content_type="application/json")
        self.assertEqual(resp.status_code, 401)

        # Citoyen -> 200
        self.client.force_login(self.citoyen)
        resp = self.client.post(url, data=payload, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["statut"], "ok")
        self.assertIsNotNone(data["prix_bas"])
        self.assertIsNotNone(data["prix_haut"])

        # Validation serveur : catégorie invalide, prix <= 0, texte trop long
        for bad in (
            '{"titre": "Test", "categorie": "invalide", "unite": "piece"}',
            '{"titre": "Test", "categorie": "alimentaire", "unite": "litre", "prix": "-5"}',
            '{"titre": "Test", "categorie": "alimentaire", "unite": "invalide"}',
            '{"titre": "' + ("a" * 205) + '", "categorie": "alimentaire", "unite": "piece"}',
        ):
            r = self.client.post(url, data=bad, content_type="application/json")
            self.assertEqual(r.status_code, 400, f"Devrait rejeter : {bad[:60]}")

    def test_suggestion_endpoint_rate_limit(self):
        self.client.force_login(self.citoyen)
        url = reverse("marketplace:estimer_prix")
        payload = '{"titre": "Savon noir 150g", "categorie": "autre", "unite": "piece"}'
        codes = [self.client.post(url, data=payload, content_type="application/json").status_code for _ in range(32)]
        self.assertIn(429, codes)

    def test_publish_normal_suspect_and_without_model_never_blocks(self):
        self.client.force_login(self.vendeur)
        create_url = reverse("marketplace:create")

        # 1. Prix abusivement élevé -> publié quand même + alerte 'eleve' + flash warning
        resp = self.client.post(
            create_url,
            {
                "categorie": "alimentaire",
                "titre": "Harissa artisanale piquante 200g",
                "description": "Harissa traditionnelle faite maison au Cap Bon.",
                "prix": "950.00",
                "quantite": "3",
                "unite": "piece",
            },
        )
        self.assertEqual(resp.status_code, 302)
        p_high = Produit.objects.get(titre="Harissa artisanale piquante 200g")
        est_high = EstimationPrix.objects.get(produit=p_high)
        self.assertEqual(est_high.statut_alerte, "eleve")
        self.assertFalse(est_high.vue_par_admin)
        msgs = [m.message for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any("élevé" in m for m in msgs))

        # 2. Prix anormalement bas -> publié quand même + alerte 'bas'
        resp_low = self.client.post(
            create_url,
            {
                "categorie": "alimentaire",
                "titre": "Miel de montagne bio 1 kg",
                "description": "Miel pur et naturel en grand pot de 1 kg.",
                "prix": "1.00",
                "quantite": "2",
                "unite": "kg",
                "est_bio": "on",
            },
        )
        self.assertEqual(resp_low.status_code, 302)
        p_low = Produit.objects.get(titre="Miel de montagne bio 1 kg")
        est_low = EstimationPrix.objects.get(produit=p_low)
        self.assertEqual(est_low.statut_alerte, "bas")

        # 3. Publication sans modèle ni baseline -> réussit sans exception ni alerte
        fake_model = predictor.MODEL_ARTIFACT.with_name("absent_model.joblib")
        fake_base = predictor.BASELINE_ARTIFACT.with_name("absent_base.json")
        with patch.object(predictor, "MODEL_ARTIFACT", fake_model), patch.object(predictor, "BASELINE_ARTIFACT", fake_base):
            predictor.reset_predictor_cache()
            resp_nomodel = self.client.post(
                create_url,
                {
                    "categorie": "alimentaire",
                    "titre": "Confiture de figues 300g",
                    "description": "Confiture maison aux figues locales.",
                    "prix": "12.00",
                    "quantite": "5",
                    "unite": "piece",
                },
            )
            self.assertEqual(resp_nomodel.status_code, 302)
            p_nm = Produit.objects.get(titre="Confiture de figues 300g")
            est_nm = EstimationPrix.objects.get(produit=p_nm)
            self.assertEqual(est_nm.statut_estimation, "indisponible")
            self.assertEqual(est_nm.statut_alerte, "aucune")

    def test_admin_alerts_permissions_ignore_and_retire(self):
        # Créer un produit avec alerte
        p = Produit.objects.create(
            vendeur=self.vendeur,
            titre="Couscous maison 500g",
            description="Couscous roulé à la main de qualité.",
            categorie="alimentaire",
            prix=Decimal("850.00"),
            quantite=4,
            unite="piece",
        )
        from .services import evaluer_et_enregistrer_estimation

        est = evaluer_et_enregistrer_estimation(p)
        self.assertEqual(est.statut_alerte, "eleve")

        # Citoyen refusé (403)
        self.client.force_login(self.citoyen)
        self.assertEqual(self.client.get(reverse("marketplace:admin_alertes_prix")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("marketplace:traiter_alerte_prix", args=[est.pk]), {"decision": "ignorer"}).status_code,
            403,
        )

        # Admin liste + filtre
        self.client.force_login(self.staff)
        r = self.client.get(reverse("marketplace:admin_alertes_prix") + "?statut=eleve")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["count"], 1)
        self.assertEqual(len(r.json()["alertes"]), 1)

        # La page admin existante expose le compteur et la liste (onglet « Prix suspects »)
        page = self.client.get(reverse("marketplace:admin"), HTTP_X_INERTIA="true")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.json()["props"]["alertes_prix_count"], 1)
        self.assertEqual(len(page.json()["props"]["alertes_prix"]), 1)

        # Admin ignore l'alerte
        r_ign = self.client.post(
            reverse("marketplace:traiter_alerte_prix", args=[est.pk]),
            {"decision": "ignorer"},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(r_ign.status_code, 200)
        est.refresh_from_db()
        self.assertTrue(est.vue_par_admin)
        self.assertEqual(est.decision_admin, "ignoree")

        # Admin retire le produit via l'alerte -> réutilise statut='retire' + historique
        r_ret = self.client.post(
            reverse("marketplace:traiter_alerte_prix", args=[est.pk]),
            {"decision": "retirer", "motif": "Prix manifestement abusif"},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(r_ret.status_code, 200)
        p.refresh_from_db()
        est.refresh_from_db()
        self.assertEqual(p.statut, "retire")
        self.assertEqual(est.decision_admin, "retire")
        self.assertEqual(HistoriqueAdminMarketplace.objects.filter(action="retrait_produit", produit_id=p.pk).count(), 1)
