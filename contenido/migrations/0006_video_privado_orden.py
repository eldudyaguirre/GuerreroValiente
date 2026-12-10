from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0005_seed_zoom_rooms"),
    ]

    operations = [
        migrations.AddField(
            model_name="video",
            name="solo_miembros",
            field=models.BooleanField(
                default=False,
                help_text="Si está marcado, el video no se mostrará en páginas públicas.",
                verbose_name="Visible solo para miembros",
            ),
        ),
        migrations.AddField(
            model_name="video",
            name="orden",
            field=models.PositiveSmallIntegerField(
                default=0,
                help_text="Para 31 Días en Nar-Anon, asigna del 1 al 31.",
                verbose_name="Orden de la serie",
            ),
        ),
    ]
