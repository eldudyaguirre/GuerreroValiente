from django.db import migrations, models


def crear_plantilla_promociones(apps, schema_editor):
    PlantillaCorreo = apps.get_model("contenido", "PlantillaCorreo")
    PlantillaCorreo.objects.get_or_create(
        tipo="PROMOCION",
        defaults={
            "nombre": "Información de campañas y promociones",
            "asunto": "Información de Guerrer@ Valiente",
            "contenido": (
                "Hola {{nombre}},\n\n"
                "Queremos compartir contigo esta información de Guerrer@ Valiente.\n\n"
                "Recibes este mensaje porque autorizaste recibir publicidad y promociones por correo."
            ),
            "activa": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("contenido", "0009_preferencia_promociones"),
    ]

    operations = [
        migrations.AlterField(
            model_name="plantillacorreo",
            name="tipo",
            field=models.CharField(
                choices=[
                    ("CUMPLEANOS", "Cumpleaños"),
                    ("REUNION", "Recordatorio de reunión"),
                    ("INFORMATIVO", "Información y tips"),
                    ("NOVEDAD", "Nueva publicación del blog"),
                    ("PROMOCION", "Publicidad y promociones"),
                ],
                max_length=20,
                unique=True,
            ),
        ),
        migrations.RunPython(crear_plantilla_promociones, migrations.RunPython.noop),
    ]
