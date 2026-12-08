from django.db import migrations, models


def normalize_beginner_level(apps, schema_editor):
    Roadmap = apps.get_model("career", "Roadmap")
    Roadmap.objects.filter(level="begining").update(level="beginner")


class Migration(migrations.Migration):

    dependencies = [
        ("career", "0003_interestoption_domain_alter_interestresult_user"),
    ]

    operations = [
        migrations.RunPython(normalize_beginner_level, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="roadmap",
            name="level",
            field=models.CharField(
                choices=[
                    ("beginner", "Beginner"),
                    ("intermediate", "Intermediate"),
                    ("expert", "Expert"),
                ],
                max_length=20,
            ),
        ),
    ]
