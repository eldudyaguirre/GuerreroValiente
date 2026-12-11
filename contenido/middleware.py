from django.shortcuts import redirect
from django.utils.deprecation import MiddlewareMixin


class PrimerAccesoPasswordMiddleware(MiddlewareMixin):
    """No permite navegar por el portal a miembros que aún usan clave temporal."""

    RUTAS_PERMITIDAS = {"cambiar_clave", "logout"}

    def process_view(self, request, view_func, view_args, view_kwargs):
        usuario = getattr(request, "user", None)
        if not usuario or not usuario.is_authenticated or not usuario.is_active:
            return None
        if usuario.is_staff or usuario.is_superuser:
            return None

        perfil = getattr(usuario, "perfil_miembro", None)
        if not perfil or not perfil.debe_cambiar_password:
            return None

        resolver_match = getattr(request, "resolver_match", None)
        if resolver_match and resolver_match.url_name in self.RUTAS_PERMITIDAS:
            return None
        return redirect("cambiar_clave")
