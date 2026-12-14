from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Publicacion(models.Model):
    titulo = models.CharField(max_length=200)
    autor = models.CharField(max_length=180, blank=True, default="")
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    resumen = models.CharField(max_length=300, blank=True)
    contenido = models.TextField()
    imagen = models.ImageField(upload_to="blog/", blank=True, null=True)
    categoria = models.CharField(max_length=100, blank=True)
    publicado = models.BooleanField(default=False)
    notificar_suscriptores = models.BooleanField(default=False, help_text="Enviar aviso de esta nueva publicación a miembros que autorizaron recibir novedades.")
    fecha_publicacion = models.DateTimeField(default=timezone.now)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_publicacion"]
        verbose_name = "Publicación"
        verbose_name_plural = "Publicaciones"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.titulo)[:200] or "publicacion"
            candidato = base
            numero = 2
            while Publicacion.objects.filter(slug=candidato).exclude(pk=self.pk).exists():
                candidato = f"{base}-{numero}"
                numero += 1
            self.slug = candidato
        super().save(*args, **kwargs)

    def __str__(self):
        return self.titulo


class Video(models.Model):
    CATEGORIA_NARANON = "naranon"
    CATEGORIA_MUSICALES = "musicales"
    CATEGORIA_PELICULAS = "peliculas"
    CATEGORIAS = [
        (CATEGORIA_NARANON, "Material Nar-Anon"),
        (CATEGORIA_MUSICALES, "Musicales"),
        (CATEGORIA_PELICULAS, "Películas"),
    ]

    titulo = models.CharField(max_length=200)
    categoria = models.CharField(max_length=20, choices=CATEGORIAS, default=CATEGORIA_NARANON, db_index=True)
    descripcion = models.TextField(blank=True)
    url = models.URLField(max_length=500)
    miniatura = models.URLField(max_length=500, blank=True)
    publicado = models.BooleanField(default=False)
    orden = models.PositiveIntegerField(default=0, db_index=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["categoria", "orden", "-fecha_creacion"]
        verbose_name = "Video"
        verbose_name_plural = "Videos"

    def __str__(self):
        return self.titulo


class ZoomMeeting(models.Model):
    ESTADO_EN_VIVO = "live"
    ESTADO_FINALIZADA = "ended"
    ESTADOS = [
        (ESTADO_EN_VIVO, "En vivo"),
        (ESTADO_FINALIZADA, "Finalizada"),
    ]

    meeting_id = models.CharField(max_length=40, db_index=True)
    meeting_uuid = models.CharField(max_length=255, blank=True, db_index=True)
    topic = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=ESTADOS, default=ESTADO_FINALIZADA)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    last_event_ts = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name = "Reunión de Zoom"
        verbose_name_plural = "Reuniones de Zoom"

    def __str__(self):
        return f"{self.topic or self.meeting_id} ({self.get_status_display()})"


class ZoomRoom(models.Model):
    SLUG_CEFE = "cefe"
    SLUG_ESTUDIO_PASOS = "estudio-pasos"

    slug = models.SlugField(max_length=40, unique=True)
    nombre = models.CharField(max_length=100)
    meeting_number = models.CharField(max_length=40, blank=True)
    passcode = models.CharField(max_length=100, blank=True)
    activa = models.BooleanField(default=False)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Sala de Zoom"
        verbose_name_plural = "Salas de Zoom"

    def __str__(self):
        return self.nombre


class PerfilMiembro(models.Model):
    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil_miembro")
    fecha_nacimiento = models.DateField(null=True, blank=True)
    debe_cambiar_password = models.BooleanField(default=False)
    acepta_cumpleanos = models.BooleanField(default=False)
    acepta_recordatorios = models.BooleanField(default=False)
    acepta_novedades = models.BooleanField(default=False)
    acepta_promociones = models.BooleanField(default=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Perfil de miembro"
        verbose_name_plural = "Perfiles de miembros"

    def __str__(self):
        return self.usuario.get_full_name() or self.usuario.username


class Libro(models.Model):
    titulo = models.CharField(max_length=220)
    autor = models.CharField(max_length=180, blank=True)
    descripcion = models.TextField(blank=True)
    archivo_key = models.CharField(max_length=100, unique=True)
    nombre_archivo = models.CharField(max_length=255)
    activo = models.BooleanField(default=True)
    notificar_suscriptores = models.BooleanField(default=False, help_text="Avisar por correo a los miembros que aceptaron recibir novedades.")
    orden = models.PositiveIntegerField(default=0, db_index=True)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="libros_cargados")
    creado_en = models.DateTimeField(auto_now_add=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["orden", "titulo"]
        verbose_name = "Libro privado"
        verbose_name_plural = "Libros privados"

    def __str__(self):
        return self.titulo


class ReunionProgramada(models.Model):
    class Frecuencia(models.TextChoices):
        UNICA = "UNICA", "Una sola vez"
        SEMANAL = "SEMANAL", "Cada semana"

    nombre = models.CharField(max_length=180)
    descripcion = models.TextField(blank=True)
    frecuencia = models.CharField(max_length=10, choices=Frecuencia.choices, default=Frecuencia.UNICA)
    fecha_hora = models.DateTimeField(db_index=True, help_text="Fecha de la primera ocurrencia o de la reunión única.")
    lugar = models.CharField(max_length=220, blank=True)
    enlace = models.URLField(max_length=500, blank=True)
    recordatorio_horas = models.PositiveIntegerField(default=24, help_text="Horas antes de la reunión para enviar el recordatorio. Usa 0 para desactivar.")
    activa = models.BooleanField(default=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reuniones_creadas")
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha_hora"]
        verbose_name = "Reunión programada"
        verbose_name_plural = "Reuniones programadas"

    def __str__(self):
        return f"{self.nombre} · {self.fecha_hora:%d/%m/%Y %H:%M}"


class PlantillaCorreo(models.Model):
    class Tipo(models.TextChoices):
        CUMPLEANOS = "CUMPLEANOS", "Cumpleaños"
        REUNION = "REUNION", "Recordatorio de reunión"
        INFORMATIVO = "INFORMATIVO", "Información y tips"
        NOVEDAD = "NOVEDAD", "Nueva publicación del blog"
        PROMOCION = "PROMOCION", "Publicidad y promociones"

    tipo = models.CharField(max_length=20, choices=Tipo.choices, unique=True)
    nombre = models.CharField(max_length=120)
    asunto = models.CharField(max_length=220)
    contenido = models.TextField(help_text="Puedes usar {{nombre}}, {{reunion}}, {{fecha}}, {{hora}}, {{lugar}}, {{enlace}}, {{publicacion}}, {{resumen}} y {{url}}.")
    activa = models.BooleanField(default=True)
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Plantilla de correo"
        verbose_name_plural = "Plantillas de correo"

    def __str__(self):
        return self.nombre


class Comunicacion(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        PENDIENTE = "PENDIENTE", "En cola"
        ENVIADA = "ENVIADA", "Enviada"
        ERROR = "ERROR", "Con errores"

    class TipoEnvio(models.TextChoices):
        REUNION = "REUNION", "Aviso de reuniones"
        NOVEDAD = "NOVEDAD", "Novedades, publicaciones y tips"
        PROMOCION = "PROMOCION", "Publicidad y promociones"

    asunto = models.CharField(max_length=220)
    mensaje = models.TextField()
    tipo_envio = models.CharField(max_length=12, choices=TipoEnvio.choices, default=TipoEnvio.NOVEDAD)
    destinatarios_todos = models.BooleanField(default=True)
    destinatarios = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="comunicaciones_programadas")
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.BORRADOR, db_index=True)
    total_destinatarios = models.PositiveIntegerField(default=0)
    enviados = models.PositiveIntegerField(default=0)
    fallidos = models.PositiveIntegerField(default=0)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="comunicaciones_creadas")
    creada_en = models.DateTimeField(auto_now_add=True)
    enviada_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-creada_en"]
        verbose_name = "Comunicación"
        verbose_name_plural = "Comunicaciones"

    def __str__(self):
        return self.asunto


class NotificacionEnviada(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificaciones_enviadas")
    tipo = models.CharField(max_length=20)
    clave_unica = models.CharField(max_length=180, unique=True)
    enviada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-enviada_en"]
        verbose_name = "Notificación enviada"
        verbose_name_plural = "Notificaciones enviadas"

    def __str__(self):
        return f"{self.tipo} · {self.usuario}"
