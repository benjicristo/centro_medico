from django.db import models
from django.conf import settings
from django.utils import timezone

class RegistroBackup(models.Model):
    class Formatos(models.TextChoices):
        JSON_PRETTY = 'JSON_PRETTY', 'JSON Indentado Legible (Pretty Print)'
        JSON_LINES = 'JSON_LINES', 'JSON Lines (.jsonl - Newline Delimited)'

    class Alcance(models.TextChoices):
        FULL = 'FULL', 'Sistema Completo (Todos los Módulos)'
        USUARIOS = 'USUARIOS', 'Personal y Usuarios del Sistema'
        CLINICA = 'CLINICA', 'Estructura Médica y Sedes'
        AUDITORIA = 'AUDITORIA', 'Logs de Auditoría y Huella Digital'

    id = models.BigAutoField(primary_key=True, db_column='idRegistroRespaldo')
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='backups_generados',
        verbose_name='Administrador Ejecutor',
        db_column='idUsuario'
    )
    nombre_archivo = models.CharField('Nombre de Archivo', max_length=255, db_column='nombreArchivo')
    formato = models.CharField('Formato de Salida', max_length=20, choices=Formatos.choices, default=Formatos.JSON_PRETTY, db_column='formato')
    alcance = models.CharField('Alcance del Backup', max_length=20, choices=Alcance.choices, default=Alcance.FULL, db_column='alcance')
    tamano_bytes = models.BigIntegerField('Tamaño (Bytes)', default=0, db_column='tamanoBytes')
    archivo = models.FileField('Archivo de Respaldo', upload_to='backups/', blank=True, null=True, db_column='archivo')
    fecha_creacion = models.DateTimeField('Fecha y Hora de Generación', default=timezone.now, db_column='fechaCreacion')

    class Meta:
        db_table = 'tblRegistroRespaldo'
        verbose_name = 'Registro de Respaldo'
        verbose_name_plural = 'Registros de Respaldos'
        ordering = ['-fecha_creacion']

    def get_tamano_formateado(self):
        kb = self.tamano_bytes / 1024
        if kb < 1024:
            return f"{kb:.2f} KB"
        mb = kb / 1024
        return f"{mb:.2f} MB"

    def __str__(self):
        return f"{self.nombre_archivo} ({self.get_formato_display()}) - {self.get_tamano_formateado()}"
