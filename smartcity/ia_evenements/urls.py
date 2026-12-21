"""
URLs du module IA (recommandation d'événements).
"""

from django.urls import path

from . import views

app_name = "ia_evenements"
urlpatterns = [
    path("recommandations/", views.recommandations, name="recommandations"),
    path("evenements/generer/", views.generate_event_description, name="generate_event_description"),
]
