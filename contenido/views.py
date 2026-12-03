from urllib.parse import urlparse, parse_qs
import re

from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from .models import Publicacion, Video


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
    return render(request, "miembros/cefe.html")


@login_required
def estudio_pasos(request):
    return render(request, "miembros/estudio_pasos.html")


def contactos(request):
    return render(request, "contactos.html")
