from django.urls import path
from . import views, views_ia

app_name = "mobilite"
urlpatterns = [
    # Citoyens
    path("", views.ItemList.as_view(), name="list"),
    path("transports/proposer/", views.TransportCreate.as_view(), name="transport_create"),
    path("mes-reservations/", views.MesReservations.as_view(), name="reservations"),
    path("reservation/<int:pk>/annuler/", views.annuler, name="annuler"),
    path("reservation/<int:pk>/modifier/", views.modifier, name="modifier"),
    path("reservation/<int:pk>/terminer/", views.terminer, name="terminer"),
    path("deverrouiller/<str:code>/", views.Deverrouiller.as_view(), name="deverrouiller"),  # lien contenu dans le QR
    path("assistant/", views_ia.assistant_mobilite, name="assistant"),  # IA : assistant de mobilité
    path("assistant/transcrire/", views_ia.assistant_transcrire, name="assistant_transcrire"),  # IA : message vocal -> texte
    path("reservations/<int:pk>/panne/analyser/", views_ia.analyser_photo_panne, name="panne_analyser"),  # IA : panne par photo
    path("disponibilite/", views_ia.disponibilite_prevue, name="disponibilite"),  # IA : disponibilité prévue d'une station
    path("coach/", views.CoachEco.as_view(), name="coach"),  # IA : coach éco et badges
    path("coach/message/", views_ia.message_coach, name="coach_message"),
    path("alertes/signaler/", views.alerte_signaler, name="alerte_signaler"),
    path("alertes/<int:pk>/vote/", views.alerte_vote, name="alerte_vote"),
    path("gestion/alertes/<int:pk>/supprimer/", views.alerte_supprimer, name="alerte_supprimer"),
    # Administration
    path("gestion/", views.AdminMobilite.as_view(), name="admin"),
    path("nouveau/", views.ItemCreate.as_view(), name="create"),  # nouvelle station
    path("gestion/stations/<int:pk>/", views.AdminStation.as_view(), name="admin_station"),
    path("gestion/stations/<int:pk>/modifier/", views.StationUpdate.as_view(), name="station_update"),
    path("gestion/stations/<int:pk>/supprimer/", views.station_supprimer, name="station_delete"),
    path("gestion/stations/<int:pk>/borne/", views.AdminBorne.as_view(), name="borne"),
    path("gestion/stations/<int:pk>/borne/scan/", views.borne_scan, name="borne_scan"),
    path("gestion/reservations/<int:pk>/terminer/", views.admin_terminer, name="admin_terminer"),
    path("gestion/pannes/<int:pk>/reparee/", views.panne_reparee, name="panne_reparee"),
    path("gestion/statistiques/", views.AdminStatistiques.as_view(), name="admin_stats"),
    path("gestion/bilan/", views.AdminBilan.as_view(), name="admin_bilan"),
    path("gestion/bilan/export.csv", views.bilan_csv, name="admin_bilan_csv"),
    path("gestion/bilan/rapport/", views_ia.rapport_bilan, name="bilan_rapport"),  # IA : rapport pour le conseil municipal
    path("gestion/nouvelles-stations/", views.AdminEmplacements.as_view(), name="admin_emplacements"),  # IA : emplacements conseillés
    path("gestion/stock/<int:pk>/", views.stock_update, name="stock_update"),
    path("gestion/reequilibrage/", views.AdminReequilibrage.as_view(), name="admin_reequilibrage"),  # IA : rééquilibrage
    path("gestion/reequilibrage/deplacer/", views.deplacement_faire, name="deplacement_faire"),
    path("gestion/reequilibrage/<int:pk>/annuler/", views.deplacement_annuler, name="deplacement_annuler"),
    path("gestion/reequilibrage/feuille-de-route/", views_ia.feuille_reequilibrage, name="reequilibrage_feuille"),
    path("gestion/maintenance/", views.AdminMaintenance.as_view(), name="admin_maintenance"),  # IA : maintenance prédictive
    path("gestion/maintenance/revision/", views.revision_faire, name="revision_faire"),
    path("gestion/maintenance/revision/<int:pk>/annuler/", views.revision_annuler, name="revision_annuler"),
    path("gestion/maintenance/ordre-de-travail/", views_ia.ordre_maintenance, name="maintenance_ordre"),
    path("gestion/reservations/", views.AdminReservations.as_view(), name="admin_reservations"),
    path("gestion/reservations/<int:pk>/annuler/", views.admin_annuler, name="admin_annuler"),
    path("gestion/transports/", views.AdminTransports.as_view(), name="admin_transports"),
    path("gestion/transports/<int:pk>/decision/", views.decider, name="transport_decide"),
    path("gestion/transports/<int:pk>/analyser/", views.proposition_analyser, name="proposition_analyser"),  # IA : tri des propositions
]
