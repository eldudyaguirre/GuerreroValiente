from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import PerfilMiembro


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

    def test_login_privado_rechaza_a_un_miembro_aunque_tenga_clave_valida(self):
        response = self.client.post(reverse("gestion_login"), {
            "username": "miembro",
            "password": "Miembro-seguro-2026!",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no tiene permisos administrativos")

    def test_crear_miembro_guarda_fecha_de_nacimiento_sin_darle_staff(self):
        self.client.force_login(self.staff)
        response = self.client.post(reverse("gestion_usuario_nuevo"), {
            "username": "nuevo-miembro",
            "first_name": "Ana",
            "last_name": "Prueba",
            "email": "ana@example.com",
            "fecha_nacimiento": "1995-08-17",
            "is_active": "on",
            "password": "Tigre#Miel2026!X",
            "confirm_password": "Tigre#Miel2026!X",
        })
        self.assertEqual(response.status_code, 302)
        User = get_user_model()
        nuevo = User.objects.get(username="nuevo-miembro")
        self.assertTrue(nuevo.is_active)
        self.assertFalse(nuevo.is_staff)
        self.assertFalse(nuevo.is_superuser)
        perfil = PerfilMiembro.objects.get(usuario=nuevo)
        self.assertEqual(perfil.fecha_nacimiento, date(1995, 8, 17))

    def test_biblioteca_no_es_publica(self):
        response = self.client.get(reverse("biblioteca"))
        self.assertEqual(response.status_code, 302)

    def test_lector_no_entrega_paginas_a_visitantes_anonimos(self):
        response = self.client.get(reverse("biblioteca_archivo", args=[1]))
        self.assertEqual(response.status_code, 302)

    def test_imagen_de_pagina_no_es_publica(self):
        response = self.client.get(reverse("biblioteca_pagina", args=[1, 1]))
        self.assertEqual(response.status_code, 302)
