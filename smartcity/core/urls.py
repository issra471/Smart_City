from django.urls import path
from . import quartier_views, salon_views, views

urlpatterns = [
    path("", views.home, name="home"),
    path("mon-espace/", views.dashboard, name="dashboard"),
    # Quartier et notifications du citoyen
    path("bienvenue/", quartier_views.Bienvenue.as_view(), name="bienvenue"),
    path("notifications/", quartier_views.MesNotifications.as_view(), name="notifications"),
    path("notifications/etat/", quartier_views.etat, name="notifications_etat"),
    path("notifications/<int:pk>/lue/", quartier_views.lue, name="notification_lue"),
    path("notifications/tout-lu/", quartier_views.tout_lu, name="notifications_tout_lu"),
    path("notifications/preferences/", quartier_views.Preferences.as_view(), name="notifications_preferences"),
    # Salons de quartier
    path("salons/", salon_views.SalonList.as_view(), name="salons"),
    path("quartiers/<int:pk>/salon/", salon_views.SalonShow.as_view(), name="salon"),
    path("quartiers/<int:pk>/salon/messages/", salon_views.salon_messages, name="salon_messages"),
    path("quartiers/<int:pk>/salon/envoyer/", salon_views.salon_envoyer, name="salon_envoyer"),
    path("salon/message/<int:pk>/supprimer/", salon_views.salon_supprimer, name="salon_supprimer"),
    path("salon/message/<int:pk>/signaler/", salon_views.salon_signaler, name="salon_signaler"),
    path("salon/signalement/<int:pk>/soutenir/", salon_views.salon_soutenir, name="salon_soutenir"),
    path("quartiers/<int:pk>/salon/sondage/", salon_views.salon_sondage, name="salon_sondage"),
    path("salon/sondage/<int:pk>/voter/", salon_views.sondage_voter, name="sondage_voter"),
    path("salon/sondage/<int:pk>/fermer/", salon_views.sondage_fermer, name="sondage_fermer"),
    path("salon/sondage/<int:pk>/supprimer/", salon_views.sondage_supprimer, name="sondage_supprimer"),
    # Administration
    path("quartiers/gestion/", quartier_views.AdminQuartiers.as_view(), name="admin_quartiers"),
    path("quartiers/gestion/nouveau/", quartier_views.quartier_enregistrer, name="quartier_creer"),
    path("quartiers/gestion/<int:pk>/", quartier_views.quartier_enregistrer, name="quartier_modifier"),
    path("quartiers/gestion/<int:pk>/supprimer/", quartier_views.quartier_supprimer, name="quartier_supprimer"),
    path("quartiers/gestion/annonce/", quartier_views.annonce_envoyer, name="annonce_envoyer"),
]
