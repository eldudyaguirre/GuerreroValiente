import logging
from html import escape

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives, get_connection


logger = logging.getLogger(__name__)


def enviar_correo_portal(destinatario, asunto, mensaje_texto, mensaje_html=None):
    """Envía correo usando la configuración MAILERS ya definida en el proyecto."""
    if not destinatario or "@" not in destinatario:
        raise ValueError("El destinatario no tiene un correo electrónico válido.")

    mailers = getattr(settings, "MAILERS", {})
    config = mailers.get("default", {}) if isinstance(mailers, dict) else {}
    backend = config.get("BACKEND", "django.core.mail.backends.smtp.EmailBackend")
    host = config.get("HOST")
    port = config.get("PORT", 587)
    username = config.get("USERNAME")
    password = config.get("PASSWORD")
    use_tls = bool(config.get("USE_TLS", False))
    remitente = getattr(settings, "DEFAULT_FROM_EMAIL", "") or username

    if not host or not username or not password or not remitente:
        raise ImproperlyConfigured(
            "Falta configurar MAIL_HOST, MAIL_USERNAME, MAIL_PASSWORD o DEFAULT_FROM_EMAIL en el .env."
        )

    conexion = get_connection(
        backend=backend,
        host=host,
        port=port,
        username=username,
        password=password,
        use_tls=use_tls,
        fail_silently=False,
    )
    correo = EmailMultiAlternatives(
        subject=asunto,
        body=mensaje_texto,
        from_email=remitente,
        to=[destinatario],
        connection=conexion,
    )
    if mensaje_html:
        correo.attach_alternative(mensaje_html, "text/html")

    enviados = correo.send(fail_silently=False)
    if enviados != 1:
        raise RuntimeError("El servidor de correo no confirmó el envío.")
    return True


def enviar_credenciales_temporales(usuario, password_temporal):
    """Envía las credenciales iniciales como mensaje transaccional de acceso."""
    nombre = usuario.get_full_name().strip() or usuario.username
    url_acceso = "https://guerrerovaliente.org/cuenta/ingresar/"
    asunto = "Tu acceso a Guerrer@ Valiente"

    texto = (
        f"Hola {nombre},\n\n"
        "Se ha creado tu cuenta para acceder al portal Guerrer@ Valiente.\n\n"
        f"Usuario: {usuario.username}\n"
        f"Contraseña temporal: {password_temporal}\n\n"
        f"Inicia sesión aquí: {url_acceso}\n\n"
        "Por seguridad, esta contraseña es temporal. Al ingresar, el portal te pedirá "
        "crear tu propia contraseña antes de continuar.\n\n"
        "Si no esperabas este mensaje, comunícate con la administración de Guerrer@ Valiente."
    )

    nombre_html = escape(nombre)
    usuario_html = escape(usuario.username)
    clave_html = escape(password_temporal)
    html = f"""<!doctype html>
<html lang="es">
  <body style="margin:0;padding:28px;background:#f1f5f8;font-family:Arial,Helvetica,sans-serif;color:#26384b">
    <div style="max-width:560px;margin:0 auto;padding:30px;background:#ffffff;border:1px solid #e2e8ef;border-radius:12px">
      <p style="margin:0 0 8px;color:#168fe5;font-size:11px;font-weight:700;letter-spacing:1.5px">GUERRER@ VALIENTE</p>
      <h1 style="margin:0 0 18px;color:#002a6e;font-size:24px">Tu cuenta está lista</h1>
      <p>Hola {nombre_html},</p>
      <p>Ya puedes ingresar al portal privado de Guerrer@ Valiente. Estas son tus credenciales iniciales:</p>
      <div style="margin:22px 0;padding:18px;background:#f4f8fb;border-radius:8px">
        <p style="margin:0 0 12px"><strong>Usuario</strong><br>{usuario_html}</p>
        <p style="margin:0"><strong>Contraseña temporal</strong><br>
          <span style="font-family:Consolas,monospace;font-size:16px;word-break:break-all">{clave_html}</span>
        </p>
      </div>
      <p>Por seguridad, al iniciar sesión tendrás que establecer tu propia contraseña antes de continuar.</p>
      <p style="margin:24px 0"><a href="{url_acceso}" style="display:inline-block;padding:12px 18px;border-radius:7px;background:#002a6e;color:#ffffff;text-decoration:none;font-weight:700">Ingresar al portal</a></p>
      <p style="color:#69798a;font-size:12px;line-height:1.6">Si no esperabas este mensaje, comunícate con la administración de Guerrer@ Valiente. No compartas tu contraseña temporal.</p>
    </div>
  </body>
</html>"""
    return enviar_correo_portal(usuario.email, asunto, texto, html)
