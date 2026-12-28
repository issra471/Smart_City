from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .admin_views import (
    AdminDashboardView,
    AdminEventListView,
    AdminModuleOverviewView,
    AdminSimilarUsersView,
    AdminUserDetailView,
    AdminUserListView,
    AdminUserStatsView,
    AdminUserUpdateView,
    AdminUserBanView,
)

app_name = "accounts"
urlpatterns = [
    path("connexion/", views.LoginView.as_view(), name="login"),
    path("connexion/face-id/", views.FaceIdLoginView.as_view(), name="face_id_login"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="logout"),
    path("inscription/", views.SignUpView.as_view(), name="signup"),
    path("profil/", views.ProfileUpdateView.as_view(), name="profile"),
    path("parametres/", views.ProfileUpdateView.as_view(), name="settings"),
    path("compte/supprimer/", views.AccountDeleteView.as_view(), name="delete"),
    path("face-id/enregistrer/", views.FaceIdEnrollView.as_view(), name="face_id_enroll"),
    path("mot-de-passe/modifier/", views.PasswordChangeView.as_view(), name="password_change"),
    path("administration/", AdminDashboardView.as_view(), name="admin_dashboard"),
    path("administration/utilisateurs/", AdminUserListView.as_view(), name="admin_users"),
    path("administration/utilisateurs/statistiques/", AdminUserStatsView.as_view(), name="admin_users_stats"),
    path("administration/utilisateurs/similaires/", AdminSimilarUsersView.as_view(), name="admin_similar_users"),
    path("administration/utilisateurs/<int:pk>/", AdminUserDetailView.as_view(), name="admin_user_detail"),
    path("administration/utilisateurs/<int:pk>/modifier/", AdminUserUpdateView.as_view(), name="admin_user_edit"),
    path("administration/utilisateurs/<int:pk>/bannir/", AdminUserBanView.as_view(), name="admin_user_ban"),
    path("administration/modules/", AdminModuleOverviewView.as_view(), name="admin_modules"),
    path("administration/evenements/", AdminEventListView.as_view(), name="admin_events"),
    path("mot-de-passe-oublie/", views.PasswordResetView.as_view(), name="password_reset"),
    path("mot-de-passe-oublie/code/", views.PasswordResetVerifyView.as_view(), name="password_reset_verify"),
    path("mot-de-passe-oublie/renvoyer/", views.PasswordResetResendView.as_view(), name="password_reset_resend"),
    path("mot-de-passe-oublie/nouveau/", views.PasswordResetNewView.as_view(), name="password_reset_new"),
    path("mot-de-passe-oublie/envoye/", views.PasswordResetDoneView.as_view(), name="password_reset_done"),
    path("mot-de-passe/termine/", views.PasswordResetCompleteView.as_view(), name="password_reset_complete"),
    path("mot-de-passe/<uidb64>/<token>/", views.PasswordResetConfirmView.as_view(), name="password_reset_confirm"),
]
