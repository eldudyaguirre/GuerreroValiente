from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0003_merge_20261203"),
    ]

    operations = [
        migrations.CreateModel(
            name="ZoomRoom",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(max_length=40, unique=True)),
                ("nombre", models.CharField(max_length=100)),
                ("meeting_number", models.CharField(blank=True, max_length=40)),
                ("passcode", models.CharField(blank=True, max_length=100)),
                ("activa", models.BooleanField(default=False)),
                ("actualizada", models.DateTimeField(auto_now=True)),
            ],
            options={
                "verbose_name": "Sala de Zoom",
                "verbose_name_plural": "Salas de Zoom",
                "ordering": ["nombre"],
            },
        ),
    ]
