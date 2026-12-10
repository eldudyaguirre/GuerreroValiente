# Generated for the private management area, member library and notifications.
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def crear_plantillas_iniciales(apps, schema_editor):
    PlantillaCorreo = apps.get_model("contenido", "PlantillaCorreo")
    plantillas = [
        {
            "tipo": "CUMPLEANOS",
            "nombre": "Saludo de cumpleaños",
            "asunto": "¡Feliz cumpleaños, {{nombre}}!",
            "contenido": (
                "Hola {{nombre}},\n\n"
                "Desde Guerrer@ Valiente queremos desearte un feliz cumpleaños. "
                "Que este nuevo año de vida esté lleno de serenidad, esperanza y momentos buenos.\n\n"
                "Con cariño,\nGuerrer@ Valiente"
            ),
        },
        {
            "tipo": "REUNION",
            "nombre": "Recordatorio de reunión",
            "asunto": "Recordatorio: {{reunion}}",
            "contenido": (
                "Hola {{nombre}},\n\n"
                "Te recordamos nuestra próxima reunión: {{reunion}}.\n"
                "Fecha: {{fecha}}\nHora: {{hora}}\n"
                "Lugar: {{lugar}}\nEnlace: {{enlace}}\n\n"
                "Te esperamos.\nGuerrer@ Valiente"
            ),
        },
        {
            "tipo": "INFORMATIVO",
            "nombre": "Información y tips",
            "asunto": "Una nota de Guerrer@ Valiente",
            "contenido": "Hola {{nombre}},\n\n",
        },
    ]
    for datos in plantillas:
        PlantillaCorreo.objects.get_or_create(tipo=datos["tipo"], defaults=datos)


def crear_perfiles_existentes(apps, schema_editor):
    PerfilMiembro = apps.get_model("contenido", "PerfilMiembro")
    app_label, model_name = settings.AUTH_USER_MODEL.split(".")
    User = apps.get_model(app_label, model_name)
    existentes = set(PerfilMiembro.objects.values_list("usuario_id", flat=True))
    faltantes = [
        PerfilMiembro(usuario_id=usuario_id)
        for usuario_id in User.objects.values_list("pk", flat=True)
        if usuario_id not in existentes
    ]
    if faltantes:
        PerfilMiembro.objects.bulk_create(faltantes, batch_size=500)


def eliminar_plantillas_iniciales(apps, schema_editor):
    PlantillaCorreo = apps.get_model("contenido", "PlantillaCorreo")
    PlantillaCorreo.objects.filter(tipo__in=["CUMPLEANOS", "REUNION", "INFORMATIVO"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenido", "0005_seed_zoom_rooms"),
    ]

    operations = [
        migrations.AddField(
            model_name="video",
            name="orden",
            field=models.PositiveIntegerField(db_index=True, default=0),
        ),
        migrations.AlterModelOptions(
            name="video",
            options={
                "ordering": ["categoria", "orden", "-fecha_creacion"],
                "verbose_name": "Video",
                "verbose_name_plural": "Videos",
            },
        ),
        migrations.CreateModel(
            name="PerfilMiembro",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("fecha_nacimiento", models.DateField(blank=True, null=True)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("usuario", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="perfil_miembro", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Perfil de miembro", "verbose_name_plural": "Perfiles de miembros"},
        ),
        migrations.RunPython(crear_perfiles_existentes, migrations.RunPython.noop),
        migrations.CreateModel(
            name="Libro",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("titulo", models.CharField(max_length=220)),
                ("autor", models.CharField(blank=True, max_length=180)),
                ("descripcion", models.TextField(blank=True)),
                ("archivo_key", models.CharField(max_length=100, unique=True)),
                ("nombre_archivo", models.CharField(max_length=255)),
                ("activo", models.BooleanField(default=True)),
                ("orden", models.PositiveIntegerField(db_index=True, default=0)),
                ("creado_en", models.DateTimeField(auto_now_add=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
                ("cargado_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="libros_cargados", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["orden", "titulo"],
                "verbose_name": "Libro privado",
                "verbose_name_plural": "Libros privados",
            },
        ),
        migrations.CreateModel(
            name="ReunionProgramada",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("nombre", models.CharField(max_length=180)),
                ("descripcion", models.TextField(blank=True)),
                ("frecuencia", models.CharField(choices=[("UNICA", "Una sola vez"), ("SEMANAL", "Cada semana")], default="UNICA", max_length=10)),
                ("fecha_hora", models.DateTimeField(db_index=True, help_text="Fecha de la primera ocurrencia o de la reunión única.")),
                ("lugar", models.CharField(blank=True, max_length=220)),
                ("enlace", models.URLField(blank=True, max_length=500)),
                ("recordatorio_horas", models.PositiveIntegerField(default=24, help_text="Horas antes de la reunión para enviar el recordatorio. Usa 0 para desactivar.")),
                ("activa", models.BooleanField(default=True)),
                ("creada_en", models.DateTimeField(auto_now_add=True)),
                ("creada_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="reuniones_creadas", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["fecha_hora"],
                "verbose_name": "Reunión programada",
                "verbose_name_plural": "Reuniones programadas",
            },
        ),
        migrations.CreateModel(
            name="PlantillaCorreo",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(choices=[("CUMPLEANOS", "Cumpleaños"), ("REUNION", "Recordatorio de reunión"), ("INFORMATIVO", "Información y tips")], max_length=20, unique=True)),
                ("nombre", models.CharField(max_length=120)),
                ("asunto", models.CharField(max_length=220)),
                ("contenido", models.TextField(help_text="Puedes usar {{nombre}}, {{reunion}}, {{fecha}}, {{hora}}, {{lugar}} y {{enlace}}.")),
                ("activa", models.BooleanField(default=True)),
                ("actualizado_en", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["nombre"],
                "verbose_name": "Plantilla de correo",
                "verbose_name_plural": "Plantillas de correo",
            },
        ),
        migrations.CreateModel(
            name="Comunicacion",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("asunto", models.CharField(max_length=220)),
                ("mensaje", models.TextField()),
                ("destinatarios_todos", models.BooleanField(default=True)),
                ("estado", models.CharField(choices=[("BORRADOR", "Borrador"), ("PENDIENTE", "En cola"), ("ENVIADA", "Enviada"), ("ERROR", "Con errores")], db_index=True, default="BORRADOR", max_length=12)),
                ("total_destinatarios", models.PositiveIntegerField(default=0)),
                ("enviados", models.PositiveIntegerField(default=0)),
                ("fallidos", models.PositiveIntegerField(default=0)),
                ("creada_en", models.DateTimeField(auto_now_add=True)),
                ("enviada_en", models.DateTimeField(blank=True, null=True)),
                ("creada_por", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="comunicaciones_creadas", to=settings.AUTH_USER_MODEL)),
                ("destinatarios", models.ManyToManyField(blank=True, related_name="comunicaciones_programadas", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-creada_en"],
                "verbose_name": "Comunicación",
                "verbose_name_plural": "Comunicaciones",
            },
        ),
        migrations.CreateModel(
            name="NotificacionEnviada",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(max_length=20)),
                ("clave_unica", models.CharField(max_length=180, unique=True)),
                ("enviada_en", models.DateTimeField(auto_now_add=True)),
                ("usuario", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notificaciones_enviadas", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-enviada_en"],
                "verbose_name": "Notificación enviada",
                "verbose_name_plural": "Notificaciones enviadas",
            },
        ),
        migrations.RunPython(crear_plantillas_iniciales, eliminar_plantillas_iniciales),
    ]
