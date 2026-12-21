import re
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F
from django.conf import settings

# Modelo para registrar los centros médicos y sedes
class CentroMedico(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idCentroMedico')
    nombre = models.CharField('Nombre del Centro Médico', max_length=150, unique=True, db_column='nombre')
    nit = models.CharField('NIT / Código Fiscal', max_length=50, blank=True, null=True, db_column='nit')
    direccion = models.TextField('Dirección Física', db_column='direccion')
    email = models.EmailField('Correo Electrónico', blank=True, null=True, db_column='email')
    logo = models.ImageField('Logotipo corporativo', upload_to='logos_clinicas/', blank=True, null=True, db_column='logo')
    latitud = models.FloatField('Latitud (Coordenada)', blank=True, null=True, db_column='latitud')
    longitud = models.FloatField('Longitud (Coordenada)', blank=True, null=True, db_column='longitud')
    numero_pisos = models.PositiveSmallIntegerField('Número de Pisos / Plantas', default=1, db_column='numeroPisos')
    total_salas = models.PositiveSmallIntegerField('Capacidad Total de Salas / Consultorios', default=10, db_column='totalSalas')
    fecha_creacion = models.DateField('Fecha de Creación / Fundación', blank=True, null=True, db_column='fechaCreacion')
    es_principal = models.BooleanField('¿Es sede principal?', default=False, db_column='esPrincipal')
    activo = models.BooleanField('Activo', default=True, db_column='activo')
    eliminado = models.BooleanField('¿Eliminado lógicamente?', default=False, db_index=True, db_column='eliminado')
    fecha_eliminacion = models.DateTimeField('Fecha y hora de eliminación', blank=True, null=True, db_column='fechaEliminacion')

    class Meta:
        db_table = 'tblCentroMedico'
        verbose_name = 'Centro Médico'
        verbose_name_plural = 'Centros Médicos'
        ordering = ['nombre']

    @property
    def telefono(self):
        """
        Retorna los teléfonos normalizados de la sede concatenados para compatibilidad de lectura.
        """
        tels = list(self.telefonos.all())
        return "; ".join(t.numero for t in tels if t.numero)

    def __str__(self):
        return self.nombre

    def obtener_pisos_estructura(self):
        """Retorna la estructura de pisos/niveles configurados para el editor 2D y validaciones."""
        pisos = list(self.pisos_config.all().order_by('numero_piso'))
        if pisos:
            return [
                {
                    'numero_piso': p.numero_piso,
                    'nombre': p.nombre or ('Planta Baja' if p.numero_piso == 0 else f'Piso {p.numero_piso}'),
                    'habilitado': p.habilitado,
                    'cantidad_salas': p.cantidad_salas,
                }
                for p in pisos
            ]
        # Fallback compatible para sedes sin configuración detallada
        n_pisos = max(int(self.numero_pisos or 1), 1)
        total = max(int(self.total_salas or 1), 1)
        base, resto = divmod(total, n_pisos)
        estructura = []
        for idx in range(n_pisos):
            estructura.append({
                'numero_piso': idx,
                'nombre': 'Planta Baja' if idx == 0 else f'Piso {idx}',
                'habilitado': True,
                'cantidad_salas': base + (1 if idx < resto else 0),
            })
        return estructura

    def sincronizar_totales_desde_pisos(self, save=True):
        """Recalcula numero_pisos y total_salas en base a los niveles habilitados."""
        habilitados = list(self.pisos_config.filter(habilitado=True).order_by('numero_piso'))
        if not habilitados:
            return
        self.numero_pisos = len(habilitados)
        self.total_salas = max(sum(p.cantidad_salas for p in habilitados), 1)
        if save:
            CentroMedico.objects.filter(pk=self.pk).update(
                numero_pisos=self.numero_pisos,
                total_salas=self.total_salas,
            )


# Modelo normalizado (3FN) para la estructura de pisos/niveles y salas por piso de cada establecimiento
class PisoEstablecimiento(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idPisoEstablecimiento')
    centro_medico = models.ForeignKey(
        CentroMedico,
        on_delete=models.CASCADE,
        related_name='pisos_config',
        verbose_name='Centro Médico',
        db_column='idCentroMedico',
    )
    numero_piso = models.PositiveSmallIntegerField('Número de Piso / Nivel', default=0, db_column='numeroPiso')
    nombre = models.CharField('Nombre del Nivel', max_length=60, blank=True, db_column='nombre')
    habilitado = models.BooleanField('¿Habilitado para el establecimiento?', default=True, db_column='habilitado')
    cantidad_salas = models.PositiveSmallIntegerField('Cantidad de Salas / Habitaciones', default=0, db_column='cantidadSalas')

    class Meta:
        db_table = 'tblPisoEstablecimiento'
        verbose_name = 'Piso de Establecimiento'
        verbose_name_plural = 'Pisos de Establecimientos'
        unique_together = ('centro_medico', 'numero_piso')
        ordering = ['centro_medico', 'numero_piso']

    def save(self, *args, **kwargs):
        if not (self.nombre or '').strip():
            self.nombre = 'Planta Baja' if self.numero_piso == 0 else f'Piso {self.numero_piso}'
        if not self.habilitado:
            self.cantidad_salas = 0
        super().save(*args, **kwargs)

    def __str__(self):
        estado = f'{self.cantidad_salas} salas' if self.habilitado else 'No habilitado'
        return f"{self.nombre} ({estado}) - {self.centro_medico.nombre}"


# Modelo normalizado (1FN) para los teléfonos de cada centro médico / sede
class CentroMedicoTelefono(models.Model):
    class Tipos(models.TextChoices):
        PRINCIPAL = 'PRINCIPAL', 'Principal'
        URGENCIAS = 'URGENCIAS', 'Urgencias'
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        FIJO = 'FIJO', 'Fijo'
        SECUNDARIO = 'SECUNDARIO', 'Secundario'

    id = models.BigAutoField(primary_key=True, db_column='idCentroMedicoTelefono')
    centro_medico = models.ForeignKey(
        CentroMedico,
        on_delete=models.CASCADE,
        related_name='telefonos',
        verbose_name='Centro Médico',
        db_column='idCentroMedico',
    )
    numero = models.CharField('Número de Teléfono', max_length=25, db_column='numero')
    tipo = models.CharField('Tipo de Teléfono', max_length=20, choices=Tipos.choices, default=Tipos.PRINCIPAL, db_column='tipo')
    es_principal = models.BooleanField('¿Es principal?', default=False, db_column='esPrincipal')

    class Meta:
        db_table = 'tblCentroMedicoTelefono'
        verbose_name = 'Teléfono de Centro Médico'
        verbose_name_plural = 'Teléfonos de Centros Médicos'
        ordering = ['-es_principal', 'id']

    def __str__(self):
        return f"{self.numero} ({self.get_tipo_display()})"


# Modelo para configurar los encabezados de los reportes impresos por sede
class ReportHeaderConfig(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idReporteConfiguracion')
    centro_medico = models.OneToOneField(
        CentroMedico,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='report_config',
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
    def get_solo(cls, sede=None):
        if sede is not None:
            obj, _ = cls.objects.select_related('centro_medico').get_or_create(centro_medico=sede)
            return obj
        obj = cls.objects.select_related('centro_medico').filter(centro_medico__isnull=True).first()
        if obj:
            return obj
        obj, _ = cls.objects.select_related('centro_medico').get_or_create(id=1)
        return obj


# Modelo para que el administrador registre y personalice los tipos de consultorios y salas según las necesidades de cada centro médico
class TipoConsultorio(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idTipoConsultorio')
    centro_medico = models.ForeignKey(CentroMedico, on_delete=models.CASCADE, related_name='tipos_consultorio', db_column='idCentroMedico')
    nombre = models.CharField('Nombre del Tipo de Sala', max_length=100, db_column='nombre')
    descripcion = models.CharField('Descripción / Uso', max_length=255, blank=True, null=True, db_column='descripcion')
    activo = models.BooleanField('Activo', default=True, db_column='activo')
    eliminado = models.BooleanField('¿Eliminado lógicamente?', default=False, db_index=True, db_column='eliminado')
    fecha_eliminacion = models.DateTimeField('Fecha y hora de eliminación', blank=True, null=True, db_column='fechaEliminacion')

    class Meta:
        db_table = 'tblTipoConsultorio'
        verbose_name = 'Tipo de Consultorio / Sala'
        verbose_name_plural = 'Tipos de Consultorios / Salas'
        unique_together = ('centro_medico', 'nombre')
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


# Modelo para registrar los consultorios médicos y salas físicas
class Consultorio(models.Model):
    class Usos(models.TextChoices):
        CONSULTA = 'CONSULTA', 'Consulta Médica'
        TRIAJE = 'TRIAJE', 'Triaje / Enfermería'
        APOYO = 'APOYO', 'Diagnóstico / Procedimientos'
        COMUN = 'COMUN', 'Área Común / Espera'
        OTRO = 'OTRO', 'Otro uso'

    id = models.BigAutoField(primary_key=True, db_column='idConsultorio')
    centro_medico = models.ForeignKey(CentroMedico, on_delete=models.PROTECT, related_name='consultorios', db_column='idCentroMedico')
    nombre = models.CharField('Nombre / Número de Sala', max_length=100, db_column='nombre')
    piso = models.IntegerField('Piso / Planta', default=1, db_column='piso')
    posicion = models.PositiveSmallIntegerField('Posición en el Piso', blank=True, null=True, db_column='posicion')
    uso_sala = models.CharField('Uso del Ambiente', max_length=20, choices=Usos.choices, default=Usos.CONSULTA, db_column='usoSala')
    uso_personalizado = models.CharField('Uso personalizado', max_length=80, blank=True, null=True, db_column='usoPersonalizado')
    equipamiento = models.CharField('Equipamiento / Características', max_length=255, blank=True, null=True, db_column='equipamiento')
    tipo = models.ForeignKey(
        TipoConsultorio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='consultorios',
        db_column='idTipoConsultorio',
        verbose_name='Categoría Opcional',
    )
    activo = models.BooleanField('Activo', default=True, db_column='activo')
    eliminado = models.BooleanField('¿Eliminado lógicamente?', default=False, db_index=True, db_column='eliminado')
    fecha_eliminacion = models.DateTimeField('Fecha y hora de eliminación', blank=True, null=True, db_column='fechaEliminacion')

    class Meta:
        db_table = 'tblConsultorio'
        verbose_name = 'Consultorio / Sala'
        verbose_name_plural = 'Consultorios / Salas'
        unique_together = ('centro_medico', 'nombre')
        ordering = ['centro_medico', 'piso', 'nombre']

    @property
    def permite_horarios_medicos(self):
        return self.uso_sala in (self.Usos.CONSULTA, self.Usos.APOYO)

    @property
    def uso_display(self):
        if self.uso_sala == self.Usos.OTRO and self.uso_personalizado:
            return self.uso_personalizado
        return self.get_uso_sala_display()

    def clean(self):
        super().clean()
        if self.piso is not None and self.piso < 0:
            raise ValidationError({'piso': 'El número de piso no puede ser negativo.'})
        if self.tipo_id and self.centro_medico_id and self.tipo.centro_medico_id != self.centro_medico_id:
            raise ValidationError({'tipo': 'El tipo de consultorio seleccionado no pertenece a esta sede.'})

    def __str__(self):
        return f"{self.nombre} - Piso {self.piso} ({self.centro_medico.nombre})"


# Modelo para gestionar las especialidades médicas de la clínica y asignarlas a los médicos
class Especialidad(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idEspecialidad')
    centro_medico = models.ForeignKey(
        CentroMedico,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='especialidades',
        verbose_name='Centro Médico / Sede',
        db_column='idCentroMedico'
    )
    nombre = models.CharField('Nombre de la Especialidad', max_length=100, unique=True, db_column='nombre')
    codigo = models.CharField('Código Corto', max_length=20, blank=True, null=True, db_column='codigo')
    slug = models.SlugField('Slug Identificador', max_length=120, blank=True, db_column='slug')
    descripcion = models.TextField('Descripción / Alcance', blank=True, null=True, db_column='descripcion')
    icono = models.CharField('Ícono FontAwesome', max_length=50, default='fa-solid fa-stethoscope', blank=True, db_column='icono')
    color = models.CharField('Color Distintivo', max_length=20, default='#059669', db_column='color')
    activo = models.BooleanField('Activo', default=True, db_column='activo')
    eliminado = models.BooleanField('¿Eliminado lógicamente?', default=False, db_index=True, db_column='eliminado')
    fecha_eliminacion = models.DateTimeField('Fecha y hora de eliminación', blank=True, null=True, db_column='fechaEliminacion')
    
    medicos = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through='MedicoEspecialidad',
        related_name='especialidades',
        blank=True,
        verbose_name='Médicos Asignados'
    )
    
    fecha_creacion = models.DateTimeField('Fecha de Creación', auto_now_add=True, db_column='fechaCreacion')

    class Meta:
        db_table = 'tblEspecialidad'
        verbose_name = 'Especialidad Médica'
        verbose_name_plural = 'Especialidades Médicas'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            self.slug = slugify(self.nombre)
        super().save(*args, **kwargs)

    @property
    def total_medicos(self):
        total = getattr(self, '_total_medicos_activos', None)
        if total is not None:
            return total
        return self.medicos.filter(is_active=True).count()


# Modelo de asignación de especialidad a profesional médico
class MedicoEspecialidad(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idMedicoEspecialidad')
    medico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='asignaciones_especialidad',
        limit_choices_to={'role': 'MEDICO'},
        verbose_name='Médico',
        db_column='idUsuarioMedico'
    )
    especialidad = models.ForeignKey(
        Especialidad,
        on_delete=models.CASCADE,
        related_name='asignaciones_medico',
        verbose_name='Especialidad Médica',
        db_column='idEspecialidad'
    )
    numero_matricula = models.CharField('Matrícula Profesional / Registro', max_length=50, blank=True, null=True, db_column='numeroMatricula')
    activo = models.BooleanField('Activo', default=True, db_column='activo')
    fecha_asignacion = models.DateTimeField('Fecha de Asignación', auto_now_add=True, db_column='fechaAsignacion')

    class Meta:
        db_table = 'tblMedicoEspecialidad'
        verbose_name = 'Asignación de Especialidad a Médico'
        verbose_name_plural = 'Asignaciones de Especialidades a Médicos'
        unique_together = ('medico', 'especialidad')
        ordering = ['medico', 'especialidad']

    def __str__(self):
        return f"{self.medico} - {self.especialidad}"


# Modelo para registrar los horarios recurrentes semanales de atención de los médicos
class HorarioMedico(models.Model):
    DIAS_SEMANA = [
        (0, 'Lunes'),
        (1, 'Martes'),
        (2, 'Miércoles'),
        (3, 'Jueves'),
        (4, 'Viernes'),
        (5, 'Sábado'),
        (6, 'Domingo'),
    ]

    id = models.BigAutoField(primary_key=True, db_column='idHorarioMedico')
    medico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='horarios_atencion',
        limit_choices_to={'role': 'MEDICO'},
        verbose_name='Médico Asignado',
        db_column='idUsuarioMedico'
    )
    consultorio = models.ForeignKey(
        Consultorio,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='horarios_atencion',
        verbose_name='Consultorio / Sala Asignada',
        db_column='idConsultorio'
    )
    dia_semana = models.IntegerField('Día de la semana', choices=DIAS_SEMANA, db_column='diaSemana')
    hora_inicio = models.TimeField('Hora de Inicio', db_column='horaInicio')
    hora_fin = models.TimeField('Hora de Fin', db_column='horaFin')
    duracion_consulta = models.IntegerField('Duración de consulta (minutos)', default=20, db_column='duracionConsulta')
    receso_minutos = models.IntegerField('Receso entre consultas (minutos)', default=0, db_column='recesoMinutos')
    especialidad = models.ForeignKey(
        'Especialidad',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='horarios_medicos',
        verbose_name='Especialidad Médica',
        db_column='idEspecialidad'
    )
    tipo_atencion = models.CharField('Tipo de atención', max_length=100, default='Consulta General', db_column='tipoAtencion')
    color = models.CharField('Color Identificador', max_length=20, default='#0b8043', blank=True, db_column='color')
    nota = models.TextField('Observaciones / Notas', blank=True, null=True, db_column='nota')
    activo = models.BooleanField('Activo', default=True, db_column='activo')

    class Meta:
        db_table = 'tblHorarioMedico'
        verbose_name = 'Horario de Médico'
        verbose_name_plural = 'Horarios de Médicos'
        ordering = ['dia_semana', 'hora_inicio']
        indexes = [
            models.Index(fields=['medico', 'dia_semana', 'activo'], name='idx_horario_medico_dia'),
        ]
        constraints = [
            models.CheckConstraint(
                check=Q(hora_inicio__lt=F('hora_fin')),
                name='chk_horario_rango_valido',
            ),
        ]

    def clean(self):
        super().clean()
        if self.duracion_consulta is not None and (self.duracion_consulta < 5 or self.duracion_consulta > 240):
            raise ValidationError({'duracion_consulta': 'La duración de la consulta debe estar entre 5 y 240 minutos.'})
        if self.receso_minutos is not None and (self.receso_minutos < 0 or self.receso_minutos > 60):
            raise ValidationError({'receso_minutos': 'El receso entre consultas debe estar entre 0 y 60 minutos.'})
        if self.hora_inicio and self.hora_fin:
            if self.hora_inicio >= self.hora_fin:
                raise ValidationError('La hora de inicio debe ser estrictamente anterior a la hora de finalización.')
            if self.medico_id and self.dia_semana is not None and self.activo:
                overlap_qs = HorarioMedico.objects.filter(
                    medico_id=self.medico_id,
                    dia_semana=self.dia_semana,
                    activo=True,
                    hora_inicio__lt=self.hora_fin,
                    hora_fin__gt=self.hora_inicio,
                )
                if self.pk:
                    overlap_qs = overlap_qs.exclude(pk=self.pk)
                if overlap_qs.exists():
                    raise ValidationError('Existe un solapamiento con otro horario activo del mismo médico en ese día.')

    def __str__(self):
        return f"{self.medico} - {self.get_dia_semana_display()} ({self.hora_inicio} - {self.hora_fin})"

    @property
    def total_cupos(self):
        """
        Calcula la cantidad estimada de cupos o fichas de atención médica
        disponibles para este turno según el rango horario y la duración por paciente.
        """
        if not self.hora_inicio or not self.hora_fin or not self.duracion_consulta or self.duracion_consulta <= 0:
            return 0
        min_inicio = self.hora_inicio.hour * 60 + self.hora_inicio.minute
        min_fin = self.hora_fin.hour * 60 + self.hora_fin.minute
        minutos_totales = min_fin - min_inicio
        if minutos_totales < self.duracion_consulta:
            return 0
        receso = self.receso_minutos if (self.receso_minutos and self.receso_minutos > 0) else 0
        if receso == 0:
            return minutos_totales // self.duracion_consulta
        return 1 + (minutos_totales - self.duracion_consulta) // (self.duracion_consulta + receso)

    @property
    def tiempo_total_formateado(self):
        """
        Retorna la duración total del turno en formato legible (ej. '6h 00m').
        """
        if not self.hora_inicio or not self.hora_fin:
            return "0h 00m"
        min_inicio = self.hora_inicio.hour * 60 + self.hora_inicio.minute
        min_fin = self.hora_fin.hour * 60 + self.hora_fin.minute
        minutos_totales = min_fin - min_inicio
        if minutos_totales <= 0:
            return "0h 00m"
        horas = minutos_totales // 60
        mins = minutos_totales % 60
        return f"{horas}h {mins:02d}m"

    @property
    def nota_limpia(self):
        """
        Retorna la nota del horario habiendo removido tags antiguos de color [color:#hex].
        """
        return re.sub(r'\[color:#[0-9a-fA-F]{6}\]', '', self.nota or '').strip()

    @property
    def color_efectivo(self):
        """
        Retorna el color asignado a la agenda, asegurando compatibilidad con registros históricos.
        """
        if self.color:
            return self.color
        c_match = re.search(r'\[color:(#[0-9a-fA-F]{6})\]', self.nota or '')
        return c_match.group(1) if c_match else '#0b8043'

    @property
    def consultorio_display(self):
        """
        Retorna el consultorio asignado de forma normalizada o nota histórica.
        """
        if self.consultorio:
            return f"{self.consultorio.nombre} (Piso {self.consultorio.piso})"
        return self.nota_limpia


# Modelo para registrar ausencias, permisos, vacaciones o bloqueos temporales de médicos
class HorarioNoDisponible(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='idHorarioNoDisponible')
    medico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='horarios_no_disponibles',
        limit_choices_to={'role': 'MEDICO'},
        verbose_name='Médico',
        db_column='idUsuarioMedico'
    )
    fecha = models.DateField('Fecha', db_column='fecha')
    hora_inicio = models.TimeField('Hora de Inicio', null=True, blank=True, db_column='horaInicio')
    hora_fin = models.TimeField('Hora de Fin', null=True, blank=True, db_column='horaFin')
    motivo = models.CharField('Motivo del Bloqueo / Permiso', max_length=255, db_column='motivo')

    class Meta:
        db_table = 'tblHorarioNoDisponible'
        verbose_name = 'Horario No Disponible'
        verbose_name_plural = 'Horarios No Disponibles'
        ordering = ['fecha', 'hora_inicio']
        indexes = [
            models.Index(fields=['medico', 'fecha'], name='idx_nodisp_medico_fecha'),
        ]

    def __str__(self):
        rango = f" ({self.hora_inicio} - {self.hora_fin})" if self.hora_inicio and self.hora_fin else " (Día completo)"
        return f"{self.medico} - No disponible: {self.fecha}{rango}"


# Modelo para configurar los tickets térmicos de atención médica por sede
class TicketConfig(models.Model):
    ANCHO_CHOICES = [
        ('80mm', '80 mm (Estándar Térmico POS)'),
        ('58mm', '58 mm (Térmico Compacto / Portátil)'),
    ]

    id = models.BigAutoField(primary_key=True, db_column='idTicketConfiguracion')
    centro_medico = models.OneToOneField(
        CentroMedico,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='ticket_config',
        verbose_name='Centro Médico Asociado',
        db_column='idCentroMedico'
    )
    titulo = models.CharField('Título Principal en Ticket', max_length=150, default='CENTRO MÉDICO ESCÓBAR', db_column='titulo')
    subtitulo = models.CharField('Subtítulo / Lema', max_length=200, default='Ficha de Atención Médica', db_column='subtitulo')
    ancho_papel = models.CharField('Ancho de Papel Térmico', max_length=10, choices=ANCHO_CHOICES, default='80mm', db_column='anchoPapel')
    mostrar_logo = models.BooleanField('¿Mostrar logotipo corporativo?', default=True, db_column='mostrarLogo')
    mostrar_sede = models.BooleanField('¿Mostrar nombre de la Sede/Subsede?', default=True, db_column='mostrarSede')
    mostrar_nit = models.BooleanField('¿Mostrar NIT / Código Fiscal?', default=True, db_column='mostrarNit')
    mostrar_telefono = models.BooleanField('¿Mostrar Teléfono de Contacto?', default=True, db_column='mostrarTelefono')
    mostrar_direccion = models.BooleanField('¿Mostrar Dirección Física?', default=True, db_column='mostrarDireccion')
    mostrar_fecha_emision = models.BooleanField('¿Mostrar fecha y hora de emisión del ticket?', default=True, db_column='mostrarFechaEmision')
    mostrar_consultorio = models.BooleanField('¿Mostrar Consultorio y Piso asignado?', default=True, db_column='mostrarConsultorio')
    mostrar_qr = models.BooleanField('¿Incluir Código QR de verificación y check-in?', default=True, db_column='mostrarQr')
    tamanio_qr = models.PositiveSmallIntegerField('Tamaño de QR (px)', default=120, db_column='tamanioQr')
    mensaje_pie = models.TextField('Instrucciones / Mensaje al Pie', default='Favor presentarse 15 minutos antes de su horario.\nPresente este comprobante en recepción al llegar.', db_column='mensajePie')
    mensaje_promocional = models.TextField('Aviso de Salud / Campaña Promocional', blank=True, null=True, db_column='mensajePromocional')

    class Meta:
        db_table = 'tblTicketConfiguracion'
        verbose_name = 'Configuración de Ticket Térmico'
        verbose_name_plural = 'Configuraciones de Tickets Térmicos'

    def __str__(self):
        return f"Configuración de Ticket Térmico: {self.titulo}"

    @classmethod
    def get_solo(cls, sede=None):
        if sede is not None:
            obj, _ = cls.objects.select_related('centro_medico').get_or_create(centro_medico=sede)
            return obj
        obj = cls.objects.select_related('centro_medico').filter(centro_medico__isnull=True).first()
        if obj:
            return obj
        obj, _ = cls.objects.select_related('centro_medico').get_or_create(id=1)
        return obj


# Modelo para registrar las citas médicas y fichas de atención emitidas
class CitaMedica(models.Model):
    class Estados(models.TextChoices):
        PROGRAMADA = 'PROGRAMADA', 'Programada / Pendiente'
        EN_ESPERA_TRIAJE = 'EN_ESPERA_TRIAJE', 'En Espera de Triaje'
        EN_ESPERA = 'EN_ESPERA', 'En Sala de Espera'
        EN_ATENCION = 'EN_ATENCION', 'En Consulta / Atención'
        ATENDIDA = 'ATENDIDA', 'Atendida / Completada'
        REPROGRAMADA = 'REPROGRAMADA', 'Reprogramada'
        CANCELADA = 'CANCELADA', 'Cancelada'
        NO_ASISTIO = 'NO_ASISTIO', 'No Asistió'

    id = models.BigAutoField(primary_key=True, db_column='idCitaMedica')
    codigo_cita = models.CharField('Código Único de Cita', max_length=30, unique=True, db_column='codigoCita')
    numero_ficha = models.PositiveIntegerField('Número de Ficha / Turno', db_column='numeroFicha')
    
    paciente = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='citas_paciente',
        limit_choices_to={'role': 'PACIENTE'},
        verbose_name='Paciente',
        db_column='idUsuarioPaciente'
    )
    medico = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='citas_medico',
        limit_choices_to={'role': 'MEDICO'},
        verbose_name='Médico Asignado',
        db_column='idUsuarioMedico'
    )
    centro_medico = models.ForeignKey(
        CentroMedico,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='citas_medicas',
        verbose_name='Centro Médico / Sede',
        db_column='idCentroMedico'
    )
    consultorio = models.ForeignKey(
        Consultorio,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='citas',
        verbose_name='Consultorio / Sala',
        db_column='idConsultorio'
    )
    horario_medico = models.ForeignKey(
        HorarioMedico,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='citas_generadas',
        verbose_name='Horario / Turno Base',
        db_column='idHorarioMedico'
    )

    fecha = models.DateField('Fecha de Atención', db_column='fecha')
    hora_inicio = models.TimeField('Hora Inicio de Consulta', db_column='horaInicio')
    hora_fin = models.TimeField('Hora Fin de Consulta', db_column='horaFin')
    especialidad = models.ForeignKey(
        'Especialidad',
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name='citas_medicas',
        verbose_name='Especialidad Médica',
        db_column='idEspecialidad'
    )
    tipo_atencion = models.CharField('Servicio / Especialidad', max_length=100, default='Consulta General', db_column='tipoAtencion')
    
    motivo_consulta = models.TextField('Motivo de Consulta / Síntomas', blank=True, null=True, db_column='motivoConsulta')
    estado = models.CharField('Estado de la Cita', max_length=20, choices=Estados.choices, default=Estados.PROGRAMADA, db_column='estado')
    motivo_cancelacion = models.CharField('Motivo de Cancelación / Reprogramación', max_length=255, blank=True, null=True, db_column='motivoCancelacion')

    qr_codigo_seguro = models.CharField('Token Seguro de QR', max_length=64, blank=True, null=True, db_column='qrCodigoSeguro')
    
    fecha_confirmacion_llegada = models.DateTimeField('Hora de Llegada a Sala', blank=True, null=True, db_column='fechaConfirmacionLlegada')
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='citas_registradas',
        verbose_name='Emitido / Registrado por',
        db_column='idUsuarioRegistrador'
    )
    fecha_creacion = models.DateTimeField('Fecha de Emisión', auto_now_add=True, db_column='fechaCreacion')
    fecha_actualizacion = models.DateTimeField('Última Modificación', auto_now=True, db_column='fechaActualizacion')

    class Meta:
        db_table = 'tblCitaMedica'
        verbose_name = 'Cita / Ficha Médica'
        verbose_name_plural = 'Citas / Fichas Médicas'
        ordering = ['fecha', 'hora_inicio', 'numero_ficha']
        indexes = [
            models.Index(fields=['medico', 'fecha', 'estado'], name='idx_cita_med_fecha_est'),
            models.Index(fields=['paciente', 'fecha'], name='idx_cita_pac_fecha'),
            models.Index(fields=['codigo_cita'], name='idx_cita_codigo'),
            models.Index(fields=['fecha', 'estado'], name='idx_cita_fecha_estado'),
            models.Index(fields=['qr_codigo_seguro'], name='idx_cita_qr_token'),
        ]

    def clean(self):
        super().clean()
        if self.hora_inicio and self.hora_fin and self.hora_inicio >= self.hora_fin:
            raise ValidationError('La hora de inicio de la cita debe ser anterior a la hora de finalización.')
        if self.consultorio_id and self.centro_medico_id:
            if self.consultorio.centro_medico_id != self.centro_medico_id:
                raise ValidationError({'centro_medico': 'El centro médico de la cita debe coincidir con la sede del consultorio asignado.'})
        elif self.consultorio_id and not self.centro_medico_id:
            self.centro_medico = self.consultorio.centro_medico

    def __str__(self):
        return f"Ficha #{self.numero_ficha:02d} - {self.paciente} ({self.fecha} {self.hora_inicio.strftime('%H:%M')})"



