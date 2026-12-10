from html import escape
from html.parser import HTMLParser

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import (
    Comunicacion,
    Libro,
    PerfilMiembro,
    PlantillaCorreo,
    Publicacion,
    ReunionProgramada,
    Video,
)


class _BlogSanitizer(HTMLParser):
    ALLOWED = {"p", "br", "strong", "em", "u", "s", "h2", "h3", "h4", "ul", "ol", "li", "blockquote", "a"}
    ALIASES = {"b": "strong", "i": "em", "strike": "s", "del": "s", "div": "p"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "svg", "math"}:
            self.skip_depth += 1
            return
        if self.skip_depth:
            return
        tag = self.ALIASES.get(tag, tag)
        if tag not in self.ALLOWED:
            return
        if tag == "br":
            self.parts.append("<br>")
            return
        if tag == "a":
            href = ""
            title = ""
            for name, value in attrs:
                if not value:
                    continue
                if name.lower() == "href" and value.strip().lower().startswith(("https://", "http://", "mailto:", "/")):
                    href = f' href="{escape(value, quote=True)}"'
                elif name.lower() == "title":
                    title = f' title="{escape(value, quote=True)}"'
            self.parts.append(f"<a{href}{title}>")
            return
        style = ""
        if tag in {"p", "h2", "h3", "h4", "blockquote"}:
            for name, value in attrs:
                if name.lower() == "style" and value:
                    for declaration in value.split(";"):
                        key, sep, val = declaration.partition(":")
                        if sep and key.strip().lower() == "text-align" and val.strip().lower() in {"left", "center", "right", "justify"}:
                            style = f' style="text-align:{val.strip().lower()}"'
                            break
        self.parts.append(f"<{tag}{style}>")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in {"script", "style", "iframe", "object", "svg", "math"}:
            if self.skip_depth:
                self.skip_depth -= 1
            return
        if self.skip_depth:
            return
        tag = self.ALIASES.get(tag, tag)
        if tag in self.ALLOWED and tag != "br":
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(escape(data))

    def get_html(self):
        return "".join(self.parts)


def sanitize_blog_html(value):
    parser = _BlogSanitizer()
    parser.feed(value or "")
    parser.close()
    return parser.get_html()


class MiembroForm(forms.Form):
    username = forms.CharField(label="Usuario", max_length=150)
    first_name = forms.CharField(label="Nombres", max_length=150, required=False)
    last_name = forms.CharField(label="Apellidos", max_length=150, required=False)
    email = forms.EmailField(label="Correo electrónico", required=False)
    fecha_nacimiento = forms.DateField(
        label="Fecha de nacimiento",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    is_active = forms.BooleanField(label="Acceso activo", required=False, initial=True)
    password = forms.CharField(label="Contraseña", required=False, widget=forms.PasswordInput(render_value=False))
    confirm_password = forms.CharField(label="Confirmar contraseña", required=False, widget=forms.PasswordInput(render_value=False))

    def __init__(self, *args, usuario=None, **kwargs):
        self.usuario = usuario
        super().__init__(*args, **kwargs)
        if usuario:
            perfil, _ = PerfilMiembro.objects.get_or_create(usuario=usuario)
            self.fields["username"].initial = usuario.username
            self.fields["first_name"].initial = usuario.first_name
            self.fields["last_name"].initial = usuario.last_name
            self.fields["email"].initial = usuario.email
            self.fields["fecha_nacimiento"].initial = perfil.fecha_nacimiento
            self.fields["is_active"].initial = usuario.is_active
        else:
            self.fields["is_active"].initial = True
            self.fields["password"].required = True
            self.fields["confirm_password"].required = True

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        User = get_user_model()
        query = User.objects.filter(username__iexact=username)
        if self.usuario:
            query = query.exclude(pk=self.usuario.pk)
        if query.exists():
            raise forms.ValidationError("Este nombre de usuario ya está registrado.")
        return username

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get("password") or ""
        confirm = cleaned.get("confirm_password") or ""
        if password or confirm:
            if password != confirm:
                self.add_error("confirm_password", "Las contraseñas no coinciden.")
            elif len(password) < 8:
                self.add_error("password", "Usa al menos 8 caracteres.")
            else:
                try:
                    validate_password(password, self.usuario)
                except ValidationError as exc:
                    self.add_error("password", exc)
        elif not self.usuario:
            self.add_error("password", "Debes establecer una contraseña.")
        return cleaned

    def save(self):
        User = get_user_model()
        usuario = self.usuario or User()
        data = self.cleaned_data
        usuario.username = data["username"]
        usuario.first_name = data.get("first_name", "").strip()
        usuario.last_name = data.get("last_name", "").strip()
        usuario.email = data.get("email", "").strip()
        usuario.is_active = bool(data.get("is_active"))
        # Los usuarios creados desde este panel son miembros, nunca staff ni superusers.
        if usuario.pk is None:
            usuario.is_staff = False
            usuario.is_superuser = False
        if data.get("password"):
            usuario.set_password(data["password"])
        usuario.save()
        perfil, _ = PerfilMiembro.objects.get_or_create(usuario=usuario)
        perfil.fecha_nacimiento = data.get("fecha_nacimiento")
        perfil.save(update_fields=["fecha_nacimiento", "actualizado_en"])
        return usuario


class PublicacionForm(forms.ModelForm):
    class Meta:
        model = Publicacion
        fields = ("titulo", "resumen", "contenido", "imagen", "categoria", "publicado", "fecha_publicacion")
        widgets = {
            "titulo": forms.TextInput(attrs={"class": "field"}),
            "resumen": forms.Textarea(attrs={"class": "field", "rows": 2}),
            "contenido": forms.HiddenInput(attrs={"class": "editor-source"}),
            "imagen": forms.ClearableFileInput(attrs={"class": "field"}),
            "categoria": forms.TextInput(attrs={"class": "field"}),
            "publicado": forms.CheckboxInput(attrs={"class": "check"}),
            "fecha_publicacion": forms.DateTimeInput(attrs={"class": "field", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha_publicacion"].required = False
        self.fields["imagen"].required = False
        self.fields["fecha_publicacion"].input_formats = ["%Y-%m-%dT%H:%M"]

    def clean_contenido(self):
        value = sanitize_blog_html(self.cleaned_data.get("contenido", "").strip())
        if not value.strip():
            raise forms.ValidationError("Escribe el contenido de la publicación.")
        return value

    def clean_imagen(self):
        image = self.cleaned_data.get("imagen")
        if image and image.size > 8 * 1024 * 1024:
            raise forms.ValidationError("La imagen no puede superar 8 MB.")
        return image


class VideoForm(forms.ModelForm):
    class Meta:
        model = Video
        fields = ("titulo", "categoria", "descripcion", "url", "miniatura", "orden", "publicado")
        widgets = {
            "titulo": forms.TextInput(attrs={"class": "field"}),
            "categoria": forms.Select(attrs={"class": "field"}),
            "descripcion": forms.Textarea(attrs={"class": "field", "rows": 3}),
            "url": forms.URLInput(attrs={"class": "field"}),
            "miniatura": forms.URLInput(attrs={"class": "field"}),
            "orden": forms.NumberInput(attrs={"class": "field", "min": 0}),
            "publicado": forms.CheckboxInput(attrs={"class": "check"}),
        }


class LibroForm(forms.Form):
    titulo = forms.CharField(label="Título", max_length=220, widget=forms.TextInput(attrs={"class": "field"}))
    autor = forms.CharField(label="Autor", max_length=180, required=False, widget=forms.TextInput(attrs={"class": "field"}))
    descripcion = forms.CharField(label="Descripción", required=False, widget=forms.Textarea(attrs={"class": "field", "rows": 3}))
    orden = forms.IntegerField(label="Orden", min_value=0, initial=0, widget=forms.NumberInput(attrs={"class": "field"}))
    activo = forms.BooleanField(label="Visible para miembros", required=False, initial=True)
    archivo = forms.FileField(label="Archivo PDF", required=False, widget=forms.ClearableFileInput(attrs={"class": "field"}))

    def clean_archivo(self):
        archivo = self.cleaned_data.get("archivo")
        if archivo:
            if archivo.size > 100 * 1024 * 1024:
                raise forms.ValidationError("El archivo no puede superar 100 MB.")
            encabezado = archivo.read(5)
            archivo.seek(0)
            if encabezado != b"%PDF-":
                raise forms.ValidationError("El archivo debe ser un PDF válido.")
        return archivo


class ReunionForm(forms.ModelForm):
    class Meta:
        model = ReunionProgramada
        fields = ("nombre", "descripcion", "frecuencia", "fecha_hora", "lugar", "enlace", "recordatorio_horas", "activa")
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "field"}),
            "descripcion": forms.Textarea(attrs={"class": "field", "rows": 2}),
            "frecuencia": forms.Select(attrs={"class": "field"}),
            "fecha_hora": forms.DateTimeInput(attrs={"class": "field", "type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "lugar": forms.TextInput(attrs={"class": "field"}),
            "enlace": forms.URLInput(attrs={"class": "field"}),
            "recordatorio_horas": forms.NumberInput(attrs={"class": "field", "min": 0}),
            "activa": forms.CheckboxInput(attrs={"class": "check"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha_hora"].input_formats = ["%Y-%m-%dT%H:%M"]


class PlantillaCorreoForm(forms.ModelForm):
    class Meta:
        model = PlantillaCorreo
        fields = ("nombre", "asunto", "contenido", "activa")
        widgets = {
            "nombre": forms.TextInput(attrs={"class": "field"}),
            "asunto": forms.TextInput(attrs={"class": "field"}),
            "contenido": forms.Textarea(attrs={"class": "field", "rows": 8}),
            "activa": forms.CheckboxInput(attrs={"class": "check"}),
        }


class ComunicacionForm(forms.ModelForm):
    class Meta:
        model = Comunicacion
        fields = ("asunto", "mensaje", "destinatarios_todos", "destinatarios")
        widgets = {
            "asunto": forms.TextInput(attrs={"class": "field"}),
            "mensaje": forms.Textarea(attrs={"class": "field", "rows": 8}),
            "destinatarios_todos": forms.CheckboxInput(attrs={"class": "check"}),
            "destinatarios": forms.SelectMultiple(attrs={"class": "field", "size": 8}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        User = get_user_model()
        self.fields["destinatarios"].queryset = User.objects.filter(is_active=True, is_staff=False, is_superuser=False).exclude(email__isnull=True).exclude(email__exact="").order_by("last_name", "first_name", "username")
        self.fields["destinatarios"].required = False
