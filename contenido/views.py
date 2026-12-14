from urllib.parse import urlparse, parse_qs, quote
from pathlib import Path
import mimetypes
import base64
import hashlib
import hmac
import json
import os
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
import unicodedata

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.db import connection
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.shortcuts import get_object_or_404, redirect, render
from django.http import FileResponse, HttpResponse, JsonResponse, StreamingHttpResponse
from django.http import Http404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt

from .models import PerfilMiembro, Publicacion, Video, ZoomMeeting, ZoomRoom



MESES_CEFE = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
NOMBRES_MESES_CEFE = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril",
    5: "Mayo", 6: "Junio", 7: "Julio", 8: "Agosto",
    9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}


def _normalizar_texto_cefe(valor):
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).strip().casefold()


def _clave_fecha_cefe(valor):
    coincidencia = re.fullmatch(r"\s*([A-Za-zÁÉÍÓÚáéíóúÑñ]+)\s+(\d{1,2})\s*", str(valor or ""))
    if not coincidencia:
        return None
    mes = MESES_CEFE.get(_normalizar_texto_cefe(coincidencia.group(1)))
    dia = int(coincidencia.group(2))
    if not mes or dia < 1 or dia > 31:
        return None
    return mes, dia


def _separar_pensamiento_cefe(tema):
    """Separa la enseñanza, el texto del pensamiento, la cita y su autor."""
    texto = str(tema or "")
    patron = re.compile(r"pensamiento\s+para\s+hoy\s*:", re.IGNORECASE)
    marcador = patron.search(texto)
    if not marcador:
        return {
            "tema_intro": texto.strip(),
            "pensamiento_contenido": "",
            "pensamiento_texto": "",
            "pensamiento_autor": "",
            "tema_final": "",
            "tiene_pensamiento": False,
        }

    intro = texto[:marcador.start()].strip()
    contenido = texto[marcador.end():].strip()
    cita_patron = re.compile(r'[“"]([^”"]+)[”"]|«([^»]+)»|‘([^’]+)’')
    cita = cita_patron.search(contenido)
    if not cita:
        return {
            "tema_intro": intro,
            "pensamiento_contenido": contenido,
            "pensamiento_texto": "",
            "pensamiento_autor": "",
            "tema_final": "",
            "tiene_pensamiento": True,
        }

    pensamiento_contenido = contenido[:cita.start()].strip()
    pensamiento = next((grupo for grupo in cita.groups() if grupo is not None), "").strip()
    despues_cita = contenido[cita.end():].strip()
    lineas = [linea.strip() for linea in despues_cita.splitlines() if linea.strip()]
    autor = ""
    tema_final = ""

    if lineas:
        primera = lineas[0]
        atribucion = re.match(r"^(?:[-—–]\s*)?(.+?)\s*$", primera)
        if atribucion and len(primera) <= 100 and (
            len(lineas) == 1
            or primera.startswith(("-", "—", "–"))
            or not primera.endswith((".", "!", "?", ";"))
        ):
            autor = atribucion.group(1).strip(" —–-")
            tema_final = "\n".join(lineas[1:]).strip()
        else:
            tema_final = despues_cita

    return {
        "tema_intro": intro,
        "pensamiento_contenido": pensamiento_contenido,
        "pensamiento_texto": pensamiento,
        "pensamiento_autor": autor,
        "tema_final": tema_final,
        "tiene_pensamiento": True,
    }


def _lectura_cefe_del_dia(fecha_seleccionada):
    with connection.cursor() as cursor:
        cursor.execute('SELECT "Fecha", "Titulo", "Tema" FROM public.cefe')
        registros = cursor.fetchall()

    lecturas = {}
    for fecha_texto, titulo, tema in registros:
        clave = _clave_fecha_cefe(fecha_texto)
        if clave:
            pensamiento = _separar_pensamiento_cefe(tema)
            lecturas[clave] = {
                "fecha": str(fecha_texto),
                "titulo": titulo,
                "tema": tema,
                **pensamiento,
            }

    clave_actual = (fecha_seleccionada.month, fecha_seleccionada.day)
    lectura = lecturas.get(clave_actual)

    fecha_anterior = fecha_seleccionada - timedelta(days=1)
    fecha_siguiente = fecha_seleccionada + timedelta(days=1)

    return {
        "lectura_dia": lectura,
        "fecha_lectura": fecha_seleccionada,
        "fecha_anterior": fecha_anterior.isoformat(),
        "fecha_siguiente": fecha_siguiente.isoformat(),
        "lectura_fecha_texto": f"{NOMBRES_MESES_CEFE[fecha_seleccionada.month]} {fecha_seleccionada.day}",
        "total_lecturas_cefe": len(lecturas),
    }


def _video_embed(url):
    """Normaliza enlaces de YouTube y OK.ru para reproducción integrada."""
    if not url:
        return ""

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    video_id = ""

    if host == "ok.ru" or host.endswith(".ok.ru"):
        match = re.match(r"^/(?:videoembed|video)/(\d+)", parsed.path)
        if match:
            video_id = match.group(1)
            return f"https://ok.ru/videoembed/{video_id}"
        return ""

    if host in {"youtu.be", "www.youtu.be"}:
        video_id = parsed.path.strip("/").split("/")[0]
    elif host == "youtube.com" or host.endswith(".youtube.com") or host == "youtube-nocookie.com" or host.endswith(".youtube-nocookie.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        else:
            match = re.match(r"^/(?:embed|shorts|live)/([^/?]+)", parsed.path)
            if match:
                video_id = match.group(1)

    if re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id or ""):
        return f"https://www.youtube.com/embed/{video_id}"

    return ""


def inicio(request):
    publicaciones = Publicacion.objects.filter(publicado=True)[:3]
    videos = list(Video.objects.filter(publicado=True)[:6])

    for video in videos:
        video.embed_url = _video_embed(video.url)

    return render(request, "index.html", {
        "publicaciones": publicaciones,
        "videos": videos,
    })


def media_publica(request, path):
    """Entrega imágenes públicas del blog desde MEDIA_ROOT.

    También permite leer imágenes antiguas guardadas en BASE_DIR/blog cuando
    MEDIA_ROOT todavía no estaba configurado.
    """
    ruta_relativa = Path(path)
    extensiones_permitidas = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

    if (
        ruta_relativa.is_absolute()
        or not ruta_relativa.parts
        or ruta_relativa.parts[0].lower() != "blog"
        or ".." in ruta_relativa.parts
        or ruta_relativa.suffix.lower() not in extensiones_permitidas
    ):
        raise Http404

    raiz_media = Path(settings.MEDIA_ROOT).expanduser().resolve()
    raiz_legacy = Path(settings.BASE_DIR).resolve()
    candidatos = [
        (raiz_media / ruta_relativa).resolve(),
        (raiz_legacy / ruta_relativa).resolve(),
    ]

    archivo = None
    for candidato, raiz in zip(candidatos, (raiz_media, raiz_legacy)):
        try:
            candidato.relative_to(raiz)
        except ValueError:
            continue
        if candidato.is_file():
            archivo = candidato
            break

    if archivo is None:
        raise Http404

    tipo_contenido = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
    respuesta = FileResponse(archivo.open("rb"), content_type=tipo_contenido)
    respuesta["Content-Disposition"] = f'inline; filename="{archivo.name}"'
    respuesta["Cache-Control"] = "public, max-age=86400"
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta


def detalle_publicacion(request, slug):
    publicacion = get_object_or_404(
        Publicacion,
        slug=slug,
        publicado=True,
    )
    recientes = (
        Publicacion.objects.filter(publicado=True)
        .exclude(pk=publicacion.pk)[:3]
    )

    return render(request, "publicacion.html", {
        "publicacion": publicacion,
        "publicaciones_recientes": recientes,
    })


def acerca(request):
    return render(request, "acerca.html")


def blog(request):
    publicaciones = Publicacion.objects.filter(publicado=True)
    return render(request, "blog.html", {
        "publicaciones": publicaciones,
    })


def recursos(request):
    return render(request, "recursos.html")


EXTENSIONES_VIDEO_31_DIAS = {".mp4", ".m4v", ".webm", ".ogg", ".ogv", ".mov"}


def _directorio_videos_31_dias():
    """Carpeta privada del servidor, fuera de static/ y media/."""
    return Path(settings.NARANON_31_DIAS_DIR).expanduser().resolve()


def _listar_videos_31_dias():
    directorio = _directorio_videos_31_dias()
    try:
        archivos = [
            archivo for archivo in directorio.iterdir()
            if archivo.is_file() and archivo.suffix.lower() in EXTENSIONES_VIDEO_31_DIAS
        ]
    except OSError:
        return []

    def clave_orden(archivo):
        coincidencia = re.match(r"^\s*(?:d[ií]a[\s._-]*)?(\d{1,2})", archivo.stem, re.IGNORECASE)
        if coincidencia:
            return (0, int(coincidencia.group(1)), archivo.name.casefold())
        return (1, archivo.name.casefold(), archivo.name.casefold())

    archivos.sort(key=clave_orden)
    archivos = archivos[:31]
    videos = []
    for indice, archivo in enumerate(archivos, start=1):
        coincidencia = re.match(r"^\s*(?:d[ií]a[\s._-]*)?(\d{1,2})[\s._-]*", archivo.stem, re.IGNORECASE)
        dia = int(coincidencia.group(1)) if coincidencia else indice
        titulo = re.sub(
            r"^\s*(?:d[ií]a[\s._-]*)?\d{1,2}[\s._-]*",
            "",
            archivo.stem,
            flags=re.IGNORECASE,
        ).strip(" -_.")
        # Evita repetir "Día N" cuando el nombre del archivo ya contiene ese mismo título.
        if re.fullmatch(rf"d[ií]a\s*0?{dia}", titulo, re.IGNORECASE):
            titulo = ""
        videos.append({
            "dia": dia,
            "titulo": titulo,
            "url": reverse("video_31_dias_archivo", kwargs={"nombre": archivo.name}),
        })
    return videos


def videos(request):
    videos_publicados = list(Video.objects.filter(publicado=True))
    for video in videos_publicados:
        video.embed_url = _video_embed(video.url)

    videos_31_dias = _listar_videos_31_dias() if request.user.is_authenticated else []
    return render(request, "videos.html", {
        "videos": videos_publicados,
        "videos_31_dias": videos_31_dias,
        "categorias": Video.CATEGORIAS,
    })


@login_required
def video_31_dias_archivo(request, nombre):
    """Entrega un video desde la carpeta privada solo a miembros autenticados."""
    if request.method not in {"GET", "HEAD"}:
        return HttpResponse(status=405)

    if Path(nombre).name != nombre:
        raise Http404

    extension = Path(nombre).suffix.lower()
    if extension not in EXTENSIONES_VIDEO_31_DIAS:
        raise Http404

    directorio = _directorio_videos_31_dias()
    ruta = (directorio / nombre).resolve()
    if ruta.parent != directorio or not ruta.is_file():
        raise Http404

    tamano = ruta.stat().st_size
    if tamano <= 0:
        raise Http404
    inicio = 0
    fin = max(tamano - 1, 0)
    estado = 200

    rango = request.headers.get("Range", "")
    if rango:
        coincidencia = re.fullmatch(r"bytes=(\d*)-(\d*)", rango.strip())
        if not coincidencia or (not coincidencia.group(1) and not coincidencia.group(2)) or tamano == 0:
            return HttpResponse(
                status=416,
                headers={"Content-Range": f"bytes */{tamano}", "Accept-Ranges": "bytes"},
            )

        primero, ultimo = coincidencia.groups()
        if primero:
            inicio = int(primero)
            fin = int(ultimo) if ultimo else tamano - 1
        else:
            sufijo = int(ultimo)
            if sufijo <= 0:
                return HttpResponse(status=416, headers={"Content-Range": f"bytes */{tamano}"})
            inicio = max(tamano - sufijo, 0)
            fin = tamano - 1

        if inicio >= tamano or fin < inicio:
            return HttpResponse(
                status=416,
                headers={"Content-Range": f"bytes */{tamano}", "Accept-Ranges": "bytes"},
            )
        fin = min(fin, tamano - 1)
        estado = 206

    longitud = max(fin - inicio + 1, 0)
    content_type = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"

    def transmitir():
        with ruta.open("rb") as archivo:
            archivo.seek(inicio)
            restante = longitud
            while restante > 0:
                bloque = archivo.read(min(1024 * 1024, restante))
                if not bloque:
                    break
                restante -= len(bloque)
                yield bloque

    contenido = [] if request.method == "HEAD" else transmitir()
    respuesta = StreamingHttpResponse(contenido, status=estado, content_type=content_type)
    respuesta["Content-Length"] = str(longitud)
    respuesta["Accept-Ranges"] = "bytes"
    respuesta["Content-Disposition"] = f"inline; filename*=UTF-8''{quote(ruta.name)}"
    respuesta["Cache-Control"] = "private, no-store"
    respuesta["X-Content-Type-Options"] = "nosniff"
    if estado == 206:
        respuesta["Content-Range"] = f"bytes {inicio}-{fin}/{tamano}"
    return respuesta


def literatura(request):
    return render(request, "literatura.html")


def apoyoprof(request):
    return render(request, "apoyoprof.html")


def naranon(request):
    return render(request, "naranon.html")


def login_miembro(request):
    next_url = request.POST.get("next") or request.GET.get("next", "")

    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            usuario = form.get_user()
            login(request, usuario)
            if not (usuario.is_staff or usuario.is_superuser):
                perfil, _ = PerfilMiembro.objects.get_or_create(usuario=usuario)
                if perfil.debe_cambiar_password:
                    return redirect("cambiar_clave")
            if next_url and url_has_allowed_host_and_scheme(
                next_url,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(next_url)
            return redirect("naranon")

        return render(request, "naranon.html", {
            "login_modal_open": True,
            "login_next": next_url,
            "login_error": True,
        })

    if next_url:
        return render(request, "naranon.html", {
            "login_modal_open": True,
            "login_next": next_url,
        })
    return redirect("naranon")


@login_required
def cambiar_clave(request):
    if request.user.is_staff or request.user.is_superuser:
        return redirect("gestion_dashboard")
    perfil, _ = PerfilMiembro.objects.get_or_create(usuario=request.user)
    form = PasswordChangeForm(user=request.user, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        perfil.debe_cambiar_password = False
        perfil.save(update_fields=["debe_cambiar_password", "actualizado_en"])
        update_session_auth_hash(request, usuario)
        messages.success(request, "Tu contraseña fue actualizada correctamente.")
        return redirect("naranon")
    return render(request, "cuenta/cambiar_clave.html", {"form": form})


@login_required
def cefe(request):
    hoy_ecuador = datetime.now(ZoneInfo("America/Guayaquil")).date()
    fecha_solicitada = request.GET.get("dia", "")
    try:
        fecha_seleccionada = date.fromisoformat(fecha_solicitada) if fecha_solicitada else hoy_ecuador
    except ValueError:
        fecha_seleccionada = hoy_ecuador

    contexto = _lectura_cefe_del_dia(fecha_seleccionada)
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "miembros/_lectura_diaria.html", contexto)
    return render(request, "miembros/cefe.html", contexto)


@login_required
def estudio_pasos(request):
    hoy_ecuador = datetime.now(ZoneInfo("America/Guayaquil")).date()
    fecha_solicitada = request.GET.get("dia", "")
    try:
        fecha_seleccionada = date.fromisoformat(fecha_solicitada) if fecha_solicitada else hoy_ecuador
    except ValueError:
        fecha_seleccionada = hoy_ecuador

    contexto = _lectura_cefe_del_dia(fecha_seleccionada)
    if request.headers.get("x-requested-with") == "XMLHttpRequest":
        return render(request, "miembros/_lectura_diaria.html", contexto)
    return render(request, "miembros/estudio_pasos.html", contexto)


def contactos(request):
    return render(request, "contactos.html")


def _base64url_json(data):
    contenido = json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(contenido).rstrip(b"=").decode("ascii")


def _generar_zoom_sdk_signature(meeting_number, role=0):
    """Genera en el servidor el JWT requerido por Zoom Meeting SDK Web."""
    client_id = os.getenv("ZOOM_MEETING_SDK_CLIENT_ID", "").strip()
    client_secret = os.getenv("ZOOM_MEETING_SDK_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise RuntimeError("Faltan las credenciales de Zoom Meeting SDK.")

    issued_at = int(time.time()) - 30
    expires_at = issued_at + (2 * 60 * 60)
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "appKey": client_id,
        "mn": str(meeting_number),
        "role": int(role),
        "iat": issued_at,
        "exp": expires_at,
        "tokenExp": expires_at,
    }

    unsigned_token = f"{_base64url_json(header)}.{_base64url_json(payload)}"
    signature = hmac.new(
        client_secret.encode("utf-8"),
        unsigned_token.encode("ascii"),
        hashlib.sha256,
    ).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii")
    return f"{unsigned_token}.{encoded_signature}"


@login_required
def zoom_room_config(request, slug):
    """Entrega a miembros autenticados la configuración mínima para unirse como participantes."""
    if request.method != "GET":
        return JsonResponse({"detail": "Method not allowed"}, status=405)

    sala = get_object_or_404(ZoomRoom, slug=slug, activa=True)
    meeting_number = re.sub(r"[^0-9]", "", sala.meeting_number or "")
    if not meeting_number:
        return JsonResponse(
            {"detail": "La sala todavía no tiene un número de reunión configurado."},
            status=503,
        )

    try:
        signature = _generar_zoom_sdk_signature(meeting_number, role=0)
    except RuntimeError:
        return JsonResponse(
            {"detail": "La integración de Zoom todavía no está configurada en el servidor."},
            status=503,
        )

    nombre_usuario = request.user.get_full_name().strip() or request.user.get_username()
    return JsonResponse({
        "sdkKey": os.getenv("ZOOM_MEETING_SDK_CLIENT_ID", "").strip(),
        "meetingNumber": meeting_number,
        "passWord": sala.passcode,
        "userName": nombre_usuario[:100],
        "signature": signature,
        "role": 0,
    })


@csrf_exempt
def zoom_webhook(request):
    """Recibe y valida las notificaciones de Zoom."""
    if request.method != "POST":
        return JsonResponse({"detail": "Method not allowed"}, status=405)

    secret_token = os.getenv("ZOOM_WEBHOOK_SECRET_TOKEN", "").strip()
    if not secret_token:
        return JsonResponse({"detail": "Webhook secret is not configured"}, status=503)

    try:
        data = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"detail": "Invalid JSON"}, status=400)

    # Zoom comprueba la propiedad del endpoint mediante Challenge Response.
    if data.get("event") == "endpoint.url_validation":
        plain_token = (data.get("payload") or {}).get("plainToken")
        if not plain_token:
            return JsonResponse({"detail": "Missing plainToken"}, status=400)
        encrypted_token = hmac.new(
            secret_token.encode("utf-8"),
            plain_token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return JsonResponse({
            "plainToken": plain_token,
            "encryptedToken": encrypted_token,
        })

    # Verifica la firma de cada evento para aceptar únicamente avisos auténticos.
    request_timestamp = request.headers.get("x-zm-request-timestamp", "")
    received_signature = request.headers.get("x-zm-signature", "")
    try:
        timestamp_value = int(request_timestamp)
    except (TypeError, ValueError):
        return JsonResponse({"detail": "Missing or invalid Zoom timestamp"}, status=401)

    if abs(time.time() - timestamp_value) > 300:
        return JsonResponse({"detail": "Expired webhook request"}, status=401)

    message = f"v0:{request_timestamp}:".encode("utf-8") + request.body
    expected_signature = "v0=" + hmac.new(
        secret_token.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected_signature, received_signature):
        return JsonResponse({"detail": "Invalid Zoom signature"}, status=401)

    event_type = data.get("event")
    if event_type not in {"meeting.started", "meeting.ended"}:
        return JsonResponse({"received": True, "ignored": True})

    meeting_data = ((data.get("payload") or {}).get("object") or {})
    meeting_id = str(meeting_data.get("id") or "")
    meeting_uuid = str(meeting_data.get("uuid") or "")
    if not meeting_id:
        return JsonResponse({"detail": "Meeting ID missing"}, status=400)

    try:
        event_timestamp = int(data.get("event_ts") or 0)
    except (TypeError, ValueError):
        event_timestamp = 0

    # El UUID identifica una ocurrencia concreta de una reunión recurrente.
    if meeting_uuid:
        meeting = ZoomMeeting.objects.filter(meeting_uuid=meeting_uuid).first()
    else:
        meeting = ZoomMeeting.objects.filter(meeting_id=meeting_id).order_by("-updated_at").first()

    if meeting is None:
        meeting = ZoomMeeting(meeting_id=meeting_id, meeting_uuid=meeting_uuid)

    # Evita que un reintento antiguo de Zoom sobrescriba un evento más reciente.
    if event_timestamp and event_timestamp < meeting.last_event_ts:
        return JsonResponse({"received": True, "ignored": True})

    meeting.meeting_id = meeting_id
    meeting.meeting_uuid = meeting_uuid or meeting.meeting_uuid
    meeting.topic = str(meeting_data.get("topic") or meeting.topic or "")[:255]

    if event_type == "meeting.started":
        meeting.status = ZoomMeeting.ESTADO_EN_VIVO
        start_value = meeting_data.get("start_time")
        parsed_start = parse_datetime(start_value) if start_value else None
        meeting.started_at = parsed_start or timezone.now()
        meeting.ended_at = None
    else:
        meeting.status = ZoomMeeting.ESTADO_FINALIZADA
        meeting.ended_at = timezone.now()

    meeting.last_event_ts = max(event_timestamp, meeting.last_event_ts)
    meeting.save()
    return JsonResponse({"received": True})
