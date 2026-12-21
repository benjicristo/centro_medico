import secrets
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone


class ConsultaMedica(models.Model):
    """
    Registro clínico de atención ambulatoria asociada 1:1 a una cita médica.
    Permite guardado como borrador (manteniendo EN_ATENCION) o finalización (ATENDIDA).
    """

    id = models.BigAutoField(primary_key=True, db_column='idConsultaMedica')
    cita = models.OneToOneField(
        'clinica.CitaMedica',
        on_delete=models.PROTECT,
        related_name='consulta_medica',
        verbose_name='Cita Médica',
        db_column='idCitaMedica',
    )
    medico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='consultas_medicas',
        verbose_name='Médico Tratante',
        db_column='idUsuarioMedico',
    )

    motivo_consulta = models.TextField(
        'Motivo de Consulta',
        blank=True,
        default='',
        db_column='motivoConsulta',
    )
    anamnesis = models.TextField(
        'Enfermedad Actual / Anamnesis',
        blank=True,
        default='',
        db_column='anamnesis',
    )
    escala_dolor_eva = models.PositiveSmallIntegerField(
        'Escala Visual Analógica de Dolor (EVA 1-10)',
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(10)],
        db_column='escalaDolorEva',
    )
    examen_fisico = models.TextField(
        'Examen Físico',
        blank=True,
        default='',
        db_column='examenFisico',
    )
    diagnostico = models.TextField(
        'Diagnóstico Clínico',
        blank=True,
        default='',
        db_column='diagnostico',
    )
    indicaciones = models.TextField(
        'Indicaciones y Plan de Manejo',
        blank=True,
        default='',
        db_column='indicaciones',
    )
    observaciones = models.TextField(
        'Observaciones Médicas',
        blank=True,
        default='',
        db_column='observaciones',
    )
    es_borrador = models.BooleanField(
        '¿Guardado como Borrador?',
        default=False,
        db_column='esBorrador',
    )

    fecha_atencion = models.DateTimeField(
        'Fecha y Hora de Atención',
        auto_now_add=True,
        db_column='fechaAtencion',
    )
    fecha_actualizacion = models.DateTimeField(
        'Última Actualización',
        auto_now=True,
        db_column='fechaActualizacion',
    )

    class Meta:
        db_table = 'tblConsultaMedica'
        verbose_name = 'Consulta Médica'
        verbose_name_plural = 'Consultas Médicas'
        ordering = ['-fecha_atencion']
        indexes = [
            models.Index(fields=['-fecha_atencion'], name='idx_cons_fecha_aten'),
            models.Index(fields=['medico', '-fecha_atencion'], name='idx_cons_med_fecha'),
        ]

    def __str__(self):
        ficha = f"#{self.cita.numero_ficha:02d}" if self.cita_id else "S/F"
        estado = 'Borrador' if self.es_borrador else 'Finalizada'
        return f"Consulta Ficha {ficha} ({estado})"


class RecetaDigital(models.Model):
    """
    Prescripción médica digital vinculada 1:1 a una ConsultaMedica.
    Genera un código único institucional REC-YYYYMMDD-XXXXXX para descarga y trazabilidad en PDF.
    """

    id = models.BigAutoField(primary_key=True, db_column='idRecetaDigital')
    consulta = models.OneToOneField(
        ConsultaMedica,
        on_delete=models.PROTECT,
        related_name='receta_digital',
        verbose_name='Consulta Médica',
        db_column='idConsultaMedica',
    )
    codigo_receta = models.CharField(
        'Código Único de Receta',
        max_length=30,
        unique=True,
        blank=True,
        db_column='codigoReceta',
    )
    indicaciones_generales = models.TextField(
        'Indicaciones Generales de la Receta',
        blank=True,
        default='',
        db_column='indicacionesGenerales',
    )
    fecha_emision = models.DateTimeField(
        'Fecha y Hora de Emisión',
        auto_now_add=True,
        db_column='fechaEmision',
    )

    class Meta:
        db_table = 'tblRecetaDigital'
        verbose_name = 'Receta Digital'
        verbose_name_plural = 'Recetas Digitales'
        ordering = ['-fecha_emision']
        indexes = [
            models.Index(fields=['codigo_receta'], name='idx_receta_codigo'),
        ]

    def save(self, *args, **kwargs):
        if not self.codigo_receta:
            fecha_part = timezone.localdate().strftime('%Y%m%d')
            for _ in range(10):
                candidato = f"REC-{fecha_part}-{secrets.token_hex(3).upper()}"
                if not RecetaDigital.objects.filter(codigo_receta=candidato).exists():
                    self.codigo_receta = candidato
                    break
            else:
                self.codigo_receta = f"REC-{fecha_part}-{secrets.token_hex(4).upper()}"[:30]
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Receta {self.codigo_receta}"


class DetalleReceta(models.Model):
    """
    Línea individual de prescripción (medicamento, concentración, posología y cantidad)
    normalizada en 3FN para una RecetaDigital.
    """

    id = models.BigAutoField(primary_key=True, db_column='idDetalleReceta')
    receta = models.ForeignKey(
        RecetaDigital,
        on_delete=models.CASCADE,
        related_name='detalles',
        verbose_name='Receta Digital',
        db_column='idRecetaDigital',
    )
    medicamento = models.CharField(
        'Medicamento',
        max_length=150,
        db_column='medicamento',
    )
    concentracion = models.CharField(
        'Concentración / Presentación',
        max_length=80,
        blank=True,
        default='',
        db_column='concentracion',
    )
    dosis = models.CharField(
        'Dosis',
        max_length=80,
        db_column='dosis',
    )
    frecuencia = models.CharField(
        'Frecuencia',
        max_length=80,
        db_column='frecuencia',
    )
    duracion = models.CharField(
        'Duración',
        max_length=80,
        blank=True,
        default='',
        db_column='duracion',
    )
    cantidad = models.PositiveSmallIntegerField(
        'Cantidad',
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(999)],
        db_column='cantidad',
    )
    orden = models.PositiveSmallIntegerField(
        'Orden de Impresión',
        default=1,
        db_column='orden',
    )

    class Meta:
        db_table = 'tblDetalleReceta'
        verbose_name = 'Detalle de Receta'
        verbose_name_plural = 'Detalles de Receta'
        ordering = ['orden', 'id']

    def __str__(self):
        return f"{self.medicamento} {self.concentracion}".strip()
