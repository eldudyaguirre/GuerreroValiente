import mimetypes
import logging
import secrets
from functools import wraps
from pathlib import Path
from uuid import uuid4
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .email_utils import enviar_credenciales_temporales

from .gestion_forms import (
    ComunicacionForm,
    LibroForm,
    MiembroForm,
    PlantillaCorreoForm,
    PublicacionForm,
    ReunionForm,
    VideoForm,
    sanitize_blog_html,
)
from .models import (
    Comunicacion,
    Libro,
    NotificacionEnviada,
    PerfilMiembro,
    PlantillaCorreo,
    Publicacion,
    ReunionProgramada,
    Video,
)


logger = logging.getLogger(__name__)


def _es_staff(user):
    return bool(user.is_authenticated and user.is_active and (user.is_staff or user.is_superuser))


def staff_required(view_func):
    @wraps(view_func)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            destino = quote(request.get_full_path(), safe="/")
            return redirect(f"{reverse('gestion_login')}?next={destino}")
        if not _es_staff(request.user):
            return HttpResponseForbidden("No tienes permisos para acceder al área administrativa.")
        return view_func(request, *args, **kwargs)
    return wrapped


def gestion_login(request):
    if _es_staff(request.user):
        return redirect("gestion_dashboard")

    next_url = request.POST.get("next") or request.GET.get("next", "")
    error = ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        usuario = authenticate(request, username=username, password=password)
        if usuario is not None and _es_staff(usuario):
            login(request, usuario)
            if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
            ):
                return redirect(next_url)
            return redirect("gestion_dashboard")
        error = "Usuario o contraseña incorrectos, o la cuenta no tiene permisos administrativos."

    return render(request, "gestion/login.html", {"error": error, "next": next_url})


def gestion_logout(request):
    if request.method == "POST":
        logout(request)
    return redirect("gestion_login")


@staff_required
def gestion_dashboard(request):
    User = get_user_model()
    contexto = {
        "usuarios_total": User.objects.filter(is_staff=False, is_superuser=False).count(),
        "usuarios_activos": User.objects.filter(is_staff=False, is_superuser=False, is_active=True).count(),
        "publicaciones": Publicacion.objects.count(),
        "videos": Video.objects.count(),
        "libros": Libro.objects.count(),
        "comunicaciones_pendientes": Comunicacion.objects.filter(estado=Comunicacion.Estado.PENDIENTE).count(),
        "reuniones": ReunionProgramada.objects.filter(activa=True, fecha_hora__gte=timezone.now()).count(),
    }
    return render(request, "gestion/dashboard.html", contexto)


@staff_required
def gestion_usuarios(request):
    User = get_user_model()
    consulta = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()
    usuarios = User.objects.filter(is_staff=False, is_superuser=False).select_related("perfil_miembro").order_by("last_name", "first_name", "username")
    if consulta:
        from django.db.models import Q
        usuarios = usuarios.filter(
            Q(username__icontains=consulta) |
            Q(first_name__icontains=consulta) |
            Q(last_name__icontains=consulta) |
            Q(email__icontains=consulta)
        )
    if estado == "activos":
        usuarios = usuarios.filter(is_active=True)
    elif estado == "inactivos":
        usuarios = usuarios.filter(is_active=False)
    total = usuarios.count()
    lista_usuarios = list(usuarios[:250])
    for miembro in lista_usuarios:
        PerfilMiembro.objects.get_or_create(usuario=miembro)
    return render(request, "gestion/usuarios.html", {
        "usuarios": lista_usuarios,
        "consulta": consulta,
        "estado": estado,
        "total": total,
    })


@staff_required
def gestion_usuario_nuevo(request):
    form = MiembroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        password_temporal = secrets.token_urlsafe(12)
        usuario = form.save(password_temporal=password_temporal)
        try:
            enviar_credenciales_temporales(usuario, password_temporal)
        except Exception:
            logger.exception(
                "No se pudieron enviar las credenciales iniciales al usuario %s (ID %s).",
                usuario.username,
                usuario.pk,
            )
            # La cuenta ya existe. Conservamos una alternativa de entrega solo si falló el correo.
            request.session["credencial_temporal_gestion"] = {
                "usuario": usuario.username,
                "password": password_temporal,
                "expires_at": timezone.now().timestamp() + 300,
            }
            messages.error(
                request,
                f"El usuario {usuario.username} fue creado, pero no se pudo enviar el correo a "
                f"{usuario.email}. Revisa la configuración o conexión de correo y entrega la clave "
                "temporal por un canal privado.",
            )
            return redirect("gestion_usuario_credencial")

        messages.success(
            request,
            f"Se creó el usuario {usuario.username} y se enviaron sus credenciales temporales a {usuario.email}.",
        )
        return redirect("gestion_usuarios")
    return render(request, "gestion/usuario_form.html", {"form": form, "titulo": "Crear usuario", "usuario": None})


@staff_required
def gestion_usuario_credencial(request):
    credencial = request.session.pop("credencial_temporal_gestion", None)
    if not credencial or timezone.now().timestamp() > credencial.get("expires_at", 0):
        return redirect("gestion_usuarios")
    credencial.pop("expires_at", None)
    response = render(request, "gestion/usuario_credencial.html", credencial)
    response["Cache-Control"] = "no-store, no-cache, max-age=0, must-revalidate"
    response["Pragma"] = "no-cache"
    return response


@staff_required
def gestion_usuario_reiniciar_clave(request, usuario_id):
    if request.method != "POST":
        return redirect("gestion_usuarios")
    User = get_user_model()
    usuario = get_object_or_404(User, pk=usuario_id, is_staff=False, is_superuser=False)
    password_temporal = secrets.token_urlsafe(12)
    usuario.set_password(password_temporal)
    usuario.save(update_fields=["password"])
    perfil, _ = PerfilMiembro.objects.get_or_create(usuario=usuario)
    perfil.debe_cambiar_password = True
    perfil.save(update_fields=["debe_cambiar_password", "actualizado_en"])
    try:
        enviar_credenciales_temporales(usuario, password_temporal)
    except Exception:
        logger.exception(
            "No se pudieron enviar las credenciales restablecidas al usuario %s (ID %s).",
            usuario.username,
            usuario.pk,
        )
        request.session["credencial_temporal_gestion"] = {
            "usuario": usuario.username,
            "password": password_temporal,
            "expires_at": timezone.now().timestamp() + 300,
        }
        messages.error(
            request,
            f"La clave temporal se generó, pero no se pudo enviar a {usuario.email}. "
            "Revisa el correo y entrega la clave por un canal privado.",
        )
        return redirect("gestion_usuario_credencial")

    messages.success(
        request,
        f"Se envió una nueva clave temporal al correo {usuario.email}. El miembro deberá cambiarla al ingresar.",
    )
    return redirect("gestion_usuario_editar", usuario_id=usuario.pk)


@staff_required
def gestion_usuario_editar(request, usuario_id):
    User = get_user_model()
    usuario = get_object_or_404(User, pk=usuario_id, is_staff=False, is_superuser=False)
    form = MiembroForm(request.POST or None, usuario=usuario)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        messages.success(request, f"Se actualizaron los datos de {usuario.username}.")
        return redirect("gestion_usuarios")
    return render(request, "gestion/usuario_form.html", {"form": form, "titulo": f"Editar {usuario.username}", "usuario": usuario})


@staff_required
def gestion_usuario_estado(request, usuario_id):
    if request.method != "POST":
        return redirect("gestion_usuarios")
    User = get_user_model()
    usuario = get_object_or_404(User, pk=usuario_id, is_staff=False, is_superuser=False)
    if usuario.pk == request.user.pk:
        messages.error(request, "No puedes inactivar tu propia cuenta desde esta pantalla.")
    else:
        usuario.is_active = not usuario.is_active
        usuario.save(update_fields=["is_active"])
        estado = "activado" if usuario.is_active else "inactivado"
        messages.success(request, f"El acceso de {usuario.username} fue {estado}.")
    return redirect("gestion_usuarios")


@staff_required
def gestion_blog(request):
    consulta = request.GET.get("q", "").strip()
    publicaciones = Publicacion.objects.all()
    if consulta:
        from django.db.models import Q
        publicaciones = publicaciones.filter(Q(titulo__icontains=consulta) | Q(resumen__icontains=consulta) | Q(autor__icontains=consulta))
    return render(request, "gestion/blog.html", {
        "publicaciones": publicaciones[:100],
        "consulta": consulta,
        "total": Publicacion.objects.count(),
        "publicadas": Publicacion.objects.filter(publicado=True).count(),
        "borradores": Publicacion.objects.filter(publicado=False).count(),
    })


@staff_required
def gestion_blog_nuevo(request):
    form = PublicacionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        publicacion = form.save(commit=False)
        if publicacion.publicado and (not publicacion.fecha_publicacion or publicacion.fecha_publicacion > timezone.now()):
            publicacion.fecha_publicacion = timezone.now()
        publicacion.save()
        messages.success(request, f"Se guardó la publicación «{publicacion.titulo}».")
        return redirect("gestion_blog")
    return render(request, "gestion/blog_form.html", {"form": form, "titulo": "Nueva publicación", "contenido_editor": sanitize_blog_html(form.instance.contenido)})


@staff_required
def gestion_blog_editar(request, publicacion_id):
    publicacion = get_object_or_404(Publicacion, pk=publicacion_id)
    form = PublicacionForm(request.POST or None, request.FILES or None, instance=publicacion)
    if request.method == "POST" and form.is_valid():
        publicacion = form.save(commit=False)
        if publicacion.publicado and (not publicacion.fecha_publicacion or publicacion.fecha_publicacion > timezone.now()):
            publicacion.fecha_publicacion = timezone.now()
        publicacion.save()
        messages.success(request, f"Se actualizó «{publicacion.titulo}».")
        return redirect("gestion_blog")
    return render(request, "gestion/blog_form.html", {"form": form, "titulo": f"Editar: {publicacion.titulo}", "contenido_editor": sanitize_blog_html(form.instance.contenido)})


@staff_required
def gestion_blog_eliminar(request, publicacion_id):
    if request.method == "POST":
        publicacion = get_object_or_404(Publicacion, pk=publicacion_id)
        titulo = publicacion.titulo
        if publicacion.imagen:
            publicacion.imagen.delete(save=False)
        publicacion.delete()
        messages.success(request, f"Se eliminó la publicación «{titulo}».")
    return redirect("gestion_blog")


@staff_required
def gestion_videos(request):
    consulta = request.GET.get("q", "").strip()
    categoria = request.GET.get("categoria", "").strip()
    videos = Video.objects.all()
    if consulta:
        videos = videos.filter(titulo__icontains=consulta)
    if categoria in dict(Video.CATEGORIAS):
        videos = videos.filter(categoria=categoria)
    return render(request, "gestion/videos.html", {
        "videos": videos[:200],
        "consulta": consulta,
        "categoria": categoria,
        "categorias": Video.CATEGORIAS,
    })


@staff_required
def gestion_video_nuevo(request):
    form = VideoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        video = form.save()
        messages.success(request, f"Se guardó el video «{video.titulo}».")
        return redirect("gestion_videos")
    return render(request, "gestion/video_form.html", {"form": form, "titulo": "Agregar video"})


@staff_required
def gestion_video_editar(request, video_id):
    video = get_object_or_404(Video, pk=video_id)
    form = VideoForm(request.POST or None, instance=video)
    if request.method == "POST" and form.is_valid():
        video = form.save()
        messages.success(request, f"Se actualizó el video «{video.titulo}».")
        return redirect("gestion_videos")
    return render(request, "gestion/video_form.html", {"form": form, "titulo": f"Editar: {video.titulo}"})


@staff_required
def gestion_video_eliminar(request, video_id):
    if request.method == "POST":
        video = get_object_or_404(Video, pk=video_id)
        titulo = video.titulo
        video.delete()
        messages.success(request, f"Se eliminó el video «{titulo}».")
    return redirect("gestion_videos")


def _directorio_libros():
    return Path(settings.LIBROS_PRIVADOS_DIR).expanduser().resolve()


@staff_required
def gestion_libros(request):
    consulta = request.GET.get("q", "").strip()
    libros = Libro.objects.all()
    if consulta:
        from django.db.models import Q
        libros = libros.filter(Q(titulo__icontains=consulta) | Q(autor__icontains=consulta))
    return render(request, "gestion/libros.html", {"libros": libros[:200], "consulta": consulta})


@staff_required
def gestion_libro_nuevo(request):
    form = LibroForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        archivo = form.cleaned_data.get("archivo")
        if not archivo:
            form.add_error("archivo", "Selecciona el archivo PDF del libro.")
        else:
            root = _directorio_libros()
            root.mkdir(parents=True, exist_ok=True)
            key = f"{uuid4().hex}.pdf"
            destino = (root / key).resolve()
            if destino.parent != root:
                raise Http404
            with destino.open("wb") as salida:
                for chunk in archivo.chunks():
                    salida.write(chunk)
            Libro.objects.create(
                titulo=form.cleaned_data["titulo"],
                autor=form.cleaned_data["autor"],
                descripcion=form.cleaned_data["descripcion"],
                orden=form.cleaned_data["orden"],
                activo=form.cleaned_data["activo"],
                notificar_suscriptores=(
                    bool(form.cleaned_data.get("notificar_miembros"))
                    and bool(form.cleaned_data["activo"])
                ),
                archivo_key=key,
                nombre_archivo=Path(archivo.name).name[:255],
                cargado_por=request.user,
            )
            if form.cleaned_data.get("notificar_miembros") and not form.cleaned_data["activo"]:
                messages.warning(request, "El libro se guardó, pero no se notificará porque está oculto para los miembros.")
            elif form.cleaned_data.get("notificar_miembros"):
                messages.success(request, "El libro se cargó. El aviso por correo quedó en cola para los miembros suscritos a novedades.")
            else:
                messages.success(request, "El libro se cargó en la biblioteca privada.")
            return redirect("gestion_libros")
    return render(request, "gestion/libro_form.html", {"form": form, "titulo": "Cargar libro"})


@staff_required
def gestion_libro_editar(request, libro_id):
    libro = get_object_or_404(Libro, pk=libro_id)
    form = LibroForm(request.POST or None, request.FILES or None, initial={
        "titulo": libro.titulo,
        "autor": libro.autor,
        "descripcion": libro.descripcion,
        "orden": libro.orden,
        "activo": libro.activo,
    })
    if request.method == "POST" and form.is_valid():
        libro.titulo = form.cleaned_data["titulo"]
        libro.autor = form.cleaned_data["autor"]
        libro.descripcion = form.cleaned_data["descripcion"]
        libro.orden = form.cleaned_data["orden"]
        libro.activo = form.cleaned_data["activo"]
        archivo = form.cleaned_data.get("archivo")
        if archivo:
            root = _directorio_libros()
            root.mkdir(parents=True, exist_ok=True)
            old_path = (root / libro.archivo_key).resolve()
            key = f"{uuid4().hex}.pdf"
            destino = (root / key).resolve()
            with destino.open("wb") as salida:
                for chunk in archivo.chunks():
                    salida.write(chunk)
            libro.archivo_key = key
            libro.nombre_archivo = Path(archivo.name).name[:255]
            if old_path.parent == root and old_path.exists():
                old_path.unlink()
        libro.save()
        messages.success(request, f"Se actualizó «{libro.titulo}».")
        return redirect("gestion_libros")
    return render(request, "gestion/libro_form.html", {"form": form, "titulo": f"Editar: {libro.titulo}", "libro": libro})


@staff_required
def gestion_libro_eliminar(request, libro_id):
    if request.method == "POST":
        libro = get_object_or_404(Libro, pk=libro_id)
        root = _directorio_libros()
        ruta = (root / libro.archivo_key).resolve()
        if ruta.parent == root and ruta.exists():
            ruta.unlink()
        titulo = libro.titulo
        libro.delete()
        messages.success(request, f"Se eliminó «{titulo}» de la biblioteca.")
    return redirect("gestion_libros")


def _ruta_archivo_libro(libro):
    """Resuelve el PDF privado sin permitir rutas fuera de la biblioteca."""
    root = _directorio_libros()
    key = str(libro.archivo_key or "")
    if Path(key).name != key or Path(key).suffix.lower() != ".pdf":
        raise Http404
    ruta = (root / key).resolve()
    if ruta.parent != root or not ruta.is_file():
        raise Http404
    return ruta


def _abrir_pdf_para_lectura(ruta):
    """Abre un PDF con PyMuPDF; el archivo original nunca se envía al navegador."""
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError(
            "El lector de libros requiere PyMuPDF. Instálalo en el entorno del proyecto."
        ) from exc

    try:
        documento = pymupdf.open(str(ruta))
        if not documento.is_pdf or documento.needs_pass or documento.page_count < 1:
            documento.close()
            raise Http404
        return pymupdf, documento
    except Http404:
        raise
    except Exception as exc:
        raise Http404 from exc


@login_required
def biblioteca(request):
    libros = Libro.objects.filter(activo=True)
    return render(request, "biblioteca.html", {"libros": libros})


@login_required
def biblioteca_archivo(request, libro_id):
    """Abre el lector web; no entrega el PDF ni una URL de descarga."""
    libro = get_object_or_404(Libro, pk=libro_id, activo=True)
    ruta = _ruta_archivo_libro(libro)
    try:
        pymupdf, documento = _abrir_pdf_para_lectura(ruta)
    except RuntimeError as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")
    paginas_total = documento.page_count
    documento.close()
    return render(request, "biblioteca_lector.html", {
        "libro": libro,
        "paginas_total": paginas_total,
    })


@login_required
def biblioteca_pagina(request, libro_id, pagina):
    """Entrega únicamente una imagen rasterizada de una página del libro."""
    libro = get_object_or_404(Libro, pk=libro_id, activo=True)
    ruta = _ruta_archivo_libro(libro)
    try:
        pymupdf, documento = _abrir_pdf_para_lectura(ruta)
    except RuntimeError as exc:
        return HttpResponse(str(exc), status=503, content_type="text/plain; charset=utf-8")

    try:
        if pagina < 1 or pagina > documento.page_count:
            raise Http404
        es_portada = request.GET.get("miniatura") == "1"
        escala = 0.48 if es_portada else 1.45
        hoja = documento.load_page(pagina - 1)
        pixmap = hoja.get_pixmap(
            matrix=pymupdf.Matrix(escala, escala),
            colorspace=pymupdf.csRGB,
            alpha=False,
            annots=False,
        )
        imagen = pixmap.tobytes("jpeg", jpg_quality=86 if es_portada else 90)
    except Http404:
        raise
    except Exception as exc:
        raise Http404 from exc
    finally:
        documento.close()

    respuesta = HttpResponse(imagen, content_type="image/jpeg")
    respuesta["Content-Length"] = str(len(imagen))
    respuesta["Cache-Control"] = "private, no-store, no-cache, max-age=0, must-revalidate"
    respuesta["Pragma"] = "no-cache"
    respuesta["Expires"] = "0"
    respuesta["X-Content-Type-Options"] = "nosniff"
    respuesta["Content-Disposition"] = "inline"
    return respuesta


@staff_required
def gestion_reuniones(request):
    reuniones = ReunionProgramada.objects.all()
    return render(request, "gestion/reuniones.html", {"reuniones": reuniones})


@staff_required
def gestion_reunion_nueva(request):
    form = ReunionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        reunion = form.save(commit=False)
        reunion.creada_por = request.user
        reunion.save()
        messages.success(request, f"Se creó la reunión «{reunion.nombre}».")
        return redirect("gestion_reuniones")
    return render(request, "gestion/reunion_form.html", {"form": form, "titulo": "Programar reunión"})


@staff_required
def gestion_reunion_editar(request, reunion_id):
    reunion = get_object_or_404(ReunionProgramada, pk=reunion_id)
    form = ReunionForm(request.POST or None, instance=reunion)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Se actualizó la reunión «{reunion.nombre}».")
        return redirect("gestion_reuniones")
    return render(request, "gestion/reunion_form.html", {"form": form, "titulo": f"Editar: {reunion.nombre}"})


@staff_required
def gestion_reunion_eliminar(request, reunion_id):
    if request.method == "POST":
        reunion = get_object_or_404(ReunionProgramada, pk=reunion_id)
        reunion.delete()
        messages.success(request, "La reunión fue eliminada.")
    return redirect("gestion_reuniones")


@staff_required
def gestion_plantillas(request):
    plantillas = PlantillaCorreo.objects.all()
    return render(request, "gestion/plantillas.html", {"plantillas": plantillas})


@staff_required
def gestion_plantilla_editar(request, plantilla_id):
    plantilla = get_object_or_404(PlantillaCorreo, pk=plantilla_id)
    form = PlantillaCorreoForm(request.POST or None, instance=plantilla)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Se actualizó la plantilla «{plantilla.nombre}».")
        return redirect("gestion_plantillas")
    return render(request, "gestion/plantilla_form.html", {"form": form, "titulo": f"Editar: {plantilla.nombre}", "plantilla": plantilla})


@staff_required
def gestion_comunicaciones(request):
    form = ComunicacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not form.cleaned_data["destinatarios_todos"] and not form.cleaned_data["destinatarios"].exists():
            form.add_error("destinatarios", "Selecciona al menos un usuario o marca el envío a todos.")
        else:
            comunicacion = form.save(commit=False)
            comunicacion.estado = Comunicacion.Estado.PENDIENTE
            comunicacion.creada_por = request.user
            comunicacion.save()
            form.save_m2m()
            messages.success(request, "La comunicación quedó en cola. El worker la enviará.")
            return redirect("gestion_comunicaciones")
    return render(request, "gestion/comunicaciones.html", {
        "form": form,
        "comunicaciones": Comunicacion.objects.select_related("creada_por")[:100],
        "activos": get_user_model().objects.filter(is_active=True, is_staff=False, is_superuser=False).count(),
        "plantillas": PlantillaCorreo.objects.filter(
            activa=True,
            tipo__in=[
                PlantillaCorreo.Tipo.INFORMATIVO,
                PlantillaCorreo.Tipo.PROMOCION,
            ],
        ),
    })
