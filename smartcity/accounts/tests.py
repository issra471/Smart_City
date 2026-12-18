from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import UserProfile


class BannissementTemporaireTests(TestCase):
    """Scénarios d'acceptation du bannissement d'un citoyen par l'administrateur."""

    def setUp(self):
        User = get_user_model()
        # Étant donné : l'administrateur connecté et le compte actif du citoyen Mohamed
        self.admin = User.objects.create_user(username="admin_ban", password="Password123!", is_staff=True)
        self.mohamed = User.objects.create_user(username="mohamed", password="Password123!", first_name="Mohamed")
        self.client.force_login(self.admin)
        self.url = reverse("accounts:admin_user_ban", args=[self.mohamed.pk])

    def _messages(self, response):
        return [str(m) for m in get_messages(response.wsgi_request)]

    def test_cas_1_bannissement_temporaire_reussi(self):
        fin = timezone.localtime() + timedelta(days=3)
        response = self.client.post(
            self.url,
            {
                "action": "ban",
                "ban_type": "partial",
                "banned_until": fin.strftime("%Y-%m-%dT%H:%M"),
                "reason": "Propos insultants dans le salon",
            },
        )

        profile = UserProfile.objects.get(user=self.mohamed)
        self.assertTrue(profile.is_banned)
        self.assertFalse(profile.ban_permanent)
        self.assertTrue(profile.is_currently_banned())
        self.assertEqual(profile.ban_reason, "Propos insultants dans le salon")
        self.assertEqual(
            timezone.localtime(profile.banned_until).strftime("%Y-%m-%dT%H:%M"),
            fin.strftime("%Y-%m-%dT%H:%M"),
        )
        self.assertIn("Compte banni avec succès", self._messages(response))

    def test_cas_2_bannissement_echoue_motif_manquant(self):
        fin = timezone.localtime() + timedelta(days=3)
        for motif in ("", "   "):
            with self.subTest(motif=repr(motif)):
                response = self.client.post(
                    self.url,
                    {
                        "action": "ban",
                        "ban_type": "partial",
                        "banned_until": fin.strftime("%Y-%m-%dT%H:%M"),
                        "reason": motif,
                    },
                )

                self.assertIn("Le motif est obligatoire", self._messages(response))
                profile, _ = UserProfile.objects.get_or_create(user=self.mohamed)
                self.assertFalse(profile.is_banned)
                self.assertIsNone(profile.banned_until)
                self.assertEqual(profile.ban_reason, "")
                self.assertIsNone(profile.banned_at)

    def test_motif_obligatoire_aussi_pour_bannissement_permanent(self):
        response = self.client.post(self.url, {"action": "ban", "ban_type": "permanent", "reason": ""})

        self.assertIn("Le motif est obligatoire", self._messages(response))
        profile, _ = UserProfile.objects.get_or_create(user=self.mohamed)
        self.assertFalse(profile.is_banned)
