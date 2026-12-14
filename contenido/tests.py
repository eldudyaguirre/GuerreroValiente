from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from unittest.mock import patch
from django.urls import reverse

from .models import Comunicacion, Libro, NotificacionEnviada, PerfilMiembro, PlantillaCorreo, Publicacion
from .gestion_forms import PublicacionForm, sanitize_blog_html


class AreaAdministrativaTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user(
            username="administracion",
            email="admin@example.com",
            password="Admin-segura-2026!",
            is_staff=True,
        )
        self.miembro = User.objects.create_user(
            username="miembro",
            email="miembro@example.com",
            password="Miembro-seguro-2026!",
        )

    def test_visitante_anonimo_es_enviado_al_login_privado(self):
        response = self.client.get(reverse("gestion_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("gestion_login"), response.url)

    def test_usuario_normal_no_puede_entrar_al_panel(self):
        self.client.force_login(self.miembro)
        response = self.client.get(reverse("gestion_dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_staff_puede_entrar_al_panel(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse("gestion_dashboard"))
        self.assertEqual(response.status_code, 200)

    def test_inicio_muestra_publicaciones_reales_enlazadas_a_su_detalle(self):
        publicacion = Publicacion.objects.create(
            titulo="Una historia de esperanza",
            slug="una-historia-de-esperanza",
            resumen="Una experiencia para compartir.",
            contenido="Contenido completo de prueba.",
            categoria="Experiencias",
            publicado=True,
        )
        response = self.client.get(reverse("inicio"))
        url_detalle = reverse("detalle_publicacion", kwargs={"slug": publicacion.slug})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, publicacion.titulo)
        self.assertContains(response, url_detalle)
        self.assertContains(response, "Leer más")

    def test_crear_publicacion_guarda_y_muestra_autor(self):
        self.client.force_login(self.staff)
        formulario = self.client.get(reverse("gestion_blog_nuevo"))

        self.assertEqual(formulario.status_code, 200)
        self.assertContains(formulario, 'name="autor"')

        respuesta = self.client.post(reverse("gestion_blog_nuevo"), {
            "titulo": "Historia escrita por el equipo",
            "autor": "Equipo Editorial",
            "resumen": "Una reflexión para compartir.",
            "contenido": "<p>Contenido de prueba.</p>",
            "categoria": "Reflexiones",
            "publicado": "on",
            "fecha_publicacion": "",
        })

        self.assertRedirects(respuesta, reverse("gestion_blog"), fetch_redirect_response=False)
        publicacion = Publicacion.objects.get(slug="historia-escrita-por-el-equipo")
        self.assertEqual(publicacion.autor, "Equipo Editorial")

        detalle = self.client.get(reverse("detalle_publicacion", kwargs={"slug": publicacion.slug}))
        self.assertContains(detalle, "Por")
        self.assertContains(detalle, "Equipo Editorial")

    def test_editar_publicacion_con_imagen_existente_fuera_de_media_no_produce_500(self):
        publicacion = Publicacion.objects.create(
            titulo="Artículo con imagen antigua",
            slug="articulo-con-imagen-antigua",
            resumen="Resumen de prueba",
            contenido="<p>Contenido vigente.</p>",
            publicado=True,
        )
        # Simula el nombre de imagen guardado en BD aunque el archivo no esté
        # en MEDIA_ROOT: la imagen histórica está en BASE_DIR/blog.
        publicacion.imagen.name = "blog/imag.jpg"
        publicacion.save(update_fields=["imagen"])

        formulario = PublicacionForm(
            data={
                "titulo": publicacion.titulo,
                "autor": "",
                "resumen": publicacion.resumen,
                "contenido": "<p>Contenido actualizado.</p>",
                "categoria": "Reflexiones",
                "fecha_publicacion": "",
                "publicado": "on",
            },
            instance=publicacion,
        )

        self.assertTrue(formulario.is_valid(), formulario.errors)
        guardada = formulario.save()
        self.assertEqual(guardada.imagen.name, "blog/imag.jpg")
        self.assertEqual(guardada.contenido, "<p>Contenido actualizado.</p>")

    def test_sanitizador_conserva_alineacion_citas_y_separadores(self):
        html = (
            '<p style="text-align:center">Frase centrada</p>'
            '<p style="text-align:justify">Párrafo justificado</p>'
            '<blockquote>Una frase destacada</blockquote>'
            '<hr>'
            '<script>alert("no permitido")</script>'
        )
        resultado = sanitize_blog_html(html)

        self.assertIn('<p style="text-align:center">Frase centrada</p>', resultado)
        self.assertIn('<p style="text-align:justify">Párrafo justificado</p>', resultado)
        self.assertIn('<blockquote>Una frase destacada</blockquote>', resultado)
        self.assertIn('<hr>', resultado)
        self.assertNotIn('<script>', resultado)
        self.assertNotIn('alert(', resultado)

    def test_detalle_de_blog_incluye_metadatos_para_redes_sociales(self):
        publicacion = Publicacion.objects.create(
            titulo="Una historia para compartir",
            slug="una-historia-para-compartir",
            resumen="Un mensaje de esperanza para compartir.",
            contenido="<p>Contenido del artículo.</p>",
            autor="Equipo Editorial",
            publicado=True,
        )
        respuesta = self.client.get(
            reverse("detalle_publicacion", kwargs={"slug": publicacion.slug})
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'name="description" content="Un mensaje de esperanza para compartir."')
        self.assertContains(respuesta, 'property="og:type" content="article"')
        self.assertContains(respuesta, 'property="og:title" content="Una historia para compartir"')
        self.assertContains(respuesta, 'property="og:url" content="https://guerrerovaliente.org/blog/una-historia-para-compartir/"')
        self.assertContains(respuesta, 'name="twitter:card" content="summary_large_image"')
        self.assertContains(respuesta, 'name="author" content="Equipo Editorial"')

    def test_detalle_de_blog_renderiza_html_sanitizado_del_articulo(self):
        publicacion = Publicacion.objects.create(
            titulo="Formato de artículo",
            slug="formato-de-articulo",
            resumen="Prueba de formato",
            contenido='<p style="text-align:center">Frase centrada</p><blockquote>Una cita</blockquote>',
            publicado=True,
        )
        response = self.client.get(reverse("detalle_publicacion", kwargs={"slug": publicacion.slug}))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<p style="text-align:center">Frase centrada</p>')
        self.assertContains(response, '<blockquote>Una cita</blockquote>')
        self.assertNotContains(response, '&lt;blockquote&gt;')

    def test_login_privado_rechaza_a_un_miembro_aunque_tenga_clave_valida(self):
        response = self.client.post(reverse("gestion_login"), {
            "username": "miembro",
            "password": "Miembro-seguro-2026!",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no tiene permisos administrativos")

    @patch("contenido.gestion_views.enviar_credenciales_temporales")
    def test_crear_miembro_genera_clave_temporal_y_guarda_preferencias(self, enviar_credenciales):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("gestion_usuario_nuevo"), {
            "username": "nuevo-miembro",
            "first_name": "Ana",
            "last_name": "Prueba",
            "email": "ana@example.com",
            "fecha_nacimiento": "1995-08-17",
            "is_active": "on",
            "acepta_cumpleanos": "on",
            "acepta_novedades": "on",
        })
        self.assertRedirects(response, reverse("gestion_usuarios"), fetch_redirect_response=False)
        User = get_user_model()
        nuevo = User.objects.get(username="nuevo-miembro")
        self.assertTrue(nuevo.is_active)
        self.assertFalse(nuevo.is_staff)
        self.assertFalse(nuevo.is_superuser)
        perfil = PerfilMiembro.objects.get(usuario=nuevo)
        self.assertEqual(perfil.fecha_nacimiento, date(1995, 8, 17))
        self.assertTrue(perfil.debe_cambiar_password)
        self.assertTrue(perfil.acepta_cumpleanos)
        self.assertFalse(perfil.acepta_recordatorios)
        self.assertTrue(perfil.acepta_novedades)
        self.assertFalse(perfil.acepta_promociones)

        enviar_credenciales.assert_called_once()
        usuario_enviado, password_temporal = enviar_credenciales.call_args.args
        self.assertEqual(usuario_enviado.pk, nuevo.pk)
        self.assertEqual(usuario_enviado.email, nuevo.email)
        self.assertTrue(nuevo.check_password(password_temporal))
        self.assertNotIn("credencial_temporal_gestion", self.client.session)

    @patch(
        "contenido.gestion_views.enviar_credenciales_temporales",
        side_effect=RuntimeError("correo no disponible"),
    )
    def test_si_falla_el_correo_conserva_la_cuenta_y_la_clave_de_respaldo(self, enviar_credenciales):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("gestion_usuario_nuevo"), {
            "username": "alta-con-error",
            "first_name": "Luis",
            "last_name": "Prueba",
            "email": "luis@example.com",
            "is_active": "on",
        })
        self.assertRedirects(response, reverse("gestion_usuario_credencial"), fetch_redirect_response=False)
        usuario = get_user_model().objects.get(username="alta-con-error")
        credencial = self.client.get(reverse("gestion_usuario_credencial"))
        self.assertEqual(credencial.status_code, 200)
        self.assertTrue(usuario.check_password(credencial.context["password"]))
        self.assertTrue(usuario.perfil_miembro.debe_cambiar_password)

    def test_primer_ingreso_redirige_a_cambiar_clave(self):
        User = get_user_model()
        usuario = User.objects.create_user(
            username="primer-ingreso",
            email="primer@example.com",
            password="Temporal-segura-2026!",
        )
        PerfilMiembro.objects.create(usuario=usuario, debe_cambiar_password=True)
        response = self.client.post(reverse("login"), {
            "username": "primer-ingreso",
            "password": "Temporal-segura-2026!",
        })
        self.assertRedirects(response, reverse("cambiar_clave"), fetch_redirect_response=False)

    def test_middleware_impide_navegar_hasta_cambiar_clave(self):
        User = get_user_model()
        usuario = User.objects.create_user(
            username="pendiente-cambio",
            email="pendiente@example.com",
            password="Temporal-segura-2026!",
        )
        PerfilMiembro.objects.create(usuario=usuario, debe_cambiar_password=True)
        self.client.force_login(usuario)
        response = self.client.get(reverse("biblioteca"))
        self.assertRedirects(response, reverse("cambiar_clave"), fetch_redirect_response=False)

    def test_cambio_de_clave_desbloquea_el_portal(self):
        User = get_user_model()
        usuario = User.objects.create_user(
            username="cambiar-clave",
            email="cambio@example.com",
            password="Temporal-segura-2026!",
        )
        perfil = PerfilMiembro.objects.create(usuario=usuario, debe_cambiar_password=True)
        self.client.force_login(usuario)
        response = self.client.post(reverse("cambiar_clave"), {
            "old_password": "Temporal-segura-2026!",
            "new_password1": "Mango!Piedra#2026_Rio",
            "new_password2": "Mango!Piedra#2026_Rio",
        })
        self.assertRedirects(response, reverse("naranon"), fetch_redirect_response=False)
        perfil.refresh_from_db()
        usuario.refresh_from_db()
        self.assertFalse(perfil.debe_cambiar_password)
        self.assertTrue(usuario.check_password("Mango!Piedra#2026_Rio"))
        self.assertEqual(self.client.get(reverse("biblioteca")).status_code, 200)

    @patch("contenido.management.commands.procesar_comunicaciones._enviar")
    def test_comando_solo_blog_envia_solo_el_slug_indicado(self, enviar):
        User = get_user_model()
        suscriptor = User.objects.create_user(
            username="suscriptor-solo-blog",
            email="suscriptor-solo-blog@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=suscriptor, acepta_novedades=True)
        PlantillaCorreo.objects.update_or_create(
            tipo=PlantillaCorreo.Tipo.NOVEDAD,
            defaults={
                "nombre": "Aviso de nueva publicación",
                "asunto": "Nueva: {{publicacion}}",
                "contenido": "Hola {{nombre}}. Lee {{url}}",
                "activa": True,
            },
        )
        publicacion = Publicacion.objects.create(
            titulo="Aviso manual del blog",
            slug="aviso-manual-del-blog",
            resumen="Resumen de prueba",
            contenido="<p>Contenido</p>",
            publicado=True,
            notificar_suscriptores=True,
        )
        comunicacion = Comunicacion.objects.create(
            asunto="No debe procesarse con --solo-blog",
            mensaje="Mensaje de prueba",
            tipo_envio=Comunicacion.TipoEnvio.NOVEDAD,
            estado=Comunicacion.Estado.PENDIENTE,
        )

        call_command(
            "procesar_comunicaciones",
            "--solo-blog",
            "--slug",
            publicacion.slug,
        )

        self.assertEqual(enviar.call_count, 1)
        self.assertTrue(NotificacionEnviada.objects.filter(
            clave_unica=f"publicacion:{publicacion.pk}:{suscriptor.pk}"
        ).exists())
        publicacion.refresh_from_db()
        comunicacion.refresh_from_db()
        self.assertFalse(publicacion.notificar_suscriptores)
        self.assertEqual(comunicacion.estado, Comunicacion.Estado.PENDIENTE)

    @patch("contenido.management.commands.procesar_comunicaciones._enviar")
    def test_aviso_de_nueva_publicacion_solo_llega_a_suscriptores(self, enviar):
        User = get_user_model()
        suscriptor = User.objects.create_user(
            username="suscriptor",
            email="suscriptor@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=suscriptor, acepta_novedades=True)
        no_suscriptor = User.objects.create_user(
            username="no-suscriptor",
            email="no-suscriptor@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=no_suscriptor, acepta_novedades=False)
        PlantillaCorreo.objects.update_or_create(
            tipo=PlantillaCorreo.Tipo.NOVEDAD,
            defaults={
                "nombre": "Aviso de nueva publicación",
                "asunto": "Nueva: {{publicacion}}",
                "contenido": "Hola {{nombre}}. Lee {{url}}",
                "activa": True,
            },
        )
        publicacion = Publicacion.objects.create(
            titulo="Una nueva reflexión",
            resumen="Resumen de prueba",
            contenido="<p>Contenido</p>",
            publicado=True,
            notificar_suscriptores=True,
        )
        from contenido.management.commands.procesar_comunicaciones import Command
        enviados = Command()._procesar_novedades_blog()
        self.assertEqual(enviados, 1)
        self.assertEqual(enviar.call_count, 1)
        self.assertEqual(enviar.call_args.args[0], "suscriptor@example.com")
        self.assertTrue(NotificacionEnviada.objects.filter(
            clave_unica=f"publicacion:{publicacion.pk}:{suscriptor.pk}"
        ).exists())
        publicacion.refresh_from_db()
        self.assertFalse(publicacion.notificar_suscriptores)

    @patch("contenido.management.commands.procesar_comunicaciones._enviar")
    def test_cumpleanos_solo_se_envia_con_autorizacion(self, enviar):
        User = get_user_model()
        cumpleanero = User.objects.create_user(
            username="cumpleanero",
            email="cumple@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(
            usuario=cumpleanero,
            fecha_nacimiento=timezone.localdate(),
            acepta_cumpleanos=True,
        )
        sin_autorizacion = User.objects.create_user(
            username="sin-autorizacion",
            email="sin-autorizacion@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(
            usuario=sin_autorizacion,
            fecha_nacimiento=timezone.localdate(),
            acepta_cumpleanos=False,
        )
        PlantillaCorreo.objects.update_or_create(
            tipo=PlantillaCorreo.Tipo.CUMPLEANOS,
            defaults={
                "nombre": "Saludo de cumpleaños",
                "asunto": "Feliz cumpleaños {{nombre}}",
                "contenido": "Hola {{nombre}}, que tengas un buen día.",
                "activa": True,
            },
        )
        from contenido.management.commands.procesar_comunicaciones import Command
        enviados = Command()._procesar_cumpleanos()
        self.assertEqual(enviados, 1)
        self.assertEqual(enviar.call_count, 1)
        self.assertEqual(enviar.call_args.args[0], "cumple@example.com")

    @patch("contenido.management.commands.procesar_comunicaciones._enviar")
    def test_publicidad_solo_se_envia_a_quienes_la_autorizaron(self, enviar):
        User = get_user_model()
        acepta = User.objects.create_user(
            username="acepta-publicidad",
            email="acepta-publicidad@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=acepta, acepta_promociones=True)
        rechaza = User.objects.create_user(
            username="rechaza-publicidad",
            email="rechaza-publicidad@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=rechaza, acepta_promociones=False)
        comunicacion = Comunicacion.objects.create(
            asunto="Información promocional",
            mensaje="Mensaje de prueba",
            tipo_envio=Comunicacion.TipoEnvio.PROMOCION,
            destinatarios_todos=True,
            estado=Comunicacion.Estado.PENDIENTE,
        )

        from contenido.management.commands.procesar_comunicaciones import Command
        enviados, fallidos = Command()._procesar_comunicaciones()
        comunicacion.refresh_from_db()
        self.assertEqual(enviados, 1)
        self.assertEqual(fallidos, 0)
        self.assertEqual(enviar.call_count, 1)
        self.assertEqual(enviar.call_args.args[0], "acepta-publicidad@example.com")
        self.assertEqual(comunicacion.estado, Comunicacion.Estado.ENVIADA)

    def test_correo_generico_genera_html_de_marca_y_escapa_texto(self):
        from contenido.email_utils import crear_html_correo_generico

        html = crear_html_correo_generico(
            "Mensaje de prueba",
            "Hola <b>comunidad</b>.\n\nVisita nuestra página.",
        )

        self.assertIn("logoblanco.svg", html)
        self.assertIn("Guerrer@ Valiente", html)
        self.assertIn("Mensaje de prueba", html)
        self.assertIn("&lt;b&gt;comunidad&lt;/b&gt;", html)
        self.assertNotIn("<b>comunidad</b>", html)

    @patch("contenido.management.commands.procesar_comunicaciones._enviar")
    @patch("contenido.gestion_views._directorio_libros")
    def test_cargar_libro_deja_aviso_en_cola_y_no_muestra_opcion_al_editar(self, directorio):
        self.client.force_login(self.staff)
        with TemporaryDirectory() as temporal:
            directorio.return_value = Path(temporal) / "biblioteca"
            archivo = SimpleUploadedFile(
                "lectura.pdf",
                b"%PDF-1.4\\ncontenido de prueba",
                content_type="application/pdf",
            )
            respuesta = self.client.post(
                reverse("gestion_libro_nuevo"),
                {
                    "titulo": "Lectura para la comunidad",
                    "autor": "Equipo Editorial",
                    "descripcion": "Una lectura para compartir.",
                    "orden": "0",
                    "activo": "on",
                    "notificar_miembros": "on",
                    "archivo": archivo,
                },
            )

        self.assertEqual(respuesta.status_code, 302)
        libro = Libro.objects.get(titulo="Lectura para la comunidad")
        self.assertTrue(libro.notificar_suscriptores)

        edicion = self.client.get(reverse("gestion_libro_editar", args=[libro.pk]))
        self.assertEqual(edicion.status_code, 200)
        self.assertNotContains(edicion, 'name="notificar_miembros"')

    def test_nuevo_libro_notifica_a_quienes_aceptaron_novedades(self, enviar):
        User = get_user_model()
        suscriptor = User.objects.create_user(
            username="lector-suscrito",
            email="lector-suscrito@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=suscriptor, acepta_novedades=True)
        no_suscriptor = User.objects.create_user(
            username="lector-no-suscrito",
            email="lector-no-suscrito@example.com",
            password="Clave-para-test-2026!",
        )
        PerfilMiembro.objects.create(usuario=no_suscriptor, acepta_novedades=False)
        libro = Libro.objects.create(
            titulo="Lecturas para la serenidad",
            autor="Equipo Editorial",
            descripcion="Material de reflexión.",
            archivo_key="libro-prueba.pdf",
            nombre_archivo="libro-prueba.pdf",
            activo=True,
            notificar_suscriptores=True,
        )

        from contenido.management.commands.procesar_comunicaciones import Command
        enviados = Command()._procesar_novedades_libros()

        self.assertEqual(enviados, 1)
        self.assertEqual(enviar.call_count, 1)
        self.assertEqual(enviar.call_args.args[0], "lector-suscrito@example.com")
        self.assertTrue(NotificacionEnviada.objects.filter(
            clave_unica=f"libro:{libro.pk}:{suscriptor.pk}",
            tipo="LIBRO",
        ).exists())
        libro.refresh_from_db()
        self.assertFalse(libro.notificar_suscriptores)

    def test_correo_de_libro_incluye_tarjeta_privada_y_enlace_a_biblioteca(self):
        from contenido.email_utils import crear_html_correo_libro

        libro = Libro(
            titulo="Lecturas para la serenidad",
            autor="Equipo Editorial",
            descripcion="Material de reflexión.",
            archivo_key="libro-prueba.pdf",
            nombre_archivo="libro-prueba.pdf",
            activo=True,
        )
        html = crear_html_correo_libro(
            "Ana",
            libro,
            "https://guerrerovaliente.org/biblioteca/",
        )

        self.assertIn("logoblanco.svg", html)
        self.assertIn("Lecturas para la serenidad", html)
        self.assertIn("Equipo Editorial", html)
        self.assertIn("Entrar a mi biblioteca", html)
        self.assertIn("https://guerrerovaliente.org/biblioteca/", html)
        self.assertNotIn("libro-prueba.pdf", html)

    def test_correo_de_novedad_incluye_foto_tarjeta_y_boton(self):
        from contenido.email_utils import crear_html_correo_novedad

        publicacion = Publicacion(
            titulo="Una historia para compartir",
            resumen="Un mensaje de esperanza.",
            categoria="Reflexiones",
            autor="Equipo Editorial",
        )
        publicacion.imagen.name = "blog/portada.jpg"
        html = crear_html_correo_novedad(
            "Ana",
            publicacion,
            "https://guerrerovaliente.org/blog/una-historia/",
        )

        self.assertIn("logoblanco.svg", html)
        self.assertIn("portada.jpg", html)
        self.assertIn("Una historia para compartir", html)
        self.assertIn("Equipo Editorial", html)
        self.assertIn("Leer la historia completa", html)
        self.assertIn("https://guerrerovaliente.org/blog/una-historia/", html)

    @patch("contenido.email_utils.EmailMultiAlternatives.send", return_value=1)
    def test_servicio_de_correo_usa_configuracion_mailers(self, enviar):
        configuracion = {
            "default": {
                "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
                "OPTIONS": {
                    "host": "smtp.prueba.example",
                    "port": 587,
                    "username": "cuenta-prueba@example.com",
                    "password": "clave-ficticia-para-pruebas",
                    "use_tls": True,
                },
            }
        }
        with override_settings(
            MAILERS=configuracion,
            DEFAULT_FROM_EMAIL="cuenta-prueba@example.com",
        ):
            from contenido.email_utils import enviar_correo_portal
            resultado = enviar_correo_portal(
                "destinatario@example.com",
                "Mensaje de prueba",
                "Contenido de prueba",
            )

        self.assertTrue(resultado)
        enviar.assert_called_once_with(fail_silently=False, using="default")

    def test_biblioteca_no_es_publica(self):
        response = self.client.get(reverse("biblioteca"))
        self.assertEqual(response.status_code, 302)

    def test_lector_no_entrega_paginas_a_visitantes_anonimos(self):
        response = self.client.get(reverse("biblioteca_archivo", args=[1]))
        self.assertEqual(response.status_code, 302)

    def test_imagen_de_pagina_no_es_publica(self):
        response = self.client.get(reverse("biblioteca_pagina", args=[1, 1]))
        self.assertEqual(response.status_code, 302)


class MediaPublicaTests(SimpleTestCase):
    """Pruebas de medios sin transacciones DB: FileResponse cierra recursos HTTP."""

    def test_imagen_publica_del_blog_se_entrega_desde_media_root(self):
        with TemporaryDirectory() as directorio:
            carpeta = Path(directorio) / "blog"
            carpeta.mkdir(parents=True)
            (carpeta / "portada.jpg").write_bytes(b"imagen-de-prueba")

            with override_settings(MEDIA_ROOT=directorio):
                respuesta = self.client.get("/blog-media/blog/portada.jpg")
                try:
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertEqual(respuesta["Content-Type"], "image/jpeg")
                    self.assertEqual(b"".join(respuesta.streaming_content), b"imagen-de-prueba")
                finally:
                    respuesta.close()

    def test_ruta_anterior_de_media_del_blog_sigue_funcionando(self):
        with TemporaryDirectory() as directorio:
            carpeta = Path(directorio) / "blog"
            carpeta.mkdir(parents=True)
            (carpeta / "portada.jpg").write_bytes(b"imagen-de-prueba")

            with override_settings(MEDIA_ROOT=directorio):
                respuesta = self.client.get("/media/blog/portada.jpg")
                try:
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertEqual(b"".join(respuesta.streaming_content), b"imagen-de-prueba")
                finally:
                    respuesta.close()

    def test_media_publica_no_permite_servir_archivos_fuera_del_blog(self):
        respuesta = self.client.get("/media/private_books/secreto.pdf")
        self.assertEqual(respuesta.status_code, 404)

