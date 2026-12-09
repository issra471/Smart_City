from django.db import migrations


def initialiser_historique(apps, schema_editor):
    Observation = apps.get_model("animaux", "Observation")
    SuiviAnimal = apps.get_model("animaux", "SuiviAnimal")
    HistoriqueStatutAnimal = apps.get_model("animaux", "HistoriqueStatutAnimal")

    for obs in Observation.objects.all().order_by("pk"):
        if HistoriqueStatutAnimal.objects.filter(signalement=obs).exists():
            continue
        # Entrée initiale "Signalé" (statut ouvert) à la date de création du signalement.
        HistoriqueStatutAnimal.objects.create(
            signalement=obs,
            ancien_statut="",
            nouveau_statut="ouvert",
            auteur_id=obs.user_id,
            date=obs.created_at,
        )
        dernier_statut = "ouvert"
        for suivi in SuiviAnimal.objects.filter(observation=obs).order_by("created_at", "pk"):
            if suivi.statut != dernier_statut:
                HistoriqueStatutAnimal.objects.create(
                    signalement=obs,
                    ancien_statut=dernier_statut,
                    nouveau_statut=suivi.statut,
                    auteur_id=suivi.auteur_id,
                    date=suivi.created_at,
                )
                dernier_statut = suivi.statut
        if obs.statut != dernier_statut:
            HistoriqueStatutAnimal.objects.create(
                signalement=obs,
                ancien_statut=dernier_statut,
                nouveau_statut=obs.statut,
                auteur_id=None,
                date=obs.updated_at or obs.created_at,
            )


def annuler_historique(apps, schema_editor):
    HistoriqueStatutAnimal = apps.get_model("animaux", "HistoriqueStatutAnimal")
    HistoriqueStatutAnimal.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("animaux", "0008_historiquestatutanimal_et_en_soins"),
    ]

    operations = [
        migrations.RunPython(initialiser_historique, annuler_historique),
    ]
