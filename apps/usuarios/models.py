import uuid
from django.db import models
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.utils import timezone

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

class CustomUser(AbstractBaseUser, PermissionsMixin):
    class Roles(models.TextChoices):
        ADMIN = 'ADMIN', 'Administrador'
        RECEPCIONISTA = 'RECEPCIONISTA', 'Recepcionista'
        ENFERMERIA = 'ENFERMERIA', 'Enfermería'
        MEDICO = 'MEDICO', 'Médico'
        FARMACEUTICO = 'FARMACEUTICO', 'Farmacéutico'
        PACIENTE = 'PACIENTE', 'Paciente'

    email = models.EmailField('Correo electrónico', unique=True)
    phone = models.CharField('Celular/Contacto', max_length=20, blank=True, null=True)
    role = models.CharField('Rol del Sistema', max_length=20, choices=Roles.choices, default=Roles.PACIENTE)
    ci = models.CharField('Cédula de Identidad', max_length=30, blank=True, null=True, unique=True)
    
    is_active = models.BooleanField('Activo', default=True)
    is_staff = models.BooleanField('Staff', default=False)
    date_joined = models.DateTimeField('Fecha de registro', default=timezone.now)

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = []

    objects = CustomUserManager()

    class Meta:
        db_table = 'seguridad_usuarios'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def save(self, *args, **kwargs):
        # Lógica de asignación de correo temporal si se trata de un paciente sin email
        if not self.email and self.role == self.Roles.PACIENTE:
            if self.ci:
                self.email = f"paciente_{self.ci}@centroescobar.com"
            else:
                self.email = f"paciente_{uuid.uuid4().hex[:10]}@centroescobar.com"
        
        # Normalizar email antes de guardar si existe
        if self.email:
            self.email = self.email.lower()
            
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.get_role_display()})"

class Persona(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='persona')
    nombres = models.CharField('Nombres', max_length=100)
    apellido_paterno = models.CharField('Apellido Paterno', max_length=100, blank=True, null=True)
    apellido_materno = models.CharField('Apellido Materno', max_length=100, blank=True, null=True)
    ci = models.CharField('Cédula de Identidad', max_length=30, unique=True)
    fecha_nacimiento = models.DateField('Fecha de Nacimiento', blank=True, null=True)
    genero = models.CharField('Género', max_length=1, choices=[('M', 'Masculino'), ('F', 'Femenino'), ('O', 'Otro')], default='M')

    class Meta:
        db_table = 'seguridad_personas'
        verbose_name = 'Persona'
        verbose_name_plural = 'Personas'

    def __str__(self):
        return f"{self.nombres} {self.apellido_paterno or ''} {self.apellido_materno or ''}".strip()
