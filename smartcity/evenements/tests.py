from datetime import timedelta
from io import BytesIO
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from core.models import Habitant, Notification
from core.validators import validate_image_upload
from .forms import EvenementForm
from .models import (
    Evenement,
    FavoriEvenement,
    ListeAttenteEvenement,
    MessageRemerciement,
    PhotoEvenement,
    VotePhotoEvenement,
)


User = get_user_model()


def valid_event_data(**overrides):
    data = {
        "categorie": "culture",
        "titre": "Marché nocturne",
        "description": "Un rendez-vous festif au centre-ville.",
        "lieu": "Place centrale",
        "adresse": "Rue de la République",
        "latitude": "0",
        "longitude": "0",
        "date": timezone.now() + timedelta(days=2),
        "date_fin": timezone.now() + timedelta(days=2, hours=2),
    }
    return {**data, **overrides}


def image_file(name="event.png"):
    output = BytesIO()
    Image.new("RGB", (1, 1)).save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


class EvenementValidationTests(TestCase):
    def test_event_form_checks_required_text_dates_coordinates_and_image_extension(self):
        self.assertTrue(EvenementForm(data=valid_event_data()).is_valid())

        invalid_cases = [
            ({"titre": "   "}, "titre"),
            ({"description": "court"}, "description"),
            ({"lieu": " "}, "lieu"),
            ({"date": timezone.now() - timedelta(days=1)}, "date"),
            ({"date_fin": timezone.now() + timedelta(days=1)}, "date_fin"),
            ({"latitude": "0", "longitude": ""}, "longitude"),
            ({"latitude": "nan"}, "latitude"),
        ]
        for values, field in invalid_cases:
            with self.subTest(field=field, values=values):
                form = EvenementForm(data=valid_event_data(**values))
                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

        form = EvenementForm(data=valid_event_data(), files={"image": image_file("event.svg")})
        self.assertFalse(form.is_valid())
        self.assertIn("image", form.errors)

    def test_image_size_limit_is_enforced(self):
        accepted = SimpleNamespace(name="photo.png", size=8 * 1024 * 1024)
        rejected = SimpleNamespace(name="photo.png", size=8 * 1024 * 1024 + 1)
        self.assertIs(validate_image_upload(accepted), accepted)
        with self.assertRaises(ValidationError):
            validate_image_upload(rejected)

    def test_event_create_update_delete_and_participation(self):
        citizen = User.objects.create_user(username="citoyen", password="Password123!")
        other = User.objects.create_user(username="autre", password="Password123!")
        admin = User.objects.create_user(username="admin_ev", password="Password123!", is_staff=True)
        Habitant.objects.create(user=citizen, accueil_fait=True)
        Habitant.objects.create(user=other, accueil_fait=True)
        self.client.force_login(citizen)

        response = self.client.post(reverse("evenements:create"), valid_event_data())
        self.assertEqual(response.status_code, 302)
        event = Evenement.objects.get()
        self.assertEqual(event.organisateur, citizen)
        self.assertEqual(event.statut_moderation, "pending")

        response = self.client.post(reverse("evenements:update", args=[event.pk]), valid_event_data(titre="Marché du soir"))
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual(event.titre, "Marché du soir")

        # L'admin approuve avant la participation
        self.client.force_login(admin)
        self.client.post(reverse("evenements:approuver", args=[event.pk]))

        self.client.force_login(other)
        response = self.client.post(reverse("evenements:participer", args=[event.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(event.participants.filter(pk=other.pk).exists())
        self.client.post(reverse("evenements:participer", args=[event.pk]))
        self.assertFalse(event.participants.filter(pk=other.pk).exists())

        self.client.force_login(citizen)
        response = self.client.post(reverse("evenements:delete", args=[event.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Evenement.objects.filter(pk=event.pk).exists())


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EvenementFeaturesTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username="admin_f", email="admin@smartcity.local", password="Password123!", is_staff=True)
        self.org = User.objects.create_user(username="org", email="org@smartcity.local", password="Password123!")
        self.c1 = User.objects.create_user(username="c1", email="c1@smartcity.local", password="Password123!")
        self.c2 = User.objects.create_user(username="c2", email="c2@smartcity.local", password="Password123!")
        for u in (self.org, self.c1, self.c2):
            Habitant.objects.create(user=u, accueil_fait=True)

    def test_moderation_and_admin_email_notifications(self):
        # Citoyen crée -> pending + email admin
        self.client.force_login(self.org)
        self.client.post(reverse("evenements:create"), valid_event_data(titre="Nettoyage plage"))
        ev = Evenement.objects.get(titre="Nettoyage plage")
        self.assertEqual(ev.statut_moderation, "pending")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("admin@smartcity.local", mail.outbox[0].to)

        # Non visible publiquement tant que pending
        self.client.force_login(self.c1)
        self.assertEqual(self.client.get(reverse("evenements:detail", args=[ev.pk])).status_code, 403)

        # Admin refuse avec motif obligatoire
        mail.outbox.clear()
        self.client.force_login(self.admin)
        self.client.post(reverse("evenements:refuser", args=[ev.pk]), {"motif_refus": "Date non conforme"})
        ev.refresh_from_db()
        self.assertEqual(ev.statut_moderation, "rejected")
        self.assertEqual(ev.motif_refus, "Date non conforme")
        self.assertTrue(Notification.objects.filter(user=self.org).exists())
        self.assertEqual(len(mail.outbox), 1)

        # Admin crée directement -> published immédiatement + email à tous les utilisateurs avec email
        mail.outbox.clear()
        self.client.post(reverse("evenements:create"), valid_event_data(titre="Fête du parc"))
        ev_admin = Evenement.objects.get(titre="Fête du parc")
        self.assertEqual(ev_admin.statut_moderation, "published")
        self.assertGreaterEqual(len(mail.outbox), 3)

    def test_capacity_waitlist_promotion_and_certificate_pdf(self):
        ev = Evenement.objects.create(
            organisateur=self.org,
            titre="Atelier compost",
            description="Apprendre le compostage urbain.",
            categorie="atelier",
            lieu="Maison de quartier",
            date=timezone.now() + timedelta(days=3),
            statut_moderation="published",
            capacite=1,
            famille_enfants_bienvenus=True,
            accessible_pmr=True,
            dechets_kg=120,
            arbres_plantes=5,
        )

        # c1 s'inscrit -> complet
        self.client.force_login(self.c1)
        self.client.post(reverse("evenements:participer", args=[ev.pk]))
        self.assertTrue(ev.est_complet)

        # c2 ne peut pas participer directement, rejoint la liste d'attente
        self.client.force_login(self.c2)
        self.client.post(reverse("evenements:participer", args=[ev.pk]))
        self.assertFalse(ev.participants.filter(pk=self.c2.pk).exists())
        self.assertEqual(self.client.get(reverse("evenements:certificat", args=[ev.pk])).status_code, 403)

        self.client.post(reverse("evenements:liste_attente", args=[ev.pk]))
        self.assertTrue(ListeAttenteEvenement.objects.filter(evenement=ev, user=self.c2).exists())

        # c1 se désinscrit -> c2 promu automatiquement + notifié
        mail.outbox.clear()
        self.client.force_login(self.c1)
        self.client.post(reverse("evenements:participer", args=[ev.pk]))
        self.assertTrue(ev.participants.filter(pk=self.c2.pk).exists())
        self.assertFalse(ListeAttenteEvenement.objects.filter(evenement=ev, user=self.c2).exists())
        self.assertTrue(Notification.objects.filter(user=self.c2, titre__icontains="Place disponible").exists())

        # c2 peut télécharger son certificat PDF
        self.client.force_login(self.c2)
        pdf_resp = self.client.get(reverse("evenements:certificat", args=[ev.pk]))
        self.assertEqual(pdf_resp.status_code, 200)
        self.assertEqual(pdf_resp["Content-Type"], "application/pdf")
        self.assertTrue(pdf_resp.content.startswith(b"%PDF"))

    def test_favoris_ics_report_meteo_impact_photos_contest_and_merci(self):
        ev = Evenement.objects.create(
            organisateur=self.org,
            titre="Reboisement colline",
            description="Plantation d'arbres citoyens.",
            categorie="nature",
            lieu="Colline verte",
            date=timezone.now() + timedelta(days=5),
            statut_moderation="published",
        )
        ev.participants.add(self.c1)

        # Favoris
        self.client.force_login(self.c1)
        self.client.post(reverse("evenements:toggle_favori", args=[ev.pk]))
        self.assertTrue(FavoriEvenement.objects.filter(evenement=ev, user=self.c1).exists())
        fav_resp = self.client.get(reverse("evenements:mes_favoris"), HTTP_X_INERTIA="true")
        self.assertEqual(fav_resp.status_code, 200)
        self.assertEqual(len(fav_resp.json()["props"]["items"]), 1)

        # Report météo -> email aux participants + .ics mis à jour
        mail.outbox.clear()
        self.client.force_login(self.org)
        nouvelle_date = (timezone.now() + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M")
        self.client.post(reverse("evenements:report_meteo", args=[ev.pk]), {"date_repli": nouvelle_date})
        ev.refresh_from_db()
        self.assertTrue(ev.est_reporte)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("c1@smartcity.local", mail.outbox[0].to)

        ics_resp = self.client.get(reverse("evenements:ics", args=[ev.pk]))
        self.assertEqual(ics_resp.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", ics_resp.content.decode("utf-8"))

        # Passer l'événement dans le passé pour tester impact, galerie, concours et remerciements
        ev.est_reporte = False
        ev.date = timezone.now() - timedelta(days=2)
        ev.date_fin = timezone.now() - timedelta(days=2) + timedelta(hours=2)
        ev.save()

        self.client.post(
            reverse("evenements:impact", args=[ev.pk]),
            {"dechets_kg": "250.5", "arbres_plantes": "30", "personnes_sensibilisees": "80", "impact_description": "Super bilan"},
        )
        ev.refresh_from_db()
        self.assertEqual(float(ev.dechets_kg), 250.5)

        # Photo + concours + vote unique
        self.client.force_login(self.c1)
        self.client.post(
            reverse("evenements:ajouter_photo", args=[ev.pk]),
            {"image": image_file("apres.png"), "type_photo": "apres", "est_concours": "on"},
        )
        photo = PhotoEvenement.objects.get(evenement=ev)
        self.client.force_login(self.c2)
        self.client.post(reverse("evenements:voter_photo", args=[photo.pk]))
        self.client.post(reverse("evenements:voter_photo", args=[photo.pk]))  # doublon bloqué
        self.assertEqual(VotePhotoEvenement.objects.filter(photo=photo).count(), 1)

        # La photo gagnante devient la couverture dans detail
        detail_resp = self.client.get(reverse("evenements:detail", args=[ev.pk]), HTTP_X_INERTIA="true")
        self.assertTrue(detail_resp.json()["props"]["event"]["winner_cover"])

        # Mur de remerciements
        self.client.force_login(self.c1)
        self.client.post(reverse("evenements:ajouter_remerciement", args=[ev.pk]), {"contenu": "Bravo à tous 🌱"})
        self.assertEqual(MessageRemerciement.objects.filter(evenement=ev).count(), 1)
