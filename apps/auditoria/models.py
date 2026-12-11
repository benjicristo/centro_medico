from django.db import models
from django.conf import settings
from django.utils import timezone

class LogAuditoria(models.Model):
    class Acciones(models.TextChoices):
        CREACION = 'CREACION', 'Creación'
        MODIFICACION = 'MODIFICACION', 'Modificación'
        DESACTIVACION = 'DESACTIVACION', 'Desactivación'
        ACTIVACION = 'ACTIVACION', 'Activación'
        ELIMINACION = 'ELIMINACION', 'Eliminación'
        LOGIN = 'LOGIN', 'Inicio de Sesión'
        LOGOUT = 'LOGOUT', 'Cierre de Sesión'
        INTENTO_FALLIDO = 'INTENTO_FALLIDO', 'Intento Fallido'
        BACKUP_EXPORT = 'BACKUP_EXPORT', 'Exportación de Respaldo'
        BACKUP_IMPORT = 'BACKUP_IMPORT', 'Restauración de Respaldo (histórico)'
        BACKUP_RESTORE = 'BACKUP_RESTORE', 'Restauración de Respaldo'

    id = models.BigAutoField(primary_key=True, db_column='idLogAuditoria')
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs_auditoria',
        verbose_name='Usuario Ejecutor',
        db_column='idUsuario'
    )
    centro_medico = models.ForeignKey(
        'clinica.CentroMedico',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='logs_auditoria',
        verbose_name='Centro Médico / Sede',
        db_column='idCentroMedico'
    )
    accion = models.CharField('Tipo de Acción', max_length=30, choices=Acciones.choices, default=Acciones.CREACION, db_column='accion')
    modulo = models.CharField('Módulo Afectado', max_length=100, db_column='modulo')
    descripcion = models.TextField('Descripción de la Acción', db_column='descripcion')
    ip_address = models.GenericIPAddressField('Dirección IP', blank=True, null=True, db_column='ipAddress')
    user_agent = models.CharField('Dispositivo / Navegador', max_length=255, blank=True, null=True, db_column='userAgent')
    metadatos = models.JSONField('Metadatos / Huella Digital JSON', blank=True, null=True, db_column='metadatos')
    fecha_registro = models.DateTimeField('Fecha y Hora del Evento', default=timezone.now, db_column='fechaRegistro')

    class Meta:
        db_table = 'tblLogAuditoria'
        verbose_name = 'Log de Auditoría'
        verbose_name_plural = 'Logs de Auditoría'
        ordering = ['-fecha_registro']
        indexes = [
            models.Index(fields=['-fecha_registro'], name='idx_audit_fecha'),
            models.Index(fields=['modulo', 'accion'], name='idx_audit_mod_acc'),
        ]

    def __str__(self):
        usr = self.usuario.email if self.usuario else 'Sistema/Anónimo'
        return f"[{self.fecha_registro.strftime('%Y-%m-%d %H:%M:%S')}] {usr} - {self.get_accion_display()} ({self.modulo})"
