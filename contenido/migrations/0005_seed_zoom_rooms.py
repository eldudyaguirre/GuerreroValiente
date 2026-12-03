from django.db import migrations


def crear_salas(apps, schema_editor):
    ZoomRoom = apps.get_model("contenido", "ZoomRoom")
    ZoomRoom.objects.get_or_create(
        slug="cefe",
        defaults={"nombre": "CEFE – Solo por hoy", "activa": False},
    )
    ZoomRoom.objects.get_or_create(
        slug="estudio-pasos",
        defaults={"nombre": "Estudio de los Pasos", "activa": False},
    )


def eliminar_salas(apps, schema_editor):
    ZoomRoom = apps.get_model("contenido", "ZoomRoom")
    ZoomRoom.objects.filter(slug__in=["cefe", "estudio-pasos"]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("contenido", "0004_zoomroom"),
    ]

    operations = [
        migrations.RunPython(crear_salas, eliminar_salas),
    ]
