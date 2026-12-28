from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Message, Quartier

from .models import ConnectionLog, EvaluationInscription, UserProfile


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


class FauxComptesTests(TestCase):
    """Détection de faux comptes à l'inscription : un avis pour l'administrateur, jamais un blocage."""

    CITOYEN = {
        "first_name": "Mariem", "last_name": "Trabelsi", "email": "mariem.trabelsi@gmail.com", "phone_number": "22418957",
        "date_of_birth": "1996-04-12", "address": "Rue du Lac", "city": "Tunis", "password1": "Motdepasse!2026", "password2": "Motdepasse!2026",
    }

    def inscription(self, **valeurs):
        return {**self.CITOYEN, "duree": 80, "inscriptions_ip": 0, "alias": 0, "visage": False, **valeurs}

    def test_robot_eleve_et_citoyen_faible(self):
        from .ia.faux_comptes import analyser

        robot = analyser(self.inscription(first_name="Xkqzt", last_name="Wrtpsd", email="qjzkxw83920@gmail.com", phone_number="", date_of_birth="", address="", city="", duree=3, inscriptions_ip=5))
        self.assertEqual(robot["niveau"], "eleve")
        self.assertIn("Formulaire rempli très vite", robot["raisons"])
        self.assertEqual(analyser(self.inscription()), {**analyser(self.inscription()), "niveau": "faible", "raisons": []})

    def test_deuxieme_inscription_du_foyer_non_signalee(self):
        """Cas trouvé en testant à la main : 47 s de remplissage, une autre inscription le même jour sur la même IP."""
        from .ia.faux_comptes import analyser

        r = analyser(self.inscription(date_of_birth="", address="", duree=47, inscriptions_ip=1))
        self.assertEqual((r["niveau"], r["raisons"]), ("faible", []))

    def test_raisons_affichees_toujours_vraies(self):
        from .ia.faux_comptes import RAISONS, analyser

        r = analyser(self.inscription(phone_number="", date_of_birth="", address="", city="", email="zz83920184@gmail.com", duree=47, inscriptions_ip=6, alias=2))
        self.assertEqual(r["niveau"], "eleve")
        self.assertIn(RAISONS["email_alias"], r["raisons"])
        self.assertNotIn(RAISONS["duree"], r["raisons"])

    def test_noms_peu_courants_non_penalises(self):
        from .ia.faux_comptes import analyser

        for prenom, nom, email in [("Mhamed", "Bchir", "mhamed.bchir"), ("Krzysztof", "Szczepański", "k.szczepanski"), ("Ng", "Li", "ng.li"), ("محمد", "الطرابلسي", "mohamed.t")]:
            with self.subTest(nom=nom):
                self.assertNotEqual(analyser(self.inscription(first_name=prenom, last_name=nom, email=f"{email}@gmail.com"))["niveau"], "eleve")

    def test_alias_gmail(self):
        from .ia.faux_comptes import normaliser_gmail

        self.assertEqual(normaliser_gmail("A.b.c+promo@gmail.com"), normaliser_gmail("abc@gmail.com"))

    def test_inscription_enregistre_une_evaluation(self):
        self.client.get(reverse("accounts:signup"))
        response = self.client.post(reverse("accounts:signup"), self.CITOYEN)
        self.assertEqual(response.status_code, 302)
        e = EvaluationInscription.objects.get(user__email=self.CITOYEN["email"])
        self.assertIsNotNone(e.duree_remplissage)
        self.assertEqual(e.ip, "127.0.0.1")
        self.assertFalse(e.user.profile.is_banned)

    def test_panne_du_modele_ne_bloque_pas_l_inscription(self):
        with patch("accounts.ia.faux_comptes.analyser", side_effect=RuntimeError), self.assertLogs("accounts.views", "ERROR"):
            response = self.client.post(reverse("accounts:signup"), self.CITOYEN)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(get_user_model().objects.filter(email=self.CITOYEN["email"]).exists())

    def test_risque_visible_et_triable_par_l_admin(self):
        User = get_user_model()
        self.client.force_login(User.objects.create_user("admin_risque", is_staff=True))
        suspect = User.objects.create_user("suspect")
        EvaluationInscription.objects.create(user=suspect, score=0.93, niveau="eleve", raisons=["Formulaire rempli très vite"])
        r = self.client.get(reverse("accounts:admin_users"), {"sort": "risk_desc"}, headers={"X-Inertia": "true", "X-Inertia-Version": settings.INERTIA_VERSION})
        users = r.json()["props"]["users"]
        self.assertEqual(users[0]["username"], "suspect")
        self.assertEqual(users[0]["risque"]["score"], 93)
        self.assertIsNone(users[1]["risque"])


class SegmentationTests(TestCase):
    """Profils de citoyens (K-Means)."""

    def test_groupes_nommes_sans_doublon(self):
        from .ia.segmentation import _nommer, segmenter

        noms = [g["nom"] for g in segmenter()[0]["groupes"]]
        self.assertEqual(len(noms), len(set(noms)))
        noms = [g["nom"] for g in _nommer([[1, 0, 0, 0, 0], [5, 1, 0, 0, 0], [6, 1, 1, 0, 0], [9, 20, 0, 0, 0], [9, 15, 0, 0, 0]])]
        self.assertEqual(len(noms), len(set(noms)))

    def test_activite_reelle_et_admins_exclus(self):
        from infrastructures.models import Signalement

        from .ia.segmentation import VARIABLES, segmenter

        User = get_user_model()
        User.objects.create_user("chef", is_staff=True)
        User.objects.create_user("dormeur")
        active = User.objects.create_user("sentinelle")
        ConnectionLog.objects.bulk_create(ConnectionLog(user=active) for _ in range(18))
        Signalement.objects.bulk_create(Signalement(user=active, titre="Trou", description="x", adresse="x") for _ in range(12))
        from .ia.segmentation import activite

        users, X = activite()
        ligne = dict(zip(VARIABLES, X[users.index(active)]))
        self.assertEqual((ligne["connexions"], ligne["signalements"]), (18, 12))
        paquet, affectations = segmenter()
        groupes = {u.username: paquet["groupes"][g]["nom"] for u, g in affectations}
        self.assertNotIn("chef", groupes)
        if paquet["metriques"]["source"] == "simulation":
            self.assertEqual(groupes, {"dormeur": "Sans préférence nette", "sentinelle": "Sentinelles du quartier"})

    def test_trois_niveaux_d_activite(self):
        from .ia.niveaux import NIVEAUX, classer

        User = get_user_model()
        for nom, connexions in (("non", 0), ("peu", 6), ("actif", 30)):
            u = User.objects.create_user(nom)
            ConnectionLog.objects.bulk_create(ConnectionLog(user=u) for _ in range(connexions))
            Message.objects.bulk_create(Message(quartier=Quartier.objects.first(), auteur=u, texte="x") for _ in range(connexions // 3))
        User.objects.create_user("chef", is_staff=True)
        self.assertEqual({u.username: NIVEAUX[n] for u, _, _, n in classer()[1]}, {"non": "Non actifs", "peu": "Peu actifs", "actif": "Actifs"})

    def test_page_statistiques(self):
        self.client.force_login(get_user_model().objects.create_user("chef", is_staff=True))
        get_user_model().objects.create_user("citoyen")
        r = self.client.get(reverse("accounts:admin_users_stats"), headers={"X-Inertia": "true", "X-Inertia-Version": settings.INERTIA_VERSION})
        citoyens = r.json()["props"]["niveaux"]["citoyens"]
        self.assertEqual([(c["name"], c["connexions"], c["actions"], c["niveau"]) for c in citoyens], [("citoyen", 0, 0, 0)])

    def test_seed_kmeans_ajoute_verifie_et_retire(self):
        from mobilite.models import Reservation, Transport

        User = get_user_model()
        User.objects.create_user("vrai_citoyen")
        stock = list(Transport.objects.order_by("pk").values_list("pk", "unites_disponibles"))
        sortie = StringIO()
        call_command("seed_kmeans", "--par-profil", "3", stdout=sortie)
        self.assertEqual(User.objects.filter(username__startswith="kmeans_").count(), 18)
        self.assertIn("sur 18 dans le groupe attendu", sortie.getvalue())
        self.assertEqual(list(Transport.objects.order_by("pk").values_list("pk", "unites_disponibles")), stock)
        with self.assertRaises(CommandError):
            call_command("seed_kmeans", stdout=StringIO())
        call_command("seed_kmeans", "--clear", stdout=StringIO())
        self.assertEqual(list(User.objects.values_list("username", flat=True)), ["vrai_citoyen"])
        self.assertFalse(Reservation.objects.exists() or Message.objects.exists())


class CitoyensSimilairesTests(TestCase):
    """KNN : les plus proches voisins d'un citoyen."""

    def setUp(self):
        self.admin = get_user_model().objects.create_user("chef", is_staff=True)
        self.url = reverse("accounts:admin_similar_users")

    def props(self, **params):
        r = self.client.get(self.url, params, headers={"X-Inertia": "true", "X-Inertia-Version": settings.INERTIA_VERSION})
        return r.json()["props"]

    def test_voisins_du_meme_profil_tries_par_distance(self):
        call_command("seed_kmeans", "--par-profil", "6", stdout=StringIO())
        self.client.force_login(self.admin)
        for profil in ("mobilite", "sentinelle", "vie_locale", "marche"):
            with self.subTest(profil=profil):
                u = get_user_model().objects.get(username=f"kmeans_{profil}_1")
                p = self.props(citoyen=u.pk)
                noms = get_user_model().objects.in_bulk([v["id"] for v in p["voisins"]])
                self.assertEqual(p["citoyen"]["id"], u.pk)
                self.assertEqual(len(noms), 5)
                self.assertNotIn(u.pk, noms)
                self.assertGreaterEqual(sum(profil in v.username for v in noms.values()), 4)
                distances = [v["distance"] for v in p["voisins"] + p["suivants"]]
                self.assertEqual(distances, sorted(distances))

    def test_groupes_selon_deux_criteres(self):
        self.client.force_login(self.admin)
        self.url = reverse("accounts:admin_users_stats")
        self.assertEqual(self.props()["voisinage"]["points"], [])  # base vide
        call_command("seed_kmeans", "--par-profil", "10", stdout=StringIO())
        noms = dict(get_user_model().objects.values_list("pk", "username"))
        for x, y, profils in (("trajets", "signalements", ("mobilite", "sentinelle")), ("marche", "vie_locale", ("marche", "vie_locale"))):
            v = self.props(x=x, y=y)["voisinage"]
            self.assertEqual((v["x"], v["y"]), (x, y))
            self.assertEqual(sum(g["citoyens"] for g in v["groupes"]), 60)  # tous les citoyens, même sans action
            self.assertEqual(len({(p["x"], p["y"]) for p in v["points"]}), len(v["points"]))
            for axe, profil in enumerate(profils):
                with self.subTest(x=x, y=y, profil=profil):
                    forts = {n for n, g in enumerate(v["groupes"]) if g["criteres"][axe]["niveau"] == "beaucoup"}
                    trouves = [noms[c["id"]] for p in v["points"] if p["groupe"] in forts for c in p["citoyens"]]
                    self.assertTrue(trouves)
                    self.assertTrue(all(profil in n for n in trouves), trouves)
        self.assertEqual(self.props(x="mot_de_passe", y="marche")["voisinage"]["x"], "trajets")  # critère inconnu

    def test_groupes_avec_beaucoup_de_points(self):
        import numpy as np

        from .ia.similaires import POINTS_MAX, former_groupes

        a = np.random.default_rng(0).permutation(900)[:800]
        P = np.column_stack([a % 30, a // 30]).astype(float)
        self.assertGreater(len(P), POINTS_MAX)
        groupes, voisins = former_groupes(P)
        self.assertEqual((len(groupes), voisins.shape), (800, (800, 8)))

    def test_cas_limites(self):
        self.client.force_login(self.admin)
        self.assertIsNone(self.props()["citoyen"])  # aucun citoyen
        vide = get_user_model().objects.create_user("vide")
        ConnectionLog.objects.create(user=vide)
        self.assertEqual(self.props(citoyen="abc")["voisins"], [])
        call_command("seed_kmeans", "--par-profil", "3", stdout=StringIO())
        self.assertEqual(self.props(citoyen=vide.pk)["voisins"], [])  # connecté, mais aucune action à comparer

    def test_reserve_aux_administrateurs(self):
        self.client.force_login(get_user_model().objects.create_user("citoyen"))
        self.assertEqual(self.client.get(self.url).status_code, 403)


class DepartsTests(TestCase):
    """Réseau de neurones : clients qui risquent de partir."""

    def props(self):
        self.client.force_login(get_user_model().objects.get_or_create(username="chef", defaults={"is_staff": True})[0])
        r = self.client.get(reverse("accounts:admin_users_stats"), headers={"X-Inertia": "true", "X-Inertia-Version": settings.INERTIA_VERSION})
        return r.json()["props"]["departs"]

    def test_clients_fictifs(self):
        self.assertEqual(self.props(), {"clients": [], "partis": 0, "recents": 0})
        call_command("seed_departs", stdout=StringIO())
        d = self.props()
        noms = dict(get_user_model().objects.values_list("pk", "username"))
        niveaux = {noms[c["id"]]: c["niveau"] for c in d["clients"]}
        self.assertEqual(len(niveaux), 24)
        for nom, niveau in niveaux.items():
            with self.subTest(nom):
                if "arrete" in nom:
                    self.assertEqual(niveau, "eleve")
                elif "en_baisse" in nom:
                    self.assertIn(niveau, ("moyen", "eleve"))
                else:
                    self.assertEqual(niveau, "faible")
        risques = [c["risque"] for c in d["clients"]]
        self.assertEqual(risques, sorted(risques, reverse=True))
        call_command("seed_departs", "--clear", stdout=StringIO())
        self.assertFalse(get_user_model().objects.filter(username__startswith="depart_").exists())
        self.assertFalse(Message.objects.exists())

    def test_deja_partis_et_trop_recents(self):
        ancien = timezone.now() - timedelta(days=200)
        get_user_model().objects.create_user("parti", date_joined=ancien)
        ConnectionLog.objects.create(user=get_user_model().objects.create_user("nouveau"))
        self.assertEqual(self.props(), {"clients": [], "partis": 1, "recents": 1})

    def test_activite_par_semaine(self):
        from .ia.departs import historique

        u = get_user_model().objects.create_user("client", date_joined=timezone.now() - timedelta(days=200))
        for jours in (1, 8, 9, 83, 90):
            log = ConnectionLog.objects.create(user=u)
            ConnectionLog.objects.filter(pk=log.pk).update(logged_in_at=timezone.now() - timedelta(days=jours, minutes=1))
        _, H, dernier = historique()
        self.assertEqual(H[0, 0].astype(int).tolist(), [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2, 1])
        self.assertEqual(dernier, [1])
