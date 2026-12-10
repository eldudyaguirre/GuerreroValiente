from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from contenido import views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("zoom/webhook/", views.zoom_webhook, name="zoom_webhook"),
    path("api/zoom/rooms/<slug:slug>/config/", views.zoom_room_config, name="zoom_room_config"),
    path("cuenta/ingresar/", views.login_miembro, name="login"),
    path("cuenta/cerrar-sesion/", auth_views.LogoutView.as_view(next_page="login"), name="logout"),
    path("", views.inicio, name="inicio"),
    path("acerca/", views.acerca, name="acerca"),
    path("blog/", views.blog, name="blog"),
    path("blog/<slug:slug>/", views.detalle_publicacion, name="detalle_publicacion"),
    path("recursos/", views.recursos, name="recursos"),
    path("videos/", views.videos, name="videos"),
    path("videos/31-dias/archivo/<str:nombre>/", views.video_31_dias_archivo, name="video_31_dias_archivo"),
    path("literatura/", views.literatura, name="literatura"),
    path("apoyoprof/", views.apoyoprof, name="apoyoprof"),
    path("naranon/", views.naranon, name="naranon"),
    path("miembros/cefe/", views.cefe, name="cefe"),
    path("miembros/estudio-pasos/", views.estudio_pasos, name="estudio_pasos"),
    path("contactos/", views.contactos, name="contactos"),
]
