from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Habitant, Notification
from .badges import calculer_badges, classement_citoyens, nom_anonyme
from .forms import GestionForm, ObservationForm, PartenaireForm
from .geo import bounding_box, haversine, valider_parametres_geo
from .models import CommentaireAnimal, EngagementVolontaire, HistoriqueStatutAnimal, NotePartenaire, Observation, Partenaire
from .services import MAX_VOLONTAIRES_ACTIFS, construire_stepper, etape_courante, format_duree


User = get_user_model()


def creer_citoyen(username="citoyen", password="Password123!", **extra):
    u = User.objects.create_user(username=username, password=password, **extra)
    Habitant.objects.get_or_create(user=u, defaults={"accueil_fait": True})
    return u


def valid_observation_data(**overrides):
    seen = timezone.localtime(timezone.now() - timedelta(hours=1)).replace(second=0, microsecond=0)
    data = {
        "cas": "blesse",
        "animal": "chat",
        "espece": "Chat roux",
        "nombre": "1",
        "vu_le": seen.strftime("%Y-%m-%dT%H:%M"),
        "description": "Chat blessé devant la pharmacie.",
        "lieu": "Rue centrale",
        "latitude": "36.8",
        "longitude": "10.1",
    }
    return {**data, **overrides}


class AnimalValidationTests(TestCase):
    def test_observation_form_validates_required_fields_ranges_and_choices(self):
        self.assertTrue(ObservationForm(data=valid_observation_data()).is_valid())

        invalid_cases = [
            ({"cas": "inconnu"}, "cas"),
            ({"animal": ""}, "animal"),
            ({"nombre": "201"}, "nombre"),
            ({"nombre": "-1"}, "nombre"),
            ({"vu_le": (timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")}, "vu_le"),
            ({"description": "court"}, "description"),
            ({"latitude": "nan"}, "latitude"),
            ({"latitude": "", "longitude": "10.1"}, "latitude"),
        ]
        for values, field in invalid_cases:
            with self.subTest(field=field, values=values):
                form = ObservationForm(data=valid_observation_data(**values))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_gestion_form_requires_result_on_resolu_and_comment_on_rejete(self):
        form = GestionForm(data={"statut": "resolu", "priorite": "moyenne", "resultat": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("resultat", form.errors)

        form = GestionForm(data={"statut": "rejete", "priorite": "moyenne", "commentaire": "ok"})
        self.assertFalse(form.is_valid())
        self.assertIn("commentaire", form.errors)

        form = GestionForm(data={"statut": "en_soins", "priorite": "urgente", "commentaire": ""})
        self.assertTrue(form.is_valid(), form.errors)

    def test_observation_crud_partner_crud_and_admin_quick_update(self):
        citizen = creer_citoyen("citoyen")
        admin = User.objects.create_user(username="admin", password="Password123!", is_staff=True)
        self.client.force_login(citizen)

        response = self.client.post(reverse("animaux:create"), valid_observation_data())
        self.assertEqual(response.status_code, 302)
        observation = Observation.objects.get()

        response = self.client.post(reverse("animaux:update", args=[observation.pk]), valid_observation_data(espece="Chat blanc"))
        self.assertEqual(response.status_code, 302)
        observation.refresh_from_db()
        self.assertEqual(observation.espece, "Chat blanc")

        self.client.force_login(admin)
        self.client.post(reverse("animaux:rapide", args=[observation.pk]), {"statut": "unknown"})
        observation.refresh_from_db()
        self.assertEqual(observation.statut, "ouvert")
        self.client.post(reverse("animaux:rapide", args=[observation.pk]), {"statut": "en_cours"})
        observation.refresh_from_db()
        self.assertEqual(observation.statut, "en_cours")

        response = self.client.post(reverse("animaux:partenaire_create"), {
            "nom": "Vétérinaire municipal",
            "responsable": "Docteur Sami",
            "telephone": "71111222",
            "categories": "blesse",
        })
        self.assertEqual(response.status_code, 302)
        partner = Partenaire.objects.get(nom="Vétérinaire municipal")

        response = self.client.post(reverse("animaux:partenaire_update", args=[partner.pk]), {
            "nom": "Clinique municipale",
            "responsable": "Docteur Sami",
            "telephone": "71111222",
            "categories": "blesse",
        })
        self.assertEqual(response.status_code, 302)
        partner.refresh_from_db()
        self.assertEqual(partner.nom, "Clinique municipale")

        response = self.client.post(reverse("animaux:delete", args=[observation.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Observation.objects.filter(pk=observation.pk).exists())

        response = self.client.post(reverse("animaux:partenaire_delete", args=[partner.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Partenaire.objects.filter(pk=partner.pk).exists())


class StepperProgressionTests(TestCase):
    def test_mapping_statut_vers_etape_et_cas_particuliers(self):
        citizen = creer_citoyen("step_user")
        obs = Observation.objects.create(user=citizen, cas="blesse", animal="chat", description="Blessé à la patte")
        self.assertEqual(etape_courante(obs)["key"], "signale")

        obs.statut = "sans_partenaire"
        self.assertEqual(etape_courante(obs)["key"], "signale")

        obs.statut = "en_cours"
        self.assertEqual(etape_courante(obs)["key"], "pris_en_charge")

        obs.statut = "en_soins"
        self.assertEqual(etape_courante(obs)["key"], "en_soins")

        obs.statut = "resolu"
        self.assertEqual(etape_courante(obs)["key"], "resolu")

        obs.statut = "rejete"
        self.assertEqual(etape_courante(obs)["key"], "rejete")

        simple_obs = Observation.objects.create(user=citizen, cas="observation", animal="oiseau")
        self.assertEqual(etape_courante(simple_obs)["key"], "observation")
        self.assertEqual(construire_stepper(simple_obs)["kind"], "observation")

    def test_historique_auto_et_calcul_durees(self):
        citizen = creer_citoyen("hist_user")
        admin = User.objects.create_user(username="hist_admin", password="Password123!", is_staff=True)
        obs = Observation.objects.create(user=citizen, cas="blesse", animal="chien", description="Chien blessé au parc")

        # L'entrée initiale a été créée automatiquement par le signal
        self.assertEqual(obs.historiques_statut.count(), 1)
        h0 = obs.historiques_statut.first()
        self.assertEqual(h0.nouveau_statut, "ouvert")

        # Simule le passage du temps entre les transitions
        t0 = timezone.now() - timedelta(hours=3, minutes=30)
        t1 = t0 + timedelta(hours=2, minutes=15)
        t2 = t1 + timedelta(minutes=45)
        h0.date = t0
        h0.save(update_fields=["date"])

        self.client.force_login(admin)
        self.client.post(reverse("animaux:rapide", args=[obs.pk]), {"statut": "en_cours"})
        obs.refresh_from_db()
        h1 = obs.historiques_statut.filter(nouveau_statut="en_cours").first()
        self.assertIsNotNone(h1)
        self.assertEqual(h1.auteur_id, admin.pk)
        h1.date = t1
        h1.save(update_fields=["date"])

        stepper = construire_stepper(obs, now=t2)
        self.assertEqual(stepper["steps"][0]["status"], "done")
        self.assertEqual(stepper["steps"][0]["duration"], "2 h 15 min")
        self.assertEqual(stepper["steps"][1]["status"], "current")
        self.assertEqual(stepper["steps"][1]["duration"], "45 min")
        self.assertEqual(stepper["steps"][2]["status"], "pending")
        self.assertEqual(format_duree(timedelta(hours=2, minutes=15)), "2 h 15 min")


class EngagementVolontaireTests(TestCase):
    def setUp(self):
        self.auteur = creer_citoyen("auteur_vol")
        self.v1 = creer_citoyen("vol1")
        self.v2 = creer_citoyen("vol2")
        self.v3 = creer_citoyen("vol3")
        self.v4 = creer_citoyen("vol4")
        self.admin = User.objects.create_user(username="admin_vol", password="Password123!", is_staff=True)
        self.obs = Observation.objects.create(
            user=self.auteur,
            cas="blesse",
            animal="chien",
            description="Chien blessé près du parc",
        )

    def test_permissions_unicite_et_notification_sans_doublon(self):
        # Anonyme redirigé vers login
        resp = self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/connexion", resp["Location"])

        # Staff interdit
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(resp.status_code, 403)

        # Un volontaire s'engage (et un citoyen peut aussi s'engager sur son propre cas)
        self.client.force_login(self.v1)
        self.client.post(reverse("animaux:engager", args=[self.obs.pk]), {"message": "Je suis sur place"})
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, statut="en_route").count(), 1)
        self.assertEqual(Notification.objects.filter(user=self.auteur).count(), 1)

        # Double engagement actif ignoré (unicité) et pas de doublon de notification
        self.client.post(reverse("animaux:engager", args=[self.obs.pk]), {"message": "Encore moi"})
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, citoyen=self.v1, statut="en_route").count(), 1)

        # Un autre citoyen ne peut pas terminer l'engagement de v1
        eng = EngagementVolontaire.objects.get(signalement=self.obs, citoyen=self.v1)
        self.client.force_login(self.v2)
        resp = self.client.post(reverse("animaux:terminer_engagement", args=[eng.pk]))
        self.assertEqual(resp.status_code, 403)

        # v1 termine le sien puis se réengage : aucune notification en doublon
        self.client.force_login(self.v1)
        self.client.post(reverse("animaux:terminer_engagement", args=[eng.pk]))
        eng.refresh_from_db()
        self.assertEqual(eng.statut, "termine")
        self.assertIsNotNone(eng.date_fin)

        self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(Notification.objects.filter(user=self.auteur).count(), 1)

        # L'auteur peut aussi s'engager sur son propre cas
        self.client.force_login(self.auteur)
        self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, citoyen=self.auteur, statut="en_route").count(), 1)

    def test_limite_trois_volontaires_et_cloture_auto_resolution(self):
        for v in (self.v1, self.v2, self.v3):
            self.client.force_login(v)
            self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, statut="en_route").count(), MAX_VOLONTAIRES_ACTIFS)

        # Le 4e volontaire est refusé
        self.client.force_login(self.v4)
        self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, statut="en_route").count(), MAX_VOLONTAIRES_ACTIFS)
        self.assertFalse(EngagementVolontaire.objects.filter(signalement=self.obs, citoyen=self.v4).exists())

        # L'admin peut retirer un engagement
        eng_v3 = EngagementVolontaire.objects.get(signalement=self.obs, citoyen=self.v3)
        self.client.force_login(self.admin)
        self.client.post(reverse("animaux:terminer_engagement", args=[eng_v3.pk]))
        eng_v3.refresh_from_db()
        self.assertEqual(eng_v3.statut, "termine")

        # Résolution du cas : tous les engagements restants passent à terminé automatiquement
        self.client.post(
            reverse("animaux:rapide", args=[self.obs.pk]),
            {"statut": "resolu", "resultat": "soigne"},
        )
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, statut="en_route").count(), 0)
        self.assertEqual(EngagementVolontaire.objects.filter(signalement=self.obs, statut="termine").count(), 3)

        # Impossible de s'engager sur un cas résolu
        self.client.force_login(self.v4)
        self.client.post(reverse("animaux:engager", args=[self.obs.pk]))
        self.assertFalse(EngagementVolontaire.objects.filter(signalement=self.obs, citoyen=self.v4).exists())


class AnimauxPresDeMoiTests(TestCase):
    def setUp(self):
        self.citoyen = creer_citoyen("geo_user")
        # Point de référence : Tunis centre (~36.8000, 10.1800)
        self.proche = Observation.objects.create(
            user=self.citoyen,
            cas="blesse",
            animal="chat",
            espece="Chat proche",
            description="Chat blessé à 200 m",
            latitude=36.8018,
            longitude=10.1800,
        )
        self.moyen = Observation.objects.create(
            user=self.citoyen,
            cas="errant",
            animal="chien",
            espece="Chien 800m",
            description="Chien errant à 800 m",
            latitude=36.8072,
            longitude=10.1800,
        )
        self.loin = Observation.objects.create(
            user=self.citoyen,
            cas="observation",
            animal="chat",
            espece="Chat lointain",
            description="Observation à 2,5 km",
            latitude=36.8225,
            longitude=10.1800,
        )
        self.hors_zone = Observation.objects.create(
            user=self.citoyen,
            cas="blesse",
            animal="oiseau",
            espece="Oiseau loin",
            description="Oiseau blessé à plus de 5 km",
            latitude=36.8600,
            longitude=10.1800,
        )

    def test_haversine_et_bounding_box(self):
        d = haversine(36.8000, 10.1800, 36.8018, 10.1800)
        self.assertGreater(d, 180)
        self.assertLess(d, 220)

        lat_min, lat_max, lng_min, lng_max = bounding_box(36.8000, 10.1800, 1000)
        self.assertLess(lat_min, 36.8000)
        self.assertGreater(lat_max, 36.8000)
        self.assertLess(lng_min, 10.1800)
        self.assertGreater(lng_max, 10.1800)
        # Le point à ~800 m est bien dans la boîte de 1000 m
        self.assertTrue(lat_min <= self.moyen.latitude <= lat_max)
        self.assertTrue(lng_min <= self.moyen.longitude <= lng_max)

    def test_validation_parametres_geo_ignore_invalides(self):
        self.assertEqual(valider_parametres_geo({"lat": "95", "lng": "10.1", "rayon": "500"}), (None, None, None))
        self.assertEqual(valider_parametres_geo({"lat": "36.8", "lng": "190", "rayon": "500"}), (None, None, None))
        self.assertEqual(valider_parametres_geo({"lat": "abc", "lng": "10.1"}), (None, None, None))
        # Rayon non autorisé ignoré proprement -> rayon=None
        self.assertEqual(valider_parametres_geo({"lat": "36.8", "lng": "10.1", "rayon": "2500"}), (36.8, 10.1, None))
        self.assertEqual(valider_parametres_geo({"lat": "36.8", "lng": "10.1", "rayon": "1000"}), (36.8, 10.1, 1000))

    def test_filtre_rayon_tri_distance_et_combinaison_filtres(self):
        import json

        # Rayon 500 m : uniquement proche
        resp = self.client.get(reverse("animaux:list"), {"lat": "36.8000", "lng": "10.1800", "rayon": "500"}, HTTP_X_INERTIA="true")
        self.assertEqual(resp.status_code, 200)
        props = json.loads(resp.content)["props"]
        self.assertTrue(props["geo"]["active"])
        self.assertEqual([i["id"] for i in props["items"]], [self.proche.pk])
        self.assertIsNotNone(props["items"][0]["distance_m"])

        # Rayon 1000 m : proche puis moyen (tri croissant)
        resp = self.client.get(reverse("animaux:list"), {"lat": "36.8000", "lng": "10.1800", "rayon": "1000"}, HTTP_X_INERTIA="true")
        items = json.loads(resp.content)["props"]["items"]
        self.assertEqual([i["id"] for i in items], [self.proche.pk, self.moyen.pk])
        self.assertLess(items[0]["distance_m"], items[1]["distance_m"])

        # Rayon 3000 m combiné avec animal=chat : proche et loin
        resp = self.client.get(
            reverse("animaux:list"),
            {"lat": "36.8000", "lng": "10.1800", "rayon": "3000", "animal": "chat"},
            HTTP_X_INERTIA="true",
        )
        items = json.loads(resp.content)["props"]["items"]
        self.assertEqual([i["id"] for i in items], [self.proche.pk, self.loin.pk])

        # Combinaison avec kind=urgent + recherche q=proche
        resp = self.client.get(
            reverse("animaux:list"),
            {"lat": "36.8000", "lng": "10.1800", "rayon": "3000", "kind": "urgent", "q": "proche"},
            HTTP_X_INERTIA="true",
        )
        items = json.loads(resp.content)["props"]["items"]
        self.assertEqual([i["id"] for i in items], [self.proche.pk])

        # Coordonnées invalides ignorées proprement : renvoie la liste normale
        resp = self.client.get(reverse("animaux:list"), {"lat": "999", "lng": "10.1800", "rayon": "500"}, HTTP_X_INERTIA="true")
        props = json.loads(resp.content)["props"]
        self.assertFalse(props["geo"]["active"])
        self.assertEqual(len(props["items"]), 4)


class CommentaireAnimalTests(TestCase):
    def setUp(self):
        self.auteur = creer_citoyen("auteur_com")
        self.autre = creer_citoyen("autre_com")
        self.admin = User.objects.create_user(username="admin_com", password="Password123!", is_staff=True)
        self.obs = Observation.objects.create(
            user=self.auteur,
            cas="blesse",
            animal="chat",
            espece="Chat blessé",
            description="Patte blessée près du parc.",
        )

    def test_permissions_commenter_et_supprimer(self):
        # Anonyme redirigé vers connexion
        resp = self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": "Bonjour"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(CommentaireAnimal.objects.count(), 0)

        # Un autre citoyen commente -> notification créée pour l'auteur
        self.client.force_login(self.autre)
        self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": "  Je passe voir !  "})
        c1 = CommentaireAnimal.objects.get()
        self.assertEqual(c1.contenu, "Je passe voir !")
        self.assertEqual(Notification.objects.filter(user=self.auteur, lu=False).count(), 1)

        # Regroupement des notifications si même personne commente à nouveau < 10 min
        self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": "Je suis sur place."})
        notifs = Notification.objects.filter(user=self.auteur, lu=False)
        self.assertEqual(notifs.count(), 1)
        self.assertEqual(notifs.first().nombre, 2)

        # Un autre citoyen ne peut pas supprimer le commentaire d'autrui (403)
        self.client.force_login(self.auteur)
        resp_del = self.client.post(reverse("animaux:supprimer_commentaire", args=[c1.pk]))
        self.assertEqual(resp_del.status_code, 403)

        # L'auteur du commentaire peut supprimer son propre commentaire (soft delete)
        self.client.force_login(self.autre)
        self.client.post(reverse("animaux:supprimer_commentaire", args=[c1.pk]))
        c1.refresh_from_db()
        self.assertTrue(c1.supprime)
        self.assertEqual(c1.supprime_par, self.autre)

        # L'admin peut supprimer n'importe quel commentaire
        c2 = CommentaireAnimal.objects.filter(supprime=False).first()
        self.client.force_login(self.admin)
        self.client.post(reverse("animaux:supprimer_commentaire", args=[c2.pk]))
        c2.refresh_from_db()
        self.assertTrue(c2.supprime)
        self.assertEqual(c2.supprime_par, self.admin)

    def test_anti_spam_cas_rejete_et_compteur(self):
        import json

        # Anti-spam : max 5 commentaires / min
        self.client.force_login(self.autre)
        for i in range(5):
            self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": f"Message {i + 1}"})
        self.assertEqual(CommentaireAnimal.objects.filter(auteur=self.autre).count(), 5)

        # 6e commentaire bloqué
        self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": "Message 6"})
        self.assertEqual(CommentaireAnimal.objects.filter(auteur=self.autre).count(), 5)

        # Compteur de commentaires visible dans la liste citoyen
        resp = self.client.get(reverse("animaux:list"), HTTP_X_INERTIA="true")
        items = json.loads(resp.content)["props"]["items"]
        self.assertEqual(items[0]["comments_count"], 5)

        # Pas de commentaire sur un cas rejeté
        self.obs.statut = "rejete"
        self.obs.save()
        self.client.force_login(self.auteur)
        self.client.post(reverse("animaux:commenter", args=[self.obs.pk]), {"contenu": "Pourquoi rejeté ?"})
        self.assertEqual(CommentaireAnimal.objects.filter(auteur=self.auteur).count(), 0)


class NotePartenaireTests(TestCase):
    def setUp(self):
        self.auteur = creer_citoyen("auteur_note")
        self.autre = creer_citoyen("autre_note")
        self.admin = User.objects.create_user(username="admin_note", password="Password123!", is_staff=True)
        self.part1 = Partenaire.objects.create(nom="Vétérinaire A", categories=["blesse"])
        self.part2 = Partenaire.objects.create(nom="Refuge B", categories=["errant"])
        self.obs = Observation.objects.create(
            user=self.auteur,
            cas="blesse",
            animal="chien",
            espece="Chien blessé",
            description="Chien blessé près du marché.",
            partenaire=self.part1,
            statut="en_cours",
        )

    def test_notation_auteur_uniquement_cas_resolu_et_moyenne_admin(self):
        import json

        # Impossible tant que non résolu
        self.client.force_login(self.auteur)
        self.client.post(reverse("animaux:noter", args=[self.obs.pk]), {"note": "5", "commentaire": "Rapide"})
        self.assertEqual(NotePartenaire.objects.count(), 0)

        # Résolu
        self.obs.statut = "resolu"
        self.obs.resultat = "soigne"
        self.obs.save()

        # Un autre citoyen ne peut pas noter (403)
        self.client.force_login(self.autre)
        resp_other = self.client.post(reverse("animaux:noter", args=[self.obs.pk]), {"note": "1"})
        self.assertEqual(resp_other.status_code, 403)

        # L'auteur note 4/5 puis modifie à 5/5
        self.client.force_login(self.auteur)
        self.client.post(reverse("animaux:noter", args=[self.obs.pk]), {"note": "4", "commentaire": "Très bien"})
        n = NotePartenaire.objects.get(signalement=self.obs)
        self.assertEqual(n.note, 4)

        self.client.post(reverse("animaux:noter", args=[self.obs.pk]), {"note": "5", "commentaire": "Parfait"})
        n.refresh_from_db()
        self.assertEqual(n.note, 5)
        self.assertEqual(NotePartenaire.objects.count(), 1)

        # Classement ORM côté admin Partenaires (part1 noté en premier, part2 sans avis en dernier)
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("animaux:partenaires"), HTTP_X_INERTIA="true")
        self.assertEqual(resp.status_code, 200)
        ranking = json.loads(resp.content)["props"]["ranking"]
        self.assertEqual(ranking[0]["id"], self.part1.pk)
        self.assertEqual(ranking[0]["rating_avg"], 5.0)
        self.assertEqual(ranking[0]["rating_count"], 1)
        self.assertEqual(ranking[1]["id"], self.part2.pk)
        self.assertIsNone(ranking[1]["rating_avg"])

        # Suppression de la note par admin uniquement
        self.client.force_login(self.auteur)
        self.assertEqual(self.client.post(reverse("animaux:supprimer_note", args=[n.pk])).status_code, 403)

        self.client.force_login(self.admin)
        self.client.post(reverse("animaux:supprimer_note", args=[n.pk]))
        self.assertEqual(NotePartenaire.objects.count(), 0)


class BadgesEtClassementTests(TestCase):
    def setUp(self):
        self.citoyen = creer_citoyen("badge_user", first_name="Amine", last_name="Benali")
        self.autre = creer_citoyen("badge_other", first_name="Sonia", last_name="Trabelsi")

    def test_seuils_progression_et_deblocage_flash(self):
        from django.contrib.messages import get_messages

        badges = calculer_badges({"signalements": 2, "resolus": 1, "confirmations": 5, "engagements": 0, "commentaires": 0})
        by_key = {b["key"]: b for b in badges}
        self.assertEqual(by_key["sentinelle"]["level"], "aucun")
        self.assertIn("1 signalement", by_key["sentinelle"]["progress_text"])
        self.assertEqual(by_key["sauveur"]["level"], "bronze")
        self.assertEqual(by_key["voisin_vigilant"]["level"], "bronze")

        # Déblocage visible : 2 signalements en base, le 3e via ItemCreate déclenche « Nouveau badge : Sentinelle niveau 1 »
        for i in range(2):
            Observation.objects.create(user=self.citoyen, cas="observation", animal="chat", description=f"Obs {i}")
        self.client.force_login(self.citoyen)
        resp = self.client.post(reverse("animaux:create"), valid_observation_data())
        msgs = [m.message for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any("Nouveau badge : Sentinelle niveau 1" in m for m in msgs))

    def test_anonymisation_classement_et_dashboard_props(self):
        import json

        self.assertEqual(nom_anonyme(self.citoyen), "Amine B.")
        Observation.objects.create(user=self.citoyen, cas="blesse", animal="chat", description="Chat blessé")
        lb = classement_citoyens(self.citoyen)
        self.assertTrue(lb["top"][0]["is_me"])
        self.assertEqual(lb["top"][0]["name"], "Amine B.")

        self.client.force_login(self.citoyen)
        dash = self.client.get(reverse("dashboard"), HTTP_X_INERTIA="true")
        self.assertEqual(dash.status_code, 200)
        bilan = json.loads(dash.content)["props"]["animaux_bilan"]
        self.assertEqual(len(bilan["badges"]), 5)
        self.assertEqual(bilan["counters"]["signalements"], 1)
