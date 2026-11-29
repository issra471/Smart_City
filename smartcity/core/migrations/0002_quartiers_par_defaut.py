"""Les 6 quartiers de départ (mêmes noms que les stations de mobilité). L'administration peut les modifier."""
from django.db import migrations

QUARTIERS = [
    ("Gammarth", 36.9106, 10.2870, 2000),
    ("La Marsa", 36.8782, 10.3247, 1800),
    ("Carthage", 36.8528, 10.3233, 1600),
    ("La Goulette", 36.8183, 10.3050, 1500),
    ("Le Lac", 36.8325, 10.2330, 2200),
    ("Tunis Centre", 36.8002, 10.1858, 2500),
]


def creer(apps, schema_editor):
    Quartier = apps.get_model("core", "Quartier")
    for nom, lat, lng, rayon in QUARTIERS:
        Quartier.objects.get_or_create(nom=nom, defaults={"latitude": lat, "longitude": lng, "rayon": rayon})


class Migration(migrations.Migration):

    dependencies = [("core", "0001_quartiers_notifications")]

    operations = [migrations.RunPython(creer, migrations.RunPython.noop)]
