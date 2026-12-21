from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


class RegistroTriaje(models.Model):
    """
    Registro clínico de constantes vitales, antropometría y priorización por
    lógica difusa (Mamdani calibrado a la altura de El Alto) realizado en Enfermería.
    """

    class NivelesPrioridad(models.TextChoices):
        NORMAL = 'NORMAL', 'Normal'
        PREFERENTE = 'PREFERENTE', 'Preferente'
        URGENTE = 'URGENTE', 'Urgente'

    id = models.BigAutoField(primary_key=True, db_column='idRegistroTriaje')
    cita = models.OneToOneField(
        'clinica.CitaMedica',
        on_delete=models.PROTECT,
        related_name='registro_triaje',
        verbose_name='Cita Médica',
        db_column='idCitaMedica',
    )
    enfermero = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='triajes_registrados',
        verbose_name='Personal de Enfermería',
        db_column='idUsuarioEnfermero',
    )

    # Constantes vitales (medidas manualmente por Enfermería)
    presion_sistolica = models.PositiveSmallIntegerField(
        'Presión Arterial Sistólica (mmHg)',
        validators=[MinValueValidator(50), MaxValueValidator(260)],
        db_column='presionSistolica',
    )
    presion_diastolica = models.PositiveSmallIntegerField(
        'Presión Arterial Diastólica (mmHg)',
        validators=[MinValueValidator(30), MaxValueValidator(180)],
        db_column='presionDiastolica',
    )
    frecuencia_cardiaca = models.PositiveSmallIntegerField(
        'Frecuencia Cardíaca (lpm)',
        validators=[MinValueValidator(30), MaxValueValidator(220)],
        db_column='frecuenciaCardiaca',
    )
    frecuencia_respiratoria = models.PositiveSmallIntegerField(
        'Frecuencia Respiratoria (rpm)',
        validators=[MinValueValidator(6), MaxValueValidator(60)],
        db_column='frecuenciaRespiratoria',
    )
    temperatura = models.DecimalField(
        'Temperatura Corporal (°C)',
        max_digits=4,
        decimal_places=1,
        validators=[MinValueValidator(Decimal('32.0')), MaxValueValidator(Decimal('43.0'))],
        db_column='temperatura',
    )
    saturacion_oxigeno = models.PositiveSmallIntegerField(
        'Saturación de Oxígeno SpO2 (%)',
        validators=[MinValueValidator(50), MaxValueValidator(100)],
        db_column='saturacionOxigeno',
    )

    # Antropometría básica (opcional)
    peso_kg = models.DecimalField(
        'Peso (kg)',
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('1.00')), MaxValueValidator(Decimal('350.00'))],
        db_column='pesoKg',
    )
    talla_cm = models.DecimalField(
        'Talla (cm)',
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('30.00')), MaxValueValidator(Decimal('250.00'))],
        db_column='tallaCm',
    )

    # Alcance etario y resultado de inferencia difusa / prioridad final
    edad_paciente = models.PositiveSmallIntegerField(
        'Edad al Momento del Triaje',
        null=True,
        blank=True,
        db_column='edadPaciente',
    )
    es_menor_edad = models.BooleanField(
        'Paciente Menor de 18 Años',
        default=False,
        db_column='esMenorEdad',
    )
    prioridad_manual = models.BooleanField(
        'Prioridad Asignada / Ajustada Manualmente',
        default=False,
        db_column='prioridadManual',
    )
    alerta_diastolica = models.BooleanField(
        'Alerta Diastólica (PAD < 60 o >= 90 mmHg)',
        default=False,
        db_column='alertaDiastolica',
    )
    puntaje_difuso = models.DecimalField(
        'Puntaje Difuso (z* 0-100)',
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        db_column='puntajeDifuso',
    )
    nivel_sugerido_motor = models.CharField(
        'Nivel Sugerido por Motor Difuso',
        max_length=20,
        choices=NivelesPrioridad.choices,
        null=True,
        blank=True,
        db_column='nivelSugeridoMotor',
    )
    nivel_prioridad = models.CharField(
        'Nivel de Prioridad Final',
        max_length=20,
        choices=NivelesPrioridad.choices,
        default=NivelesPrioridad.NORMAL,
        db_column='nivelPrioridad',
    )
    motivo_ajuste_manual = models.CharField(
        'Justificación de Ajuste Manual',
        max_length=255,
        blank=True,
        default='',
        db_column='motivoAjusteManual',
    )
    observaciones = models.TextField(
        'Observaciones de Enfermería',
        blank=True,
        default='',
        db_column='observaciones',
    )

    fecha_registro = models.DateTimeField('Fecha y Hora de Triaje', auto_now_add=True, db_column='fechaRegistro')
    fecha_actualizacion = models.DateTimeField('Última Actualización', auto_now=True, db_column='fechaActualizacion')

    class Meta:
        db_table = 'tblRegistroTriaje'
        verbose_name = 'Registro de Triaje'
        verbose_name_plural = 'Registros de Triaje'
        ordering = ['-fecha_registro']
        indexes = [
            models.Index(fields=['nivel_prioridad', '-puntaje_difuso'], name='idx_triaje_prio_puntaje'),
            models.Index(fields=['-fecha_registro'], name='idx_triaje_fecha_reg'),
        ]

    @property
    def imc(self):
        """Calcula el Índice de Masa Corporal (kg/m²) redondeado a 1 decimal."""
        if not self.peso_kg or not self.talla_cm or self.talla_cm <= 0:
            return None
        talla_m = Decimal(self.talla_cm) / Decimal('100')
        valor = Decimal(self.peso_kg) / (talla_m * talla_m)
        return float(valor.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))

    def clean(self):
        super().clean()
        if (
            self.presion_sistolica is not None
            and self.presion_diastolica is not None
            and self.presion_sistolica <= self.presion_diastolica
        ):
            raise ValidationError({
                'presion_sistolica': 'La presión sistólica debe ser mayor que la presión diastólica.'
            })

    def __str__(self):
        ficha = f"#{self.cita.numero_ficha:02d}" if self.cita_id else "S/F"
        return f"Triaje Ficha {ficha} - {self.get_nivel_prioridad_display()} (z*={self.puntaje_difuso})"
