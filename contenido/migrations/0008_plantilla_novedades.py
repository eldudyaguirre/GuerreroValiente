from django.db import migrations, models


def crear_plantilla_novedades(apps, schema_editor):
    PlantillaCorreo = apps.get_model("contenido", "PlantillaCorreo")
    PlantillaCorreo.objects.get_or_create(
        tipo="NOVEDAD",
        defaults={
            "nombre": "Aviso de nueva publicación",
            "asunto": "Nueva publicación: {{publicacion}}",
            "contenido": (
                "Hola {{nombre}},\\n\\n"
                "Tenemos una nueva publicación en Guerrer@ Valiente: {{publicacion}}.\\n\\n"
                "{{resumen}}\\n\\n"
                "Puedes leerla aquí: {{url}}\\n\\n"
                "Recibes este mensaje porque autorizaste recibir novedades por correo."
            ),
            "activa": True,
        },
    )


class Migration(migrations.Migration):
    dependencies = [
        ("contenido", "0007_preferencias_y_primer_acceso"),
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
                ],
                max_length=20,
                unique=True,
            ),
        ),
        migrations.AlterField(
            model_name="plantillacorreo",
            name="contenido",
            field=models.TextField(
                help_text="Puedes usar {{nombre}}, {{reunion}}, {{fecha}}, {{hora}}, {{lugar}}, {{enlace}}, {{publicacion}}, {{resumen}} y {{url}}."
            ),
        ),
        migrations.RunPython(crear_plantilla_novedades, migrations.RunPython.noop),
    ]
