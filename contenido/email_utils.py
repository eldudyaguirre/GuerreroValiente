import logging
from html import escape
from urllib.parse import urljoin

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives


logger = logging.getLogger(__name__)


SITE_URL = "https://guerrerovaliente.org"
LOGO_URL = f"{SITE_URL}/static/burnout/img/logoblanco.svg"


def _envolver_correo_html(contenido_html, preheader="Un mensaje de Guerrer@ Valiente"):
    """Crea una estructura de correo compatible con clientes que usan tablas."""
    preheader_html = escape(preheader or "Un mensaje de Guerrer@ Valiente")
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="supported-color-schemes" content="light">
  <title>Guerrer@ Valiente</title>
</head>
<body style="margin:0;padding:0;background-color:#edf2f7;font-family:Arial,Helvetica,sans-serif;color:#26384b;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;mso-hide:all;">{preheader_html}</div>
  <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="width:100%;border-collapse:collapse;background-color:#edf2f7;">
    <tr>
      <td align="center" style="padding:28px 12px;">
        <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" style="width:100%;max-width:600px;border-collapse:separate;border-spacing:0;">
          <tr>
            <td align="center" bgcolor="#002a6e" style="padding:24px 24px 20px;background-color:#002a6e;border-radius:16px 16px 0 0;">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="border-collapse:collapse;margin:0 auto 13px;">
                <tr>
                  <td valign="middle" style="padding-right:12px;">
                    <img src="{LOGO_URL}" width="58" height="58" alt="Símbolo Guerrer@ Valiente" style="display:block;width:58px;height:58px;border:0;color:#ffffff;font-size:10px;">
                  </td>
                  <td valign="middle" align="left">
                    <div style="font-size:21px;line-height:25px;font-weight:bold;letter-spacing:.4px;color:#ffffff;">GUERRER@ VALIENTE</div>
                    <div style="padding-top:3px;font-size:9px;line-height:13px;font-weight:bold;letter-spacing:1.5px;color:#c8e3f8;">NAR-ANON GROUP ID: 593-14</div>
                  </td>
                </tr>
              </table>
              <div style="font-size:11px;line-height:16px;font-weight:bold;letter-spacing:2px;color:#d9e9f7;">DISCIPLINA &nbsp;·&nbsp; FUERZA &nbsp;·&nbsp; SUPERACIÓN</div>
            </td>
          </tr>
          <tr>
            <td bgcolor="#ffffff" style="padding:30px 34px 28px;background-color:#ffffff;border-left:1px solid #dfe7ef;border-right:1px solid #dfe7ef;">
              {contenido_html}
            </td>
          </tr>
          <tr>
            <td align="center" bgcolor="#f7f9fc" style="padding:22px 28px;background-color:#f7f9fc;border:1px solid #dfe7ef;border-top:0;border-radius:0 0 16px 16px;">
              <div style="font-size:12px;line-height:19px;color:#718096;">
                Recibes este mensaje de Guerrer@ Valiente.<br>
                Compartimos experiencia, fortaleza y esperanza.
              </div>
              <div style="padding-top:10px;font-size:12px;line-height:18px;">
                <a href="{SITE_URL}" style="color:#087fc9;text-decoration:none;font-weight:bold;">guerrerovaliente.org</a>
              </div>
              <div style="padding-top:12px;font-size:10px;line-height:16px;color:#9aa7b5;">Este correo fue enviado a una dirección registrada en nuestra comunidad.</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def crear_html_correo_generico(asunto, mensaje_texto):
    """Da una presentación de marca a los correos de texto del sistema."""
    parrafos = []
    for bloque in (mensaje_texto or "").strip().split("\n\n"):
        bloque = bloque.strip()
        if not bloque:
            continue
        lineas = "<br>".join(escape(linea) for linea in bloque.splitlines())
        parrafos.append(
            f'<p style="margin:0 0 17px;font-size:15px;line-height:24px;color:#435466;">{lineas}</p>'
        )
    cuerpo = "".join(parrafos)
    contenido = f"""
      <div style="margin:0 0 8px;font-size:11px;font-weight:bold;letter-spacing:1.5px;color:#168fe5;text-transform:uppercase;">Un mensaje para ti</div>
      <h1 style="margin:0 0 22px;font-size:25px;line-height:32px;color:#002a6e;">{escape(asunto or "Guerrer@ Valiente")}</h1>
      {cuerpo}
    """
    return _envolver_correo_html(contenido, preheader=asunto)


def crear_html_correo_novedad(nombre, publicacion, url):
    """Diseño editorial para invitar a la comunidad a leer una nueva publicación."""
    nombre_html = escape(nombre or "amigo/a")
    titulo = escape(publicacion.titulo)
    resumen = escape(publicacion.resumen or "Una nueva historia de experiencia, fortaleza y esperanza.")
    categoria = escape(publicacion.categoria or "Historias que inspiran")
    autor = escape(publicacion.autor)
    imagen = ""
    if publicacion.imagen:
        imagen_url = urljoin(SITE_URL + "/", publicacion.imagen.url.lstrip("/"))
    else:
        imagen_url = f"{SITE_URL}/static/burnout/img/blog-01.jpg"
    if imagen_url:
        imagen = f"""
          <tr>
            <td style="padding:0 0 22px;">
              <a href="{escape(url, quote=True)}" style="text-decoration:none;">
                <img src="{escape(imagen_url, quote=True)}" width="532" alt="{titulo}" style="display:block;width:100%;max-width:532px;height:auto;max-height:300px;object-fit:cover;border:0;border-radius:10px;">
              </a>
            </td>
          </tr>
        """
    byline = (
        f'<div style="padding-top:10px;font-size:13px;line-height:20px;color:#718096;">Por {autor}</div>'
        if autor else ""
    )
    contenido = f"""
      <div style="margin:0 0 17px;font-size:12px;line-height:18px;font-weight:bold;letter-spacing:1.4px;color:#168fe5;text-transform:uppercase;">Una nueva historia para ti</div>
      <h1 style="margin:0 0 14px;font-size:26px;line-height:33px;color:#002a6e;">Hola {nombre_html},</h1>
      <p style="margin:0 0 22px;font-size:15px;line-height:24px;color:#435466;">Queremos compartir contigo una nueva lectura de nuestra comunidad.</p>
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="width:100%;border-collapse:separate;border-spacing:0;border:1px solid #e2eaf2;border-radius:12px;">
        {imagen}
        <tr>
          <td style="padding:0 22px 24px;">
            <div style="display:inline-block;padding:6px 10px;background-color:#eaf5fd;border-radius:20px;color:#087fc9;font-size:11px;line-height:16px;font-weight:bold;">{categoria}</div>
            <h2 style="margin:13px 0 8px;font-size:22px;line-height:29px;color:#002a6e;">{titulo}</h2>
            {byline}
            <p style="margin:14px 0 22px;font-size:15px;line-height:24px;color:#536477;">{resumen}</p>
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;border-spacing:0;">
              <tr>
                <td align="center" bgcolor="#087fc9" style="background-color:#087fc9;border-radius:7px;">
                  <a href="{escape(url, quote=True)}" style="display:inline-block;padding:14px 23px;color:#ffffff;font-size:14px;line-height:18px;font-weight:bold;text-decoration:none;border-radius:7px;">Leer la historia completa &nbsp;›</a>
                </td>
              </tr>
            </table>
            <p style="margin:15px 0 0;font-size:11px;line-height:18px;color:#8391a1;">También puedes copiar este enlace en tu navegador:<br><a href="{escape(url, quote=True)}" style="color:#087fc9;text-decoration:underline;word-break:break-all;">{escape(url)}</a></p>
          </td>
        </tr>
      </table>
      <p style="margin:24px 0 0;font-size:14px;line-height:23px;color:#536477;">Gracias por formar parte de este espacio. Sigamos compartiendo experiencia, fortaleza y esperanza, un día a la vez.</p>
      <p style="margin:17px 0 0;font-size:14px;line-height:22px;color:#002a6e;font-weight:bold;">Con aprecio,<br>Guerrer@ Valiente</p>
    """
    return _envolver_correo_html(
        contenido,
        preheader=f"Nueva publicación: {publicacion.titulo}",
    )


def crear_html_correo_libro(nombre, libro, url):
    """Tarjeta de correo para anunciar un nuevo libro de la biblioteca privada."""
    nombre_html = escape(nombre or "amigo/a")
    titulo = escape(libro.titulo)
    autor = escape(libro.autor or "Autor no indicado")
    descripcion = escape(
        libro.descripcion or
        "Ya está disponible una nueva lectura en nuestra biblioteca privada."
    )
    contenido = f"""
      <div style="margin:0 0 17px;font-size:12px;line-height:18px;font-weight:bold;letter-spacing:1.4px;color:#168fe5;text-transform:uppercase;">Nuevo en nuestra biblioteca</div>
      <h1 style="margin:0 0 14px;font-size:26px;line-height:33px;color:#002a6e;">¡Hola {nombre_html}!</h1>
      <p style="margin:0 0 22px;font-size:15px;line-height:24px;color:#435466;">Hemos incorporado una nueva lectura a la biblioteca privada de Guerrer@ Valiente y queremos compartirla contigo.</p>
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="width:100%;border-collapse:separate;border-spacing:0;border:1px solid #e2eaf2;border-radius:12px;">
        <tr>
          <td align="center" bgcolor="#edf6fd" style="padding:25px 20px;background-color:#edf6fd;border-radius:12px 12px 0 0;">
            <div style="font-size:43px;line-height:54px;color:#087fc9;">&#128214;</div>
            <div style="font-size:11px;line-height:16px;font-weight:bold;letter-spacing:1.3px;color:#087fc9;">RECIÉN INCORPORADO</div>
          </td>
        </tr>
        <tr>
          <td style="padding:23px 24px 25px;">
            <h2 style="margin:0 0 9px;font-size:23px;line-height:30px;color:#002a6e;">{titulo}</h2>
            <p style="margin:0 0 16px;font-size:13px;line-height:20px;color:#718096;">Autor: {autor}</p>
            <p style="margin:0 0 23px;font-size:15px;line-height:24px;color:#536477;">{descripcion}</p>
            <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;border-spacing:0;">
              <tr>
                <td align="center" bgcolor="#087fc9" style="background-color:#087fc9;border-radius:7px;">
                  <a href="{escape(url, quote=True)}" style="display:inline-block;padding:14px 22px;color:#ffffff;font-size:14px;line-height:18px;font-weight:bold;text-decoration:none;border-radius:7px;">Entrar a mi biblioteca &nbsp;›</a>
                </td>
              </tr>
            </table>
            <p style="margin:16px 0 0;font-size:11px;line-height:18px;color:#8391a1;">El acceso es privado para miembros. Inicia sesión en el portal para consultar el libro.</p>
          </td>
        </tr>
      </table>
      <p style="margin:24px 0 0;font-size:14px;line-height:23px;color:#536477;">Esperamos que este material sea de utilidad en tu camino. Gracias por formar parte de nuestra comunidad.</p>
      <p style="margin:17px 0 0;font-size:14px;line-height:22px;color:#002a6e;font-weight:bold;">Un día a la vez,<br>Guerrer@ Valiente</p>
    """
    return _envolver_correo_html(
        contenido,
        preheader=f"Nuevo libro en la biblioteca: {libro.titulo}",
    )


def enviar_correo_portal(destinatario, asunto, mensaje_texto, mensaje_html=None):
    """Envía correo usando la configuración MAILERS ya definida en el proyecto."""
    if not destinatario or "@" not in destinatario:
        raise ValueError("El destinatario no tiene un correo electrónico válido.")

    mailers = getattr(settings, "MAILERS", {})
    config = mailers.get("default", {}) if isinstance(mailers, dict) else {}
    opciones = config.get("OPTIONS", {})
    username = opciones.get("username")
    remitente = getattr(settings, "DEFAULT_FROM_EMAIL", "") or username

    if (
        config.get("BACKEND") != "django.core.mail.backends.smtp.EmailBackend"
        or not opciones.get("host")
        or not username
        or not opciones.get("password")
        or not remitente
    ):
        raise ImproperlyConfigured(
            "Falta configurar MAILERS['default'] con el backend SMTP, "
            "host, username y password, además de DEFAULT_FROM_EMAIL."
        )

    correo = EmailMultiAlternatives(
        subject=asunto,
        body=mensaje_texto,
        from_email=remitente,
        to=[destinatario],
    )
    if not mensaje_html:
        mensaje_html = crear_html_correo_generico(asunto, mensaje_texto)
    correo.attach_alternative(mensaje_html, "text/html")

    enviados = correo.send(fail_silently=False, using="default")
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
    contenido = f"""
      <div style="margin:0 0 8px;font-size:11px;font-weight:bold;letter-spacing:1.5px;color:#168fe5;text-transform:uppercase;">Acceso al portal</div>
      <h1 style="margin:0 0 18px;font-size:25px;line-height:32px;color:#002a6e;">Tu cuenta está lista</h1>
      <p style="margin:0 0 18px;font-size:15px;line-height:24px;color:#435466;">Hola {nombre_html}, ya puedes ingresar al portal privado de Guerrer@ Valiente. Estas son tus credenciales iniciales:</p>
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="width:100%;border-collapse:separate;border-spacing:0;background-color:#f2f7fb;border:1px solid #e1eaf2;border-radius:10px;">
        <tr><td style="padding:18px 20px;">
          <div style="font-size:12px;line-height:18px;font-weight:bold;color:#718096;">USUARIO</div>
          <div style="margin:2px 0 14px;font-size:16px;line-height:23px;font-weight:bold;color:#002a6e;">{usuario_html}</div>
          <div style="font-size:12px;line-height:18px;font-weight:bold;color:#718096;">CONTRASEÑA TEMPORAL</div>
          <div style="margin-top:2px;font-family:Consolas,monospace;font-size:17px;line-height:25px;font-weight:bold;color:#002a6e;word-break:break-all;">{clave_html}</div>
        </td></tr>
      </table>
      <p style="margin:20px 0;font-size:14px;line-height:23px;color:#435466;">Por seguridad, al iniciar sesión tendrás que establecer tu propia contraseña antes de continuar.</p>
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;border-spacing:0;">
        <tr><td bgcolor="#087fc9" style="background-color:#087fc9;border-radius:7px;">
          <a href="{url_acceso}" style="display:inline-block;padding:14px 23px;color:#ffffff;font-size:14px;line-height:18px;font-weight:bold;text-decoration:none;border-radius:7px;">Ingresar al portal &nbsp;›</a>
        </td></tr>
      </table>
      <p style="margin:22px 0 0;font-size:12px;line-height:19px;color:#718096;">Si no esperabas este mensaje, comunícate con la administración. No compartas tu contraseña temporal.</p>
    """
    html = _envolver_correo_html(contenido, preheader="Tu cuenta de Guerrer@ Valiente está lista.")
    return enviar_correo_portal(usuario.email, asunto, texto, html)
