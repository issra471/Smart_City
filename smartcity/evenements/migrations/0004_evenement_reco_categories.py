from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("evenements", "0003_evenement_accessible_pmr_evenement_arbres_plantes_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="evenement",
            name="categorie",
            field=models.CharField(
                choices=[
                    ("culture", "Culture & spectacles"),
                    ("sport", "Sport & bien-être"),
                    ("nature", "Nature & environnement"),
                    ("marche", "Marchés & brocantes"),
                    ("atelier", "Ateliers & formations"),
                    ("famille", "Famille"),
                    ("gastronomie", "Gastronomie"),
                    ("loisirs", "Loisirs"),
                    ("patrimoine", "Patrimoine"),
                    ("sensibilisation", "Sensibilisation"),
                    ("sport_nature", "Sport & Nature"),
                    ("ecologie", "Écologie"),
                    ("autre", "Autre"),
                ],
                default="autre",
                max_length=20,
            ),
        ),
    ]
