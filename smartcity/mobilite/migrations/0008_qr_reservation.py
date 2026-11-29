"""Le QR passe de la station à la réservation : chaque réservation a son code, présenté à la borne."""
from django.db import migrations, models

import mobilite.models


def remplir_codes(apps, schema_editor):
    Reservation = apps.get_model("mobilite", "Reservation")
    pris = set()
    for r in Reservation.objects.all():
        code = mobilite.models.nouveau_code()
        while code in pris:
            code = mobilite.models.nouveau_code()
        pris.add(code)
        r.code = code
        r.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [
        ("mobilite", "0007_qr_trajets"),
    ]

    operations = [
        migrations.RemoveField(model_name="station", name="qr_token"),
        migrations.AddField(
            model_name="reservation",
            name="code",
            field=models.CharField(max_length=8, null=True, editable=False),
        ),
        migrations.RunPython(remplir_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="reservation",
            name="code",
            field=models.CharField(default=mobilite.models.nouveau_code, editable=False, max_length=8, unique=True),
        ),
    ]
