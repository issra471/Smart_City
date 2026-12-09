from decimal import Decimal
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from core.models import Habitant

from .forms import ProduitForm
from .models import (
    AvisVendeur,
    Commande,
    Favori,
    HistoriqueAdminMarketplace,
    Panier,
    PanierItem,
    Produit,
    SignalementProduit,
)
from .services import stats_vendeurs

User = get_user_model()


class MarketplacePanierTests(TestCase):
    def setUp(self):
        self.vendeur = User.objects.create_user(username="vendeur", password="Password123!")
        self.citoyen = User.objects.create_user(username="citoyen", password="Password123!")
        Habitant.objects.create(user=self.vendeur, accueil_fait=True)
        Habitant.objects.create(user=self.citoyen, accueil_fait=True)
        self.staff = User.objects.create_user(username="admin", password="Password123!", is_staff=True)
        self.produit = Produit.objects.create(
            vendeur=self.vendeur,
            titre="Miel de montagne",
            description="Miel naturel récolté localement.",
            categorie="alimentaire",
            prix=Decimal("12.50"),
            quantite=5,
            unite="litre",
            telephone="55123456",
        )

    def test_form_validation_telephone_prix_quantite(self):
        base = {
            "categorie": "alimentaire",
            "titre": "Huile d'olive",
            "description": "Huile d'olive vierge extra de saison.",
            "prix": "25.00",
            "quantite": "10",
            "unite": "litre",
            "telephone": "55123456",
        }
        self.assertTrue(ProduitForm(data=base).is_valid())

        # Téléphone invalide (lettres, symboles, longueur != 8)
        for bad_tel in ["506639;;", "551234ab", "55 123 456", "1234567", "123456789"]:
            form = ProduitForm(data={**base, "telephone": bad_tel})
            self.assertFalse(form.is_valid(), f"Should reject telephone={bad_tel}")
            self.assertIn("telephone", form.errors)

        # Téléphone vide autorisé (facultatif)
        self.assertTrue(ProduitForm(data={**base, "telephone": ""}).is_valid())

        # Prix invalide (lettres, notation scientifique, <= 0)
        for bad_prix in ["abc", "12a", "1e2", "0", "-5", "12."]:
            form = ProduitForm(data={**base, "prix": bad_prix})
            self.assertFalse(form.is_valid(), f"Should reject prix={bad_prix}")
            self.assertIn("prix", form.errors)

        # Quantité invalide (lettres, décimal, <= 0 à la création)
        for bad_qte in ["abc", "10a", "2.5", "0", "-1"]:
            form = ProduitForm(data={**base, "quantite": bad_qte})
            self.assertFalse(form.is_valid(), f"Should reject quantite={bad_qte}")
            self.assertIn("quantite", form.errors)

    def test_add_modify_remove_and_checkout_to_rupture(self):
        self.client.force_login(self.citoyen)

        # Ajout au panier avec quantité 7 (FormData et JSON)
        p2 = Produit.objects.create(
            vendeur=self.vendeur,
            titre="Huile d'olive bio",
            description="Huile d'olive pressée à froid.",
            categorie="alimentaire",
            prix=Decimal("12.66"),
            quantite=87,
            unite="piece",
        )
        resp_json = self.client.post(
            reverse("marketplace:add_to_cart", args=[p2.pk]),
            data='{"quantite": 7}',
            content_type="application/json",
        )
        self.assertRedirects(resp_json, reverse("marketplace:detail", args=[p2.pk]))
        item2 = PanierItem.objects.get(panier__citoyen=self.citoyen, produit=p2)
        self.assertEqual(item2.quantite, 7)
        self.assertEqual(item2.sous_total(), Decimal("88.62"))

        # Modification via JSON à 4
        self.client.post(
            reverse("marketplace:modifier_quantite", args=[item2.pk]),
            data='{"quantite": 4}',
            content_type="application/json",
        )
        item2.refresh_from_db()
        self.assertEqual(item2.quantite, 4)
        item2.delete()
        p2.delete()

        # Ajout au panier (quantité 3 sur 5)
        resp = self.client.post(reverse("marketplace:add_to_cart", args=[self.produit.pk]), {"quantite": 3})
        self.assertRedirects(resp, reverse("marketplace:detail", args=[self.produit.pk]))
        item = PanierItem.objects.get(panier__citoyen=self.citoyen, produit=self.produit)
        self.assertEqual(item.quantite, 3)

        # Tentative d'ajouter 4 de plus (total 7 > 5) refusée
        self.client.post(reverse("marketplace:add_to_cart", args=[self.produit.pk]), {"quantite": 4})
        item.refresh_from_db()
        self.assertEqual(item.quantite, 3)

        # Affichage du panier via Inertia
        resp = self.client.get(reverse("marketplace:panier"), HTTP_X_INERTIA="true")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["component"], "Marketplace/Panier")
        self.assertEqual(len(data["props"]["panier"]["items"]), 1)
        item_prop = data["props"]["panier"]["items"][0]
        self.assertEqual(item_prop["retirer_url"], reverse("marketplace:retirer_du_panier", args=[item.pk]))
        self.assertEqual(item_prop["modifier_url"], reverse("marketplace:modifier_quantite", args=[item.pk]))

        # Réduire la quantité à 2
        resp = self.client.post(item_prop["modifier_url"], {"quantite": 2})
        self.assertRedirects(resp, reverse("marketplace:panier"))
        item.refresh_from_db()
        self.assertEqual(item.quantite, 2)

        # Augmenter à 5 (tout le stock) puis passer commande -> rupture de stock
        self.client.post(item_prop["modifier_url"], {"quantite": 5})
        resp = self.client.post(reverse("marketplace:passer_commande"))
        self.assertRedirects(resp, reverse("marketplace:panier"))

        msgs = [m.message for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any("commande" in m.lower() for m in msgs))

        self.produit.refresh_from_db()
        self.assertEqual(self.produit.quantite, 0)
        self.assertTrue(self.produit.en_rupture)
        self.assertEqual(self.produit.statut, "vendu")
        self.assertEqual(PanierItem.objects.filter(panier__citoyen=self.citoyen).count(), 0)

        # Produit en rupture de stock ne peut plus être ajouté au panier
        detail_resp = self.client.get(reverse("marketplace:detail", args=[self.produit.pk]), HTTP_X_INERTIA="true")
        self.assertFalse(detail_resp.json()["props"]["can_add_to_cart"])
        self.assertTrue(detail_resp.json()["props"]["product"]["en_rupture"])

    def test_remove_item_from_panier(self):
        self.client.force_login(self.citoyen)
        self.client.post(reverse("marketplace:add_to_cart", args=[self.produit.pk]), {"quantite": 2})
        item = PanierItem.objects.get(panier__citoyen=self.citoyen, produit=self.produit)

        resp = self.client.post(reverse("marketplace:retirer_du_panier", args=[item.pk]))
        self.assertRedirects(resp, reverse("marketplace:panier"))
        self.assertEqual(PanierItem.objects.filter(panier__citoyen=self.citoyen).count(), 0)

    def test_seller_and_staff_restrictions(self):
        # Vendeur ne peut pas ajouter son propre produit
        self.client.force_login(self.vendeur)
        self.client.post(reverse("marketplace:add_to_cart", args=[self.produit.pk]), {"quantite": 1})
        self.assertEqual(PanierItem.objects.count(), 0)

        # Staff ne peut pas passer commande
        self.client.force_login(self.staff)
        resp = self.client.post(reverse("marketplace:passer_commande"))
        self.assertEqual(resp.status_code, 403)

    def test_other_modules_unaffected(self):
        self.client.force_login(self.citoyen)
        for url in [
            reverse("home"),
            reverse("dashboard"),
            reverse("mobilite:list"),
            reverse("mobilite:reservations"),
            reverse("infrastructures:list"),
            reverse("evenements:list"),
            reverse("animaux:list"),
            reverse("marketplace:list"),
            reverse("marketplace:create"),
            reverse("marketplace:panier"),
        ]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200, f"Unexpected status {resp.status_code} for {url}")


class MarketplaceExtensionsTests(TestCase):
    def setUp(self):
        self.vendeur1 = User.objects.create_user(username="vendeur1", password="Password123!")
        self.vendeur2 = User.objects.create_user(username="vendeur2", password="Password123!")
        self.acheteur = User.objects.create_user(username="acheteur", password="Password123!")
        for u in (self.vendeur1, self.vendeur2, self.acheteur):
            Habitant.objects.create(user=u, accueil_fait=True)
        self.staff = User.objects.create_user(username="admin_mkt", password="Password123!", is_staff=True)
        self.p1 = Produit.objects.create(
            vendeur=self.vendeur1,
            titre="Miel bio de thym",
            description="Miel récolté sans traitement.",
            categorie="alimentaire",
            prix=Decimal("20.00"),
            quantite=4,
            unite="piece",
            est_bio=True,
        )
        self.p2 = Produit.objects.create(
            vendeur=self.vendeur2,
            titre="Panier osier",
            description="Panier artisanal tressé main.",
            categorie="artisanat",
            prix=Decimal("15.00"),
            quantite=3,
            unite="piece",
            est_bio=False,
        )

    def test_multi_vendor_checkout_delivery_and_cancellation_restores_stock(self):
        self.client.force_login(self.acheteur)
        self.client.post(reverse("marketplace:add_to_cart", args=[self.p1.pk]), {"quantite": 2})
        self.client.post(reverse("marketplace:add_to_cart", args=[self.p2.pk]), {"quantite": 3})

        # Livraison sans adresse -> refusé
        self.client.post(
            reverse("marketplace:passer_commande"),
            {"mode_remise": "livraison", "adresse_livraison": ""},
        )
        self.assertEqual(Commande.objects.count(), 0)

        # Livraison avec adresse -> 2 commandes (1 par vendeur)
        self.client.post(
            reverse("marketplace:passer_commande"),
            {"mode_remise": "livraison", "adresse_livraison": "12 Rue des Oliviers, Tunis"},
        )
        self.assertEqual(Commande.objects.count(), 2)
        self.p1.refresh_from_db()
        self.p2.refresh_from_db()
        self.assertEqual(self.p1.quantite, 2)
        self.assertEqual(self.p2.quantite, 0)
        self.assertEqual(self.p2.statut, "vendu")

        cmd_v2 = Commande.objects.get(vendeur=self.vendeur2)
        self.assertEqual(cmd_v2.mode_remise, "livraison")
        self.assertEqual(cmd_v2.adresse_livraison, "12 Rue des Oliviers, Tunis")

        # L'acheteur annule la commande chez vendeur2 -> stock restitué et produit redevient disponible
        self.client.post(reverse("marketplace:annuler_commande", args=[cmd_v2.pk]))
        cmd_v2.refresh_from_db()
        self.p2.refresh_from_db()
        self.assertEqual(cmd_v2.statut, "annulee")
        self.assertEqual(self.p2.quantite, 3)
        self.assertEqual(self.p2.statut, "disponible")

    def test_avis_only_on_remise_and_trusted_seller_badge(self):
        # Créer 5 commandes entre acheteur et vendeur1
        cmds = []
        for _ in range(5):
            cmds.append(
                Commande.objects.create(
                    acheteur=self.acheteur,
                    vendeur=self.vendeur1,
                    statut="en_attente",
                    total=Decimal("20.00"),
                )
            )

        # Avis refusé tant que statut != remise
        self.client.force_login(self.acheteur)
        self.client.post(reverse("marketplace:laisser_avis", args=[cmds[0].pk]), {"note": 5})
        self.assertEqual(AvisVendeur.objects.count(), 0)

        # Vendeur confirme puis marque remise les 5 commandes
        self.client.force_login(self.vendeur1)
        for c in cmds:
            self.client.post(reverse("marketplace:confirmer_commande", args=[c.pk]))
            self.client.post(reverse("marketplace:remettre_commande", args=[c.pk]))

        # Acheteur note 5/5 sur les 4 premières, et 4/5 sur la 5e -> badge Vendeur de confiance
        self.client.force_login(self.acheteur)
        for c in cmds[:4]:
            self.client.post(reverse("marketplace:laisser_avis", args=[c.pk]), {"note": 5, "commentaire": "Top"})
        self.client.post(reverse("marketplace:laisser_avis", args=[cmds[4].pk]), {"note": 4})

        # Doublon refusé
        self.client.post(reverse("marketplace:laisser_avis", args=[cmds[0].pk]), {"note": 1})
        self.assertEqual(AvisVendeur.objects.count(), 5)

        st = stats_vendeurs([self.vendeur1.pk])[self.vendeur1.pk]
        self.assertTrue(st["vendeur_confiance"])
        self.assertGreaterEqual(st["note_moyenne"], 4.0)

        # Si une nouvelle commande remise reçoit 1 étoile -> moyenne passe sous 4.0 -> badge retiré
        c6 = Commande.objects.create(acheteur=self.acheteur, vendeur=self.vendeur1, statut="remise", total=Decimal("20.00"))
        # 5*4 + 4 + 1 = 25 / 6 = 4.16 -> encore 2 notes de 1 pour passer sous 4.0
        AvisVendeur.objects.create(commande=c6, auteur=self.acheteur, vendeur=self.vendeur1, note=1)
        c7 = Commande.objects.create(acheteur=self.acheteur, vendeur=self.vendeur1, statut="remise", total=Decimal("20.00"))
        AvisVendeur.objects.create(commande=c7, auteur=self.acheteur, vendeur=self.vendeur1, note=1)
        st2 = stats_vendeurs([self.vendeur1.pk])[self.vendeur1.pk]
        self.assertFalse(st2["vendeur_confiance"])

    def test_favoris_uniqueness_and_retired_hidden(self):
        self.client.force_login(self.acheteur)
        self.client.post(reverse("marketplace:toggle_favori", args=[self.p1.pk]))
        self.assertTrue(Favori.objects.filter(utilisateur=self.acheteur, produit=self.p1).exists())

        # Si p1 est retiré par l'admin, il n'apparaît plus dans Mes favoris
        self.p1.statut = "retire"
        self.p1.save()
        resp = self.client.get(reverse("marketplace:mes_favoris"), HTTP_X_INERTIA="true")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["props"]["items"]), 0)

        # Toggle retire le favori s'il est disponible
        self.client.post(reverse("marketplace:toggle_favori", args=[self.p2.pk]))
        self.assertEqual(Favori.objects.filter(utilisateur=self.acheteur, produit=self.p2).count(), 1)
        self.client.post(reverse("marketplace:toggle_favori", args=[self.p2.pk]))
        self.assertEqual(Favori.objects.filter(utilisateur=self.acheteur, produit=self.p2).count(), 0)

    def test_signalements_admin_history_stats_and_csv(self):
        # Vendeur ne peut pas signaler son propre produit
        self.client.force_login(self.vendeur1)
        self.client.post(reverse("marketplace:signaler_produit", args=[self.p1.pk]), {"motif": "faux_bio"})
        self.assertEqual(SignalementProduit.objects.count(), 0)

        # Acheteur signale p1 une seule fois
        self.client.force_login(self.acheteur)
        self.client.post(
            reverse("marketplace:signaler_produit", args=[self.p1.pk]),
            {"motif": "faux_bio", "commentaire": "Pas certifié"},
        )
        self.client.post(reverse("marketplace:signaler_produit", args=[self.p1.pk]), {"motif": "prix_abusif"})
        self.assertEqual(SignalementProduit.objects.count(), 1)
        sig = SignalementProduit.objects.first()

        # Citoyen bloqué sur les routes admin
        for admin_url in [
            reverse("marketplace:admin_signalements"),
            reverse("marketplace:admin_historique"),
            reverse("marketplace:admin_stats"),
            reverse("marketplace:export_produits_csv"),
            reverse("marketplace:export_commandes_csv"),
        ]:
            self.assertEqual(self.client.get(admin_url).status_code, 403)

        # Admin traite le signalement en retirant le produit -> journalisé dans l'historique
        self.client.force_login(self.staff)
        self.client.post(
            reverse("marketplace:traiter_signalement", args=[sig.pk]),
            {"decision": "retirer", "motif": "Absence de justificatif bio"},
        )
        sig.refresh_from_db()
        self.p1.refresh_from_db()
        self.assertEqual(sig.statut, "traite")
        self.assertEqual(self.p1.statut, "retire")
        self.assertEqual(HistoriqueAdminMarketplace.objects.filter(action="retrait_signalement").count(), 1)

        # Export CSV avec BOM UTF-8
        csv_resp = self.client.get(reverse("marketplace:export_produits_csv"))
        self.assertEqual(csv_resp.status_code, 200)
        content = csv_resp.content.decode("utf-8")
        self.assertTrue(content.startswith("\ufeffID;Titre;Catégorie"))
