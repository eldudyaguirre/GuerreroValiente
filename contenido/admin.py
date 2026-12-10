from django.contrib import admin
from .models import Publicacion, Video, ZoomMeeting, ZoomRoom


@admin.register(Publicacion)
class PublicacionAdmin(admin.ModelAdmin):
    list_display = (
        "titulo",
        "categoria",
        "publicado",
        "fecha_publicacion",
    )
    list_filter = ("publicado", "categoria")
    search_fields = ("titulo", "resumen", "contenido")
    prepopulated_fields = {"slug": ("titulo",)}


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("titulo", "categoria", "orden", "solo_miembros", "publicado", "fecha_creacion")
    list_filter = ("categoria", "solo_miembros", "publicado")
    list_editable = ("orden", "solo_miembros", "publicado")
    search_fields = ("titulo", "descripcion")


@admin.register(ZoomMeeting)
class ZoomMeetingAdmin(admin.ModelAdmin):
    list_display = ("topic", "meeting_id", "status", "started_at", "ended_at", "updated_at")
    list_filter = ("status",)
    search_fields = ("topic", "meeting_id", "meeting_uuid")
    readonly_fields = ("meeting_id", "meeting_uuid", "topic", "status", "started_at", "ended_at", "last_event_ts", "updated_at")



@admin.register(ZoomRoom)
class ZoomRoomAdmin(admin.ModelAdmin):
    list_display = ("nombre", "slug", "meeting_number", "activa", "actualizada")
    list_filter = ("activa",)
    search_fields = ("nombre", "slug", "meeting_number")
    fields = ("nombre", "slug", "meeting_number", "passcode", "activa")
