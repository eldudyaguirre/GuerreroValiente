from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contenido", "0006_area_administrativa"),
    ]

    operations = [
        migrations.AddField(
            model_name="perfilmiembro",
            name="debe_cambiar_password",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="perfilmiembro",
            name="acepta_cumpleanos",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="perfilmiembro",
            name="acepta_recordatorios",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="perfilmiembro",
            name="acepta_novedades",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="publicacion",
            name="notificar_suscriptores",
            field=models.BooleanField(
                default=False,
                help_text="Enviar aviso de esta nueva publicación a miembros que autorizaron recibir novedades.",
            ),
        ),
        migrations.AddField(
            model_name="comunicacion",
            name="tipo_envio",
            field=models.CharField(
                choices=[
                    ("REUNION", "Aviso de reuniones"),
                    ("NOVEDAD", "Novedades, publicaciones y tips"),
                ],
                default="NOVEDAD",
                max_length=12,
            ),
        ),
    ]
