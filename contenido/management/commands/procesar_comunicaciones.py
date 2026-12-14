from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from contenido.email_utils import crear_html_correo_libro, crear_html_correo_novedad, enviar_correo_portal
from django.utils import timezone

from contenido.models import (
    Comunicacion,
    Libro,
    NotificacionEnviada,
    PerfilMiembro,
    PlantillaCorreo,
    Publicacion,
    ReunionProgramada,
)


def _reemplazar(texto, valores):
    resultado = texto or ""
    for clave, valor in valores.items():
        resultado = resultado.replace("{{" + clave + "}}", str(valor or ""))
    return resultado


def _enviar(email, asunto, contenido, mensaje_html=None):
    return enviar_correo_portal(email, asunto, contenido, mensaje_html=mensaje_html)

def _miembros_activos(preferencia=None):
    User = get_user_model()
    usuarios = User.objects.filter(
        is_active=True,
        is_staff=False,
        is_superuser=False,
    ).exclude(email__isnull=True).exclude(email__exact="")
    if preferencia in {"acepta_cumpleanos", "acepta_recordatorios", "acepta_novedades", "acepta_promociones"}:
        usuarios = usuarios.filter(**{f"perfil_miembro__{preferencia}": True})
    return usuarios


class Command(BaseCommand):
    help = "Procesa correos en cola, cumpleaños y recordatorios de reuniones."

    def add_arguments(self, parser):
        parser.add_argument(
            "--solo-blog",
            action="store_true",
            help="Procesa únicamente las notificaciones pendientes de publicaciones del blog.",
        )
        parser.add_argument(
            "--slug",
            default="",
            help="Limita el envío a una publicación concreta por su slug.",
        )
        parser.add_argument(
            "--solo-libros",
            action="store_true",
            help="Procesa únicamente los avisos pendientes de nuevos libros.",
        )
        parser.add_argument(
            "--libro-id",
            type=int,
            default=None,
            help="Limita el aviso a un libro concreto.",
        )

    def handle(self, *args, **options):
        if options.get("solo_blog"):
            novedades = self._procesar_novedades_blog(slug=options.get("slug") or None)
            self.stdout.write(self.style.SUCCESS(
                f"Notificaciones del blog: {novedades} correos enviados correctamente."
            ))
            return

        if options.get("solo_libros"):
            enviados = self._procesar_novedades_libros(libro_id=options.get("libro_id"))
            self.stdout.write(self.style.SUCCESS(
                f"Notificaciones de libros: {enviados} correos enviados correctamente."
            ))
            return

        enviados, fallidos = self._procesar_comunicaciones()
        cumpleanos = self._procesar_cumpleanos()
        reuniones = self._procesar_reuniones()
        novedades = self._procesar_novedades_blog()
        libros = self._procesar_novedades_libros()
        self.stdout.write(self.style.SUCCESS(
            "Proceso finalizado. "
            f"Comunicaciones: {enviados} enviados, {fallidos} fallidos; "
            f"cumpleaños: {cumpleanos}; recordatorios de reuniones: {reuniones}; "
            f"novedades de blog: {novedades}; nuevos libros: {libros}."
        ))

    def _procesar_comunicaciones(self):
        enviados = 0
        fallidos = 0
        pendientes = Comunicacion.objects.filter(
            estado=Comunicacion.Estado.PENDIENTE
        ).prefetch_related("destinatarios")
        for comunicacion in pendientes:
            comunicacion.estado = Comunicacion.Estado.ERROR
            comunicacion.save(update_fields=["estado"])
            preferencia = {
                Comunicacion.TipoEnvio.REUNION: "acepta_recordatorios",
                Comunicacion.TipoEnvio.NOVEDAD: "acepta_novedades",
                Comunicacion.TipoEnvio.PROMOCION: "acepta_promociones",
            }.get(comunicacion.tipo_envio, "acepta_novedades")
            usuarios = _miembros_activos(preferencia)
            if not comunicacion.destinatarios_todos:
                usuarios = usuarios.filter(
                    pk__in=comunicacion.destinatarios.values_list("pk", flat=True)
                )
            total = 0
            ok = 0
            errores = 0
            for usuario in usuarios.iterator():
                total += 1
                try:
                    valores = {
                        "nombre": usuario.first_name or usuario.username,
                        "usuario": usuario.username,
                    }
                    asunto = _reemplazar(comunicacion.asunto, valores)
                    contenido = _reemplazar(comunicacion.mensaje, valores)
                    _enviar(usuario.email, asunto, contenido)
                    ok += 1
                except Exception as exc:
                    errores += 1
                    self.stderr.write(f"Comunicacion {comunicacion.pk}, usuario {usuario.pk}: {exc}")
            comunicacion.total_destinatarios = total
            comunicacion.enviados = ok
            comunicacion.fallidos = errores
            comunicacion.estado = Comunicacion.Estado.ENVIADA if errores == 0 else Comunicacion.Estado.ERROR
            comunicacion.enviada_en = timezone.now()
            comunicacion.save(update_fields=[
                "total_destinatarios", "enviados", "fallidos", "estado", "enviada_en"
            ])
            enviados += ok
            fallidos += errores
        return enviados, fallidos

    def _procesar_cumpleanos(self):
        hoy = timezone.localdate()
        plantilla = PlantillaCorreo.objects.filter(
            tipo=PlantillaCorreo.Tipo.CUMPLEANOS,
            activa=True,
        ).first()
        if not plantilla:
            return 0
        enviados = 0
        perfiles = PerfilMiembro.objects.filter(
            fecha_nacimiento__month=hoy.month,
            fecha_nacimiento__day=hoy.day,
            usuario__is_active=True,
            usuario__is_staff=False,
            usuario__is_superuser=False,
            acepta_cumpleanos=True,
        ).exclude(usuario__email__isnull=True).exclude(usuario__email__exact="").select_related("usuario")
        for perfil in perfiles.iterator():
            usuario = perfil.usuario
            clave = f"cumpleanos:{usuario.pk}:{hoy.year}"
            if NotificacionEnviada.objects.filter(clave_unica=clave).exists():
                continue
            nombre = usuario.first_name or usuario.username
            valores = {"nombre": nombre, "usuario": usuario.username}
            asunto = _reemplazar(plantilla.asunto, valores)
            contenido = _reemplazar(plantilla.contenido, valores)
            try:
                _enviar(usuario.email, asunto, contenido)
                NotificacionEnviada.objects.get_or_create(
                    clave_unica=clave,
                    defaults={"usuario": usuario, "tipo": "CUMPLEANOS"},
                )
                enviados += 1
            except Exception as exc:
                self.stderr.write(f"Cumpleaños, usuario {usuario.pk}: {exc}")
        return enviados

    def _procesar_reuniones(self):
        ahora = timezone.now()
        plantilla = PlantillaCorreo.objects.filter(
            tipo=PlantillaCorreo.Tipo.REUNION,
            activa=True,
        ).first()
        if not plantilla:
            return 0
        enviados = 0
        reuniones = ReunionProgramada.objects.filter(activa=True).order_by("fecha_hora")
        for reunion in reuniones.iterator():
            if reunion.recordatorio_horas <= 0:
                continue

            fecha_evento = reunion.fecha_hora
            if reunion.frecuencia == ReunionProgramada.Frecuencia.SEMANAL:
                if fecha_evento <= ahora:
                    dias_transcurridos = max((ahora.date() - fecha_evento.date()).days, 0)
                    semanas = dias_transcurridos // 7
                    fecha_evento = fecha_evento + timedelta(weeks=semanas)
                    while fecha_evento <= ahora:
                        fecha_evento += timedelta(weeks=1)
            elif fecha_evento <= ahora:
                continue

            momento_recordatorio = fecha_evento - timedelta(hours=reunion.recordatorio_horas)
            if ahora < momento_recordatorio or fecha_evento <= ahora:
                continue

            fecha_local = timezone.localtime(fecha_evento)
            miembros = _miembros_activos("acepta_recordatorios")
            for usuario in miembros.iterator():
                clave = f"reunion:{reunion.pk}:{fecha_evento.isoformat()}:{usuario.pk}"
                if NotificacionEnviada.objects.filter(clave_unica=clave).exists():
                    continue
                valores = {
                    "nombre": usuario.first_name or usuario.username,
                    "reunion": reunion.nombre,
                    "fecha": fecha_local.strftime("%d/%m/%Y"),
                    "hora": fecha_local.strftime("%H:%M"),
                    "lugar": reunion.lugar,
                    "enlace": reunion.enlace,
                }
                asunto = _reemplazar(plantilla.asunto, valores)
                contenido = _reemplazar(plantilla.contenido, valores)
                try:
                    _enviar(usuario.email, asunto, contenido)
                    NotificacionEnviada.objects.get_or_create(
                        clave_unica=clave,
                        defaults={"usuario": usuario, "tipo": "REUNION"},
                    )
                    enviados += 1
                except Exception as exc:
                    self.stderr.write(f"Recordatorio reunión {reunion.pk}, usuario {usuario.pk}: {exc}")
        return enviados

    def _procesar_novedades_libros(self, libro_id=None):
        """Notifica libros nuevos a los miembros que aceptaron recibir novedades."""
        enviados = 0
        libros = Libro.objects.filter(
            activo=True,
            notificar_suscriptores=True,
        )
        if libro_id is not None:
            libros = libros.filter(pk=libro_id)

        url = "https://guerrerovaliente.org/biblioteca/"
        for libro in libros.iterator():
            fallidos = 0
            for usuario in _miembros_activos("acepta_novedades").iterator():
                clave = f"libro:{libro.pk}:{usuario.pk}"
                if NotificacionEnviada.objects.filter(clave_unica=clave).exists():
                    continue
                nombre = usuario.first_name or usuario.username
                asunto = f"Nuevo libro en la biblioteca: {libro.titulo}"
                contenido = (
                    f"Hola {nombre},\\n\\n"
                    f"Hemos incorporado «{libro.titulo}» a la biblioteca privada.\\n\\n"
                    f"Puedes entrar a tu biblioteca aquí: {url}\\n\\n"
                    "Un día a la vez,\\nGuerrer@ Valiente"
                )
                try:
                    mensaje_html = crear_html_correo_libro(nombre, libro, url)
                    _enviar(usuario.email, asunto, contenido, mensaje_html=mensaje_html)
                    NotificacionEnviada.objects.get_or_create(
                        clave_unica=clave,
                        defaults={"usuario": usuario, "tipo": "LIBRO"},
                    )
                    enviados += 1
                except Exception as exc:
                    fallidos += 1
                    self.stderr.write(f"Nuevo libro {libro.pk}, usuario {usuario.pk}: {exc}")

            if fallidos == 0:
                libro.notificar_suscriptores = False
                libro.save(update_fields=["notificar_suscriptores"])
        return enviados


    def _procesar_novedades_blog(self, slug=None):
        plantilla = PlantillaCorreo.objects.filter(
            tipo=PlantillaCorreo.Tipo.NOVEDAD,
            activa=True,
        ).first()
        if not plantilla:
            return 0

        enviados = 0
        publicaciones = Publicacion.objects.filter(
            publicado=True,
            notificar_suscriptores=True,
        )
        if slug:
            publicaciones = publicaciones.filter(slug=slug)
        publicaciones = publicaciones.order_by("fecha_publicacion")

        for publicacion in publicaciones.iterator():
            fallidos = 0
            url = f"https://guerrerovaliente.org/blog/{publicacion.slug}/"
            for usuario in _miembros_activos("acepta_novedades").iterator():
                clave = f"publicacion:{publicacion.pk}:{usuario.pk}"
                if NotificacionEnviada.objects.filter(clave_unica=clave).exists():
                    continue

                valores = {
                    "nombre": usuario.first_name or usuario.username,
                    "usuario": usuario.username,
                    "publicacion": publicacion.titulo,
                    "resumen": publicacion.resumen,
                    "url": url,
                }
                asunto = _reemplazar(plantilla.asunto, valores)
                contenido = _reemplazar(plantilla.contenido, valores)
                try:
                    mensaje_html = crear_html_correo_novedad(
                        valores["nombre"],
                        publicacion,
                        url,
                    )
                    _enviar(usuario.email, asunto, contenido, mensaje_html=mensaje_html)
                    NotificacionEnviada.objects.get_or_create(
                        clave_unica=clave,
                        defaults={"usuario": usuario, "tipo": "PUBLICACION"},
                    )
                    enviados += 1
                except Exception as exc:
                    fallidos += 1
                    self.stderr.write(f"Novedad blog {publicacion.pk}, usuario {usuario.pk}: {exc}")

            if fallidos == 0:
                publicacion.notificar_suscriptores = False
                publicacion.save(update_fields=["notificar_suscriptores"])
        return enviados
