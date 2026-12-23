from django.urls import path
from . import views
from .ia import views as ia_views

app_name = "animaux"
urlpatterns = [
    path("", views.ItemList.as_view(), name="list"),
    # IA locale (JSON) : photo -> espèce, symptômes -> orientation, configuration du formulaire
    path("ia/predire-espece/", ia_views.predire_espece_view, name="ia_predire_espece"),
    path("ia/orienter/", ia_views.orienter_view, name="ia_orienter"),
    path("ia/config/", ia_views.config_view, name="ia_config"),
    path("nouveau/", views.ItemCreate.as_view(), name="create"),
    path("<int:pk>/", views.ItemDetail.as_view(), name="detail"),
    path("<int:pk>/modifier/", views.ItemUpdate.as_view(), name="update"),
    path("<int:pk>/supprimer/", views.supprimer, name="delete"),
    path("<int:pk>/soutenir/", views.soutenir, name="soutenir"),
    path("<int:pk>/engager/", views.engager_volontaire_view, name="engager"),
    path("engagement/<int:engagement_id>/terminer/", views.terminer_engagement_view, name="terminer_engagement"),
    path("<int:pk>/commenter/", views.commenter_view, name="commenter"),
    path("commentaire/<int:comment_id>/supprimer/", views.supprimer_commentaire_view, name="supprimer_commentaire"),
    path("<int:pk>/noter/", views.noter_partenaire_view, name="noter"),
    path("note/<int:note_id>/supprimer/", views.supprimer_note_view, name="supprimer_note"),
    # Administration
    path("<int:pk>/gerer/", views.ItemManage.as_view(), name="gerer"),
    path("<int:pk>/rapide/", views.rapide, name="rapide"),
    path("gestion/", views.AdminAnimaux.as_view(), name="admin"),
    path("gestion/partenaires/", views.PartenaireList.as_view(), name="partenaires"),
    path("gestion/partenaires/nouveau/", views.PartenaireCreate.as_view(), name="partenaire_create"),
    path("gestion/partenaires/<int:pk>/modifier/", views.PartenaireUpdate.as_view(), name="partenaire_update"),
    path("gestion/partenaires/<int:pk>/supprimer/", views.partenaire_supprimer, name="partenaire_delete"),
]
