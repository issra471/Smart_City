from django.urls import path
from . import views

app_name = "evenements"
urlpatterns = [
    path("", views.ItemList.as_view(), name="list"),
    path("mes-favoris/", views.MesFavorisEvenementsView.as_view(), name="mes_favoris"),
    path("nouveau/", views.ItemCreate.as_view(), name="create"),
    path("<int:pk>/", views.ItemDetail.as_view(), name="detail"),
    path("<int:pk>/modifier/", views.ItemUpdate.as_view(), name="update"),
    path("<int:pk>/supprimer/", views.supprimer, name="delete"),
    path("<int:pk>/participer/", views.participer, name="participer"),
    path("<int:pk>/liste-attente/", views.rejoindre_liste_attente, name="liste_attente"),
    path("<int:pk>/favori/", views.toggle_favori, name="toggle_favori"),
    path("<int:pk>/calendrier.ics", views.telecharger_ics, name="ics"),
    path("<int:pk>/certificat.pdf", views.telecharger_certificat, name="certificat"),
    path("<int:pk>/impact/", views.enregistrer_impact, name="impact"),
    path("<int:pk>/report-meteo/", views.declarer_report_meteo, name="report_meteo"),
    path("<int:pk>/photos/", views.ajouter_photo, name="ajouter_photo"),
    path("photos/<int:photo_pk>/voter/", views.voter_photo, name="voter_photo"),
    path("photos/<int:photo_pk>/supprimer/", views.supprimer_photo, name="supprimer_photo"),
    path("photos/<int:photo_pk>/moderer/", views.moderer_photo, name="moderer_photo"),
    path("<int:pk>/remerciements/", views.ajouter_remerciement, name="ajouter_remerciement"),
    path("remerciements/<int:msg_pk>/supprimer/", views.supprimer_remerciement, name="supprimer_remerciement"),
    path("gestion/", views.AdminEvenements.as_view(), name="admin"),
    path("gestion/<int:pk>/approuver/", views.approuver_evenement, name="approuver"),
    path("gestion/<int:pk>/refuser/", views.refuser_evenement, name="refuser"),
    path("gestion/<int:pk>/participants/<int:user_pk>/retirer/", views.retirer_participant_admin, name="retirer_participant"),
    path("gestion/<int:pk>/attente/<int:attente_pk>/retirer/", views.retirer_attente_admin, name="retirer_attente"),
]
