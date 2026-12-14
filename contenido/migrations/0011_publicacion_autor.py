from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0010_plantilla_promociones"),
    ]

    operations = [
        migrations.AddField(
            model_name="publicacion",
            name="autor",
            field=models.CharField(blank=True, default="", max_length=180),
        ),
    ]
