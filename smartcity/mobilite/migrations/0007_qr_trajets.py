import secrets

from django.db import migrations, models


def nouveau_jeton():
    return secrets.token_urlsafe(9)


def remplir_jetons(apps, schema_editor):
    Station = apps.get_model("mobilite", "Station")
    for station in Station.objects.all():
        station.qr_token = nouveau_jeton()
        station.save(update_fields=["qr_token"])


class Migration(migrations.Migration):

    dependencies = [
        ("mobilite", "0006_gestion_admin"),
    ]

    operations = [
        migrations.AddField(
            model_name="station",
            name="qr_token",
            field=models.CharField(max_length=32, null=True, editable=False),
        ),
        migrations.RunPython(remplir_jetons, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="station",
            name="qr_token",
            field=models.CharField(default=nouveau_jeton, editable=False, max_length=32, unique=True),
        ),
        migrations.AddField(
            model_name="reservation",
            name="debut",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Début du trajet"),
        ),
        migrations.AddField(
            model_name="reservation",
            name="fin",
            field=models.DateTimeField(blank=True, null=True, verbose_name="Fin du trajet"),
        ),
        migrations.AlterField(
            model_name="reservation",
            name="statut",
            field=models.CharField(
                choices=[("confirmee", "Confirmée"), ("en_cours", "En cours"), ("terminee", "Terminée"), ("annulee", "Annulée")],
                default="confirmee",
                max_length=20,
            ),
        ),
    ]
