import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.utils import timezone

# Administrador de usuarios personalizados (CustomUserManager)
class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('El correo electrónico es obligatorio')
        email = self.normalize_email(email)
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
        FARMACEUTICO = 'FARMACEUTICO', 'Farmacéutico'
        PACIENTE = 'PACIENTE', 'Paciente'

    id = models.BigAutoField(primary_key=True, db_column='idUsuario')
    email = models.EmailField('Correo electrónico', unique=True, db_column='email')
    phone = models.CharField('Celular/Contacto', max_length=20, blank=True, null=True, db_column='telefono')
    role = models.CharField('Rol del Sistema', max_length=20, choices=Roles.choices, default=Roles.PACIENTE, db_column='rol')
    
    is_active = models.BooleanField('Activo', default=True, db_column='esActivo')
    is_staff = models.BooleanField('Staff', default=False, db_column='esStaff')
    date_joined = models.DateTimeField('Fecha de registro', default=timezone.now, db_column='fechaRegistro')

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    class Meta:
        db_table = 'tblUsuario'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def save(self, *args, **kwargs):
        if not self.email and self.role == self.Roles.PACIENTE:
            self.email = f"paciente_{uuid.uuid4().hex[:10]}@centroescobar.com"
        
        if self.email:
            self.email = self.email.lower()
            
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

    def save(self, *args, **kwargs):
        if self.foto_perfil and hasattr(self.foto_perfil, 'file'):
            try:
                from PIL import Image
                import io
                from django.core.files.base import ContentFile

                img = Image.open(self.foto_perfil)
                if img.mode in ('RGBA', 'P'):
                    img = img.convert('RGB')
                
                img.thumbnail((800, 800), Image.Resampling.LANCZOS)
                
                output = io.BytesIO()
                img.save(output, format='JPEG', quality=85, optimize=True)
                output.seek(0)
                
                new_filename = f"{self.user.id if self.user_id else 'persona'}_perfil.jpg"
                self.foto_perfil = ContentFile(output.read(), name=new_filename)
            except Exception as e:
                print(f"Error optimizando imagen de perfil: {e}")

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
        if self.telefono_principal or (self.user and self.user.phone): total += 10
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
