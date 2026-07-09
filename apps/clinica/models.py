from django.db import models

class CentroMedico(models.Model):
    nombre = models.CharField('Nombre del Centro Médico', max_length=150, unique=True)
    nit = models.CharField('NIT / Código Fiscal', max_length=50, blank=True, null=True)
    direccion = models.TextField('Dirección Física')
    telefono = models.CharField('Teléfono de Contacto', max_length=50)
    email = models.EmailField('Correo Electrónico', blank=True, null=True)
    logo = models.ImageField('Logotipo corporativo', upload_to='logos_clinicas/', blank=True, null=True)
    latitud = models.FloatField('Latitud (Coordenada)', blank=True, null=True)
    longitud = models.FloatField('Longitud (Coordenada)', blank=True, null=True)
    es_principal = models.BooleanField('¿Es sede principal?', default=False)
    activo = models.BooleanField('Activo', default=True)

    class Meta:
        db_table = 'clinica_centros'
        verbose_name = 'Centro Médico'
        verbose_name_plural = 'Centros Médicos'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


class Consultorio(models.Model):
    class TipoConsultorio(models.TextChoices):
        CONSULTA_GENERAL = 'CONSULTA_GENERAL', 'Consulta General'
        ESPECIALIDAD = 'ESPECIALIDAD', 'Consulta de Especialidad'
        TRIAJE = 'TRIAJE', 'Sala de Triaje / Enfermería'
        PROCEDIMIENTOS = 'PROCEDIMIENTOS', 'Sala de Procedimientos'

    centro_medico = models.ForeignKey(CentroMedico, on_delete=models.CASCADE, related_name='consultorios')
    nombre = models.CharField('Nombre / Número de Sala', max_length=100)
    piso = models.IntegerField('Piso / Planta', default=1)
    tipo = models.CharField('Tipo de Consultorio', max_length=30, choices=TipoConsultorio.choices, default=TipoConsultorio.CONSULTA_GENERAL)
    activo = models.BooleanField('Activo', default=True)

    class Meta:
        db_table = 'clinica_salas'
        verbose_name = 'Consultorio / Sala'
        verbose_name_plural = 'Consultorios / Salas'
        unique_together = ('centro_medico', 'nombre')
        ordering = ['centro_medico', 'piso', 'nombre']

    def __str__(self):
        return f"{self.nombre} - Piso {self.piso} ({self.centro_medico.nombre})"
