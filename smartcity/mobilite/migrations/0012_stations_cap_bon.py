"""Stations du Cap Bon (Kélibia, Menzel Temim, Hammam Ghezèze), coordonnées OpenStreetMap.
Ne crée que les stations absentes : la migration peut tourner sur une base qui les a déjà."""
from django.db import migrations

STATIONS = [
    ("Kélibia Centre", "Centre-ville, près de la place des Martyrs", 36.84566, 11.09357, {"velo": 8, "trottinette": 5, "scooter": 3, "bus": 12}),
    ("Kélibia Port", "Vieux port, avenue des Martyrs", 36.83539, 11.11174, {"velo": 6, "trottinette": 4}),
    ("Menzel Temim", "Centre-ville", 36.78071, 10.99391, {"velo": 6, "scooter": 3, "bus": 15}),
    ("Hammam Ghezèze", "Centre du village", 36.88827, 11.06749, {"velo": 5, "trottinette": 3}),
]


def ajouter(apps, schema_editor):
    Station = apps.get_model("mobilite", "Station")
    Transport = apps.get_model("mobilite", "Transport")
    for nom, adresse, lat, lng, stock in STATIONS:
        if Station.objects.filter(nom=nom).exists():
            continue
        s = Station.objects.create(nom=nom, adresse=adresse, latitude=lat, longitude=lng)
        for type_, n in stock.items():
            Transport.objects.create(station=s, type=type_, unites_disponibles=n, statut="approuve")


def retirer(apps, schema_editor):
    apps.get_model("mobilite", "Station").objects.filter(nom__in=[s[0] for s in STATIONS]).delete()


class Migration(migrations.Migration):
    dependencies = [("mobilite", "0011_connaissances_rag")]
    operations = [migrations.RunPython(ajouter, retirer)]
