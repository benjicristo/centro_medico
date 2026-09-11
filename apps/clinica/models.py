from django.db import models

# Modelo para registrar los centros médicos y sedes
class CentroMedico(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idCentroMedico')
    nombre = models.CharField('Nombre del Centro Médico', max_length=150, unique=True, db_column='nombre')
    nit = models.CharField('NIT / Código Fiscal', max_length=50, blank=True, null=True, db_column='nit')
    direccion = models.TextField('Dirección Física', db_column='direccion')
    telefono = models.CharField('Teléfono de Contacto', max_length=50, db_column='telefono')
    email = models.EmailField('Correo Electrónico', blank=True, null=True, db_column='email')
    logo = models.ImageField('Logotipo corporativo', upload_to='logos_clinicas/', blank=True, null=True, db_column='logo')
    latitud = models.FloatField('Latitud (Coordenada)', blank=True, null=True, db_column='latitud')
    longitud = models.FloatField('Longitud (Coordenada)', blank=True, null=True, db_column='longitud')
    es_principal = models.BooleanField('¿Es sede principal?', default=False, db_column='esPrincipal')
    activo = models.BooleanField('Activo', default=True, db_column='activo')

    class Meta:
        db_table = 'tblCentroMedico'
        verbose_name = 'Centro Médico'
        verbose_name_plural = 'Centros Médicos'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


# Modelo para configurar los encabezados de los reportes impresos (Sin duplicación de datos de Centro Médico)
class ReportHeaderConfig(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idReporteConfiguracion')
    centro_medico = models.ForeignKey(
        CentroMedico,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='report_configs',
        verbose_name='Centro Médico Asociado',
        db_column='idCentroMedico'
    )
    titulo = models.CharField('Título Principal', max_length=150, default='CENTRO MÉDICO', db_column='titulo')
    subtitulo = models.CharField('Subtítulo / Eslogan', max_length=200, default='Gestión de Salud Integral de Excelencia', db_column='subtitulo')
    mostrar_logo = models.BooleanField('¿Mostrar logotipo?', default=True, db_column='mostrarLogo')
    mostrar_sede = models.BooleanField('¿Mostrar nombre de la Sede/Subsede activa?', default=True, db_column='mostrarSede')
    mostrar_fecha = models.BooleanField('¿Mostrar fecha y hora de emisión?', default=True, db_column='mostrarFecha')
    usar_color_tema = models.BooleanField('¿Usar color del tema activo en reportes?', default=False, db_column='usarColorTema')

    class Meta:
        db_table = 'tblReporteConfiguracion'
        verbose_name = 'Configuración de Reporte'
        verbose_name_plural = 'Configuraciones de Reporte'

    def __str__(self):
        return f"Configuración de Reporte: {self.titulo}"

    @classmethod
    def get_solo(cls):
        obj, created = cls.objects.get_or_create(id=1)
        return obj


# Modelo para registrar los consultorios médicos
class Consultorio(models.Model):
    class TipoConsultorio(models.TextChoices):
        CONSULTA_GENERAL = 'CONSULTA_GENERAL', 'Consulta General'
        ESPECIALIDAD = 'ESPECIALIDAD', 'Consulta de Especialidad'
        TRIAJE = 'TRIAJE', 'Sala de Triaje / Enfermería'
        PROCEDIMIENTOS = 'PROCEDIMIENTOS', 'Sala de Procedimientos'

    id = models.BigAutoField(primary_key=True, db_column='idConsultorio')
    centro_medico = models.ForeignKey(CentroMedico, on_delete=models.CASCADE, related_name='consultorios', db_column='idCentroMedico')
    nombre = models.CharField('Nombre / Número de Sala', max_length=100, db_column='nombre')
    piso = models.IntegerField('Piso / Planta', default=1, db_column='piso')
    tipo = models.CharField('Tipo de Consultorio', max_length=30, choices=TipoConsultorio.choices, default=TipoConsultorio.CONSULTA_GENERAL, db_column='tipo')
    activo = models.BooleanField('Activo', default=True, db_column='activo')

    class Meta:
        db_table = 'tblConsultorio'
        verbose_name = 'Consultorio / Sala'
        verbose_name_plural = 'Consultorios / Salas'
        unique_together = ('centro_medico', 'nombre')
        ordering = ['centro_medico', 'piso', 'nombre']

    def __str__(self):
        return f"{self.nombre} - Piso {self.piso} ({self.centro_medico.nombre})"
