from urllib.parse import urlparse, parse_qs
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import re
import unicodedata

from django.contrib.auth import login
from django.db import connection
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import get_object_or_404, redirect, render
from django.http import HttpResponse
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Publicacion, Video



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
    patron = re.compile(r"pensamiento\\s+para\\s+hoy\\s*:", re.IGNORECASE)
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
        atribucion = re.match(r"^(?:[-—–]\\s*)?(.+?)\\s*$", primera)
        if atribucion and len(primera) <= 100 and (
            len(lineas) == 1
            or primera.startswith(("-", "—", "–"))
            or not primera.endswith((".", "!", "?", ";"))
        ):
            autor = atribucion.group(1).strip(" —–-")
            tema_final = "\\n".join(lineas[1:]).strip()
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


def videos(request):
    videos_publicados = list(Video.objects.filter(publicado=True))
    for video in videos_publicados:
        video.embed_url = _video_embed(video.url)
    return render(request, "videos.html", {"videos": videos_publicados, "categorias": Video.CATEGORIAS})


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
            login(request, form.get_user())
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
    return render(request, "miembros/estudio_pasos.html")


def contactos(request):
    return render(request, "contactos.html")
