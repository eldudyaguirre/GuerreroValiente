from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0011_publicacion_autor"),
    ]

    operations = [
        migrations.AddField(
            model_name="libro",
            name="notificar_suscriptores",
            field=models.BooleanField(
                default=False,
                help_text="Avisar por correo a los miembros que aceptaron recibir novedades.",
            ),
        ),
    ]
