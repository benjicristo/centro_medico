import re
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.utils import timezone

# Genera un correo provisional único para pacientes sin correo registrado
def generar_email_provisional_paciente(numero_documento=None, exclude_user_id=None):
    ci_clean = re.sub(r'[^0-9a-zA-Z]', '', str(numero_documento or '')).lower()
    if ci_clean:
        base_email = f"paciente{ci_clean}@centroescobar.com"
        qs = CustomUser.objects.filter(email=base_email)
        if exclude_user_id:
            qs = qs.exclude(pk=exclude_user_id)
        if not qs.exists():
            return base_email
        return f"paciente{ci_clean}_{uuid.uuid4().hex[:4]}@centroescobar.com"
    return f"paciente_{uuid.uuid4().hex[:10]}@centroescobar.com"


# Administrador de usuarios personalizados (CustomUserManager)
class CustomUserManager(BaseUserManager):
    def create_user(self, email=None, password=None, **extra_fields):
        role = extra_fields.get('role', CustomUser.Roles.PACIENTE)
        if not email:
            if role == CustomUser.Roles.PACIENTE:
                email = f"paciente_{uuid.uuid4().hex[:10]}@centroescobar.com"
            else:
                raise ValueError('El correo electrónico es obligatorio para personal y administradores')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('role', CustomUser.Roles.ADMIN)
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('El superusuario debe tener is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('El superusuario debe tener is_superuser=True.')

        return self.create_user(email, password, **extra_fields)


# Modelo para las cuentas de usuario de acceso al sistema
class CustomUser(AbstractBaseUser, PermissionsMixin):
    class Roles(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrador'
        RECEPCIONISTA = 'RECEPCIONISTA', 'Recepcionista'
        ENFERMERIA = 'ENFERMERIA', 'Enfermería'
        MEDICO = 'MEDICO', 'Médico'
        PACIENTE = 'PACIENTE', 'Paciente'

    id = models.BigAutoField(primary_key=True, db_column='idUsuario')
    email = models.EmailField('Correo electrónico', unique=True, db_column='email')
    role = models.CharField('Rol del Sistema', max_length=20, choices=Roles.choices, default=Roles.PACIENTE, db_column='rol')
    
    is_active = models.BooleanField('Activo', default=True, db_column='esActivo')
    is_staff = models.BooleanField('Staff', default=False, db_column='esStaff')
    email_verificado = models.BooleanField('¿Correo Verificado?', default=False, db_column='emailVerificado')
    fecha_verificacion_email = models.DateTimeField('Fecha de Verificación de Correo', blank=True, null=True, db_column='fechaVerificacionEmail')
    date_joined = models.DateTimeField('Fecha de registro', default=timezone.now, db_column='fechaRegistro')
    eliminado = models.BooleanField('¿Eliminado lógicamente?', default=False, db_index=True, db_column='eliminado')
    fecha_eliminacion = models.DateTimeField('Fecha y hora de eliminación', blank=True, null=True, db_column='fechaEliminacion')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    class Meta:
        db_table = 'tblUsuario'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        indexes = [
            models.Index(fields=['role', 'eliminado', 'is_active'], name='idx_user_rol_elim_act'),
        ]

    def clean(self):
        super().clean()
        if self.role != self.Roles.PACIENTE and not (self.email or '').strip():
            raise ValidationError({'email': 'El correo electrónico es obligatorio para personal y administradores.'})

    def save(self, *args, **kwargs):
        update_fields = kwargs.get('update_fields')

        if not self.email and self.role == self.Roles.PACIENTE:
            ci = None
            if hasattr(self, 'persona') and self.persona and self.persona.numero_documento:
                ci = self.persona.numero_documento
            self.email = generar_email_provisional_paciente(ci, exclude_user_id=self.pk)

        if self.email:
            self.email = self.email.lower().strip()

        # Si el correo de un usuario existente cambia, invalidar la verificación previa por seguridad
        if self.pk is not None and not self._state.adding and (update_fields is None or 'email' in update_fields):
            old_email = CustomUser.objects.filter(pk=self.pk).values_list('email', flat=True).first()
            if old_email is not None and old_email.lower().strip() != (self.email or '').lower().strip():
                self.email_verificado = False
                self.fecha_verificacion_email = None
                if update_fields is not None:
                    fields_set = set(update_fields)
                    fields_set.update({'email', 'email_verificado', 'fecha_verificacion_email'})
                    kwargs['update_fields'] = list(fields_set)

        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.get_role_display()})"


# Modelo para almacenar los datos personales del personal y pacientes
class Persona(models.Model):
    class TipoDocumento(models.TextChoices):
        CI = 'CI', 'Cédula de Identidad (Bolivia)'
        DNI = 'DNI', 'Documento Nacional de Identidad (DNI)'
        PASAPORTE = 'PASAPORTE', 'Pasaporte'
        CE = 'CE', 'Cédula de Extranjería / Residencia'

    id = models.BigAutoField(primary_key=True, db_column='idPersona')
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='persona', db_column='idUsuario')
    nombres = models.CharField('Nombres', max_length=100, db_column='nombres')
    apellido_paterno = models.CharField('Apellido Paterno', max_length=100, blank=True, null=True, db_column='apellidoPaterno')
    apellido_materno = models.CharField('Apellido Materno', max_length=100, blank=True, null=True, db_column='apellidoMaterno')
    
    tipo_documento = models.CharField('Tipo de Documento', max_length=20, choices=TipoDocumento.choices, default=TipoDocumento.CI, db_column='tipoDocumento')
    numero_documento = models.CharField('Número de Documento', max_length=50, blank=True, null=True, db_column='numeroDocumento')
    expedido_pais = models.CharField('Expedido en / País de Origen', max_length=50, blank=True, null=True, db_column='expedidoPais')
    complemento_doc = models.CharField('Complemento', max_length=10, blank=True, null=True, db_column='complementoDoc')
    
    fecha_nacimiento = models.DateField('Fecha de Nacimiento', blank=True, null=True, db_column='fechaNacimiento')
    genero = models.CharField('Sexo', max_length=1, choices=[('M', 'Masculino'), ('F', 'Femenino')], default='M', db_column='genero')
    
    centro_medico = models.ForeignKey(
        'clinica.CentroMedico',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='personal_asignado',
        verbose_name='Establecimiento / Sede Asignada',
        db_column='idCentroMedico'
    )

    departamento_residencia = models.CharField('Departamento de Residencia', max_length=50, blank=True, null=True, db_column='departamentoResidencia')
    telefono_principal = models.CharField('Teléfono Celular Principal', max_length=30, blank=True, null=True, db_column='telefonoPrincipal')
    telefono_secundario = models.CharField('Teléfono Secundario / WhatsApp', max_length=30, blank=True, null=True, db_column='telefonoSecundario')
    direccion_residencia = models.TextField('Dirección de Residencia', blank=True, null=True, db_column='direccionResidencia')
    latitud_residencia = models.FloatField('Latitud Residencia', blank=True, null=True, db_column='latitudResidencia')
    longitud_residencia = models.FloatField('Longitud Residencia', blank=True, null=True, db_column='longitudResidencia')

    foto_perfil = models.ImageField('Foto de Perfil', upload_to='personal/fotos/', blank=True, null=True, db_column='fotoPerfil')
    firma_digital = models.TextField('Firma Digital / Manuscrita (Base64)', blank=True, null=True, db_column='firmaDigital')
    fecha_aceptacion_confidencialidad = models.DateTimeField('Fecha de Firma de Confidencialidad', blank=True, null=True, db_column='fechaAceptacionConfidencialidad')

    class Meta:
        db_table = 'tblPersona'
        verbose_name = 'Persona / Personal'
        verbose_name_plural = 'Personas / Personal'
        constraints = [
            models.UniqueConstraint(
                fields=['tipo_documento', 'numero_documento', 'complemento_doc'],
                name='uq_persona_documento',
            ),
        ]
        indexes = [
            models.Index(fields=['numero_documento'], name='idx_persona_num_doc'),
        ]

    def clean(self):
        super().clean()
        if self.fecha_nacimiento and self.fecha_nacimiento > timezone.localdate():
            raise ValidationError({'fecha_nacimiento': 'La fecha de nacimiento no puede ser una fecha futura.'})
        if self.numero_documento:
            doc = self.numero_documento.strip()
            if not re.match(r'^[0-9A-Za-z\-]+$', doc):
                raise ValidationError({'numero_documento': 'El número de documento contiene caracteres no válidos.'})

    def save(self, *args, **kwargs):
        if self.foto_perfil and hasattr(self.foto_perfil, 'file'):
            from django.core.files.uploadedfile import UploadedFile
            # Procesar únicamente si es un archivo recién subido en la petición (UploadedFile)
            # para evitar re-comprimir y degradar la imagen existente en cada guardado de texto
            if isinstance(self.foto_perfil.file, UploadedFile):
                try:
                    from PIL import Image
                    import io
                    from django.core.files.base import ContentFile

                    img = Image.open(self.foto_perfil)
                    if img.mode in ('RGBA', 'P'):
                        img = img.convert('RGB')
                    
                    img.thumbnail((500, 500), Image.Resampling.LANCZOS)
                    
                    output = io.BytesIO()
                    img.save(output, format='WEBP', quality=85)
                    output.seek(0)
                    
                    new_filename = f"{self.user.id if self.user_id else 'persona'}_perfil.webp"
                    self.foto_perfil = ContentFile(output.read(), name=new_filename)
                except Exception as e:
                    print(f"Error optimizando imagen de perfil: {e}")

        if self.firma_digital:
            if self.firma_digital.startswith('data:image'):
                try:
                    import base64
                    import os
                    import glob
                    import time
                    from django.conf import settings

                    header, data = self.firma_digital.split(';base64,')
                    ext = header.split('/')[-1].split('+')[0]
                    if ext == 'jpeg': ext = 'jpg'
                    
                    firmas_dir = os.path.join(settings.MEDIA_ROOT, 'personal', 'firmas')
                    os.makedirs(firmas_dir, exist_ok=True)
                    
                    uid = self.user_id or self.pk or 'persona'
                    
                    # Eliminar firmas previas del usuario para evitar acumular archivos y forzar refresco
                    for old_file in glob.glob(os.path.join(firmas_dir, f"{uid}_firma_*.*")):
                        try:
                            os.remove(old_file)
                        except Exception:
                            pass

                    timestamp = int(time.time())
                    filename = f"{uid}_firma_{timestamp}.{ext}"
                    filepath = os.path.join(firmas_dir, filename)
                    
                    with open(filepath, 'wb') as f:
                        f.write(base64.b64decode(data))
                        
                    self.firma_digital = f"{settings.MEDIA_URL}personal/firmas/{filename}"
                except Exception as e:
                    print(f"Error procesando archivo físico de firma: {e}")

            if not self.fecha_aceptacion_confidencialidad:
                self.fecha_aceptacion_confidencialidad = timezone.now()

        super().save(*args, **kwargs)

    def get_nombre_completo(self):
        clean_nombres = (self.nombres or '').replace('|', '').strip()
        pat = (self.apellido_paterno or '').replace('|', '').strip()
        mat = (self.apellido_materno or '').replace('|', '').strip()
        
        apellidos = f"{pat} {mat}".strip()
        if apellidos and clean_nombres:
            return f"{apellidos} {clean_nombres}".strip()
        return f"{apellidos}{clean_nombres}".strip()

    def get_documento_formateado(self):
        doc_str = self.numero_documento or 'Sin documento'
        if self.tipo_documento == 'CI':
            comp = f"-{self.complemento_doc}" if self.complemento_doc else ""
            exp = f" {self.expedido_pais}" if self.expedido_pais else ""
            return f"CI {doc_str}{comp}{exp}"
        return f"{self.get_tipo_documento_display()} {doc_str} ({self.expedido_pais or 'Extranjero'})"

    def get_porcentaje_completitud(self):
        total = 0
        if self.nombres: total += 10
        if self.numero_documento: total += 10
        if self.telefono_principal: total += 10
        if self.direccion_residencia: total += 10
        if self.centro_medico_id: total += 20
        if self.fecha_aceptacion_confidencialidad or self.firma_digital: total += 20
        if self.foto_perfil: total += 10
        if hasattr(self, 'contacto_emergencia') and self.contacto_emergencia and self.contacto_emergencia.nombres:
            total += 10
        return min(total, 100)

    def __str__(self):
        return f"{self.get_nombre_completo()} - {self.user.get_role_display()}"


# Modelo para registrar el contacto de emergencia del personal (3FN)
class ContactoEmergencia(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idContactoEmergencia')
    persona = models.OneToOneField(Persona, on_delete=models.CASCADE, related_name='contacto_emergencia', db_column='idPersona')
    nombres = models.CharField('Nombres del Contacto', max_length=100, db_column='nombres')
    apellido_paterno = models.CharField('Apellido Paterno Contacto', max_length=100, blank=True, null=True, db_column='apellidoPaterno')
    apellido_materno = models.CharField('Apellido Materno Contacto', max_length=100, blank=True, null=True, db_column='apellidoMaterno')
    parentesco = models.CharField('Parentesco / Relación', max_length=50, blank=True, null=True, db_column='parentesco')
    telefono = models.CharField('Teléfono de Emergencia', max_length=30, blank=True, null=True, db_column='telefono')

    class Meta:
        db_table = 'tblContactoEmergencia'
        verbose_name = 'Contacto de Emergencia'
        verbose_name_plural = 'Contactos de Emergencia'

    def get_nombre_completo(self):
        return f"{self.nombres} {self.apellido_paterno or ''} {self.apellido_materno or ''}".strip()

    def __str__(self):
        return f"{self.get_nombre_completo()} ({self.parentesco or 'Contacto'}) - {self.telefono}"


class PreferenciaUsuario(models.Model):
    """Preferencias personales de notificaciones y experiencia de usuario por cuenta."""

    id = models.BigAutoField(primary_key=True, db_column='idPreferencia')
    user = models.OneToOneField(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='preferencias',
        db_column='idUsuario',
    )
    notificar_correo_citas = models.BooleanField(
        'Recordatorios y comprobantes de citas por correo',
        default=True,
        db_column='notificarCorreoCitas',
    )
    notificar_campanas = models.BooleanField(
        'Avisos institucionales y campañas de salud',
        default=True,
        db_column='notificarCampanas',
    )
    alertas_sonoras = models.BooleanField(
        'Alertas sonoras en pantalla y sala',
        default=True,
        db_column='alertasSonoras',
    )
    resumen_diario = models.BooleanField(
        'Resumen diario de agenda por correo',
        default=False,
        db_column='resumenDiario',
    )
    tours_completados = models.JSONField(
        'Recorridos Interactivos Completados',
        default=dict,
        blank=True,
        db_column='toursCompletados',
    )
    mostrar_guias_auto = models.BooleanField(
        'Mostrar guías interactivas automáticamente',
        default=True,
        db_column='mostrarGuiasAuto',
    )
    fecha_actualizacion = models.DateTimeField(auto_now=True, db_column='fechaActualizacion')

    class Meta:
        db_table = 'tblPreferenciaUsuario'
        verbose_name = 'Preferencia de Usuario'
        verbose_name_plural = 'Preferencias de Usuarios'

    @classmethod
    def obtener_para_usuario(cls, user):
        preferencia, _ = cls.objects.get_or_create(user=user)
        return preferencia

    def __str__(self):
        return f"Preferencias de {self.user.email}"


class NotificacionUsuario(models.Model):
    """Bandeja personal de notificaciones del sistema (fichas emitidas, recordatorios y estado de citas)."""

    class Tipos(models.TextChoices):
        FICHA = 'FICHA', 'Ficha Generada'
        RECORDATORIO = 'RECORDATORIO', 'Recordatorio de Cita'
        EXPIRADA = 'EXPIRADA', 'Cita Expirada'
        CITA = 'CITA', 'Estado de Cita'
        SISTEMA = 'SISTEMA', 'Aviso del Sistema'

    id = models.BigAutoField(primary_key=True, db_column='idNotificacionUsuario')
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='notificaciones',
        db_column='idUsuario',
    )
    tipo = models.CharField(
        'Tipo',
        max_length=20,
        choices=Tipos.choices,
        default=Tipos.SISTEMA,
        db_column='tipo',
    )
    titulo = models.CharField('Título', max_length=160, db_column='titulo')
    mensaje = models.TextField('Mensaje', db_column='mensaje')
    codigo_referencia = models.CharField(
        'Código de Referencia',
        max_length=100,
        blank=True,
        null=True,
        db_index=True,
        db_column='codigoReferencia',
    )
    url_accion = models.CharField(
        'Enlace de Acción',
        max_length=255,
        blank=True,
        null=True,
        db_column='urlAccion',
    )
    leida = models.BooleanField('Leída', default=False, db_index=True, db_column='leida')
    fecha_creacion = models.DateTimeField(
        'Fecha de Creación',
        default=timezone.now,
        db_index=True,
        db_column='fechaCreacion',
    )
    fecha_lectura = models.DateTimeField(
        'Fecha de Lectura',
        blank=True,
        null=True,
        db_column='fechaLectura',
    )

    class Meta:
        db_table = 'tblNotificacionUsuario'
        verbose_name = 'Notificación de Usuario'
        verbose_name_plural = 'Notificaciones de Usuarios'
        ordering = ['-fecha_creacion']
        indexes = [
            models.Index(fields=['user', 'leida', '-fecha_creacion'], name='idx_notif_user_leida_fecha'),
        ]

    def marcar_leida(self):
        if not self.leida:
            self.leida = True
            self.fecha_lectura = timezone.now()
            self.save(update_fields=['leida', 'fecha_lectura'])

    def __str__(self):
        return f"[{self.tipo}] {self.user.email}: {self.titulo}"

