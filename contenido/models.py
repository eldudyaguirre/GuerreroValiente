from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Publicacion(models.Model):
    titulo = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    resumen = models.CharField(max_length=300, blank=True)
    contenido = models.TextField()
    imagen = models.ImageField(
        upload_to="blog/",
        blank=True,
        null=True,
    )
    categoria = models.CharField(max_length=100, blank=True)
    publicado = models.BooleanField(default=False)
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

            while Publicacion.objects.filter(
                slug=candidato
            ).exclude(pk=self.pk).exists():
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
    categoria = models.CharField(
        max_length=20,
        choices=CATEGORIAS,
        default=CATEGORIA_NARANON,
        db_index=True,
    )
    descripcion = models.TextField(blank=True)
    url = models.URLField(max_length=500)
    miniatura = models.URLField(max_length=500, blank=True)
    publicado = models.BooleanField(default=False)
    solo_miembros = models.BooleanField(
        default=False,
        verbose_name="Visible solo para miembros",
        help_text="Si está marcado, el video no se mostrará en páginas públicas.",
    )
    orden = models.PositiveSmallIntegerField(
        default=0,
        verbose_name="Orden de la serie",
        help_text="Para 31 Días en Nar-Anon, asigna del 1 al 31.",
    )
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_creacion"]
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

