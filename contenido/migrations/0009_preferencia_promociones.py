from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contenido", "0008_plantilla_novedades"),
    ]

    operations = [
        migrations.AddField(
            model_name="perfilmiembro",
            name="acepta_promociones",
            field=models.BooleanField(default=False),
        ),
        migrations.AlterField(
            model_name="comunicacion",
            name="tipo_envio",
            field=models.CharField(
                choices=[
                    ("REUNION", "Aviso de reuniones"),
                    ("NOVEDAD", "Novedades, publicaciones y tips"),
                    ("PROMOCION", "Publicidad y promociones"),
                ],
                default="NOVEDAD",
                max_length=12,
            ),
        ),
    ]
