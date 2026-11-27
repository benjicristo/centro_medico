import os
import json
from django.core import serializers
from django.core.files.base import ContentFile
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone
from .models import RegistroBackup
from apps.auditoria.services import registrar_log_auditoria
from apps.usuarios.models import CustomUser, Persona, ContactoEmergencia
from apps.clinica.models import (
    CentroMedico, CentroMedicoTelefono, Consultorio, TipoConsultorio, ReportHeaderConfig,
    TicketConfig, Especialidad, MedicoEspecialidad,
    HorarioMedico, HorarioNoDisponible, CitaMedica
)
from apps.auditoria.models import LogAuditoria

def obtener_queryset_por_alcance(alcance):
    """
    Filtra y recopila los objetos de la base de datos respetando la jerarquía de dependencias (Padre -> Hijo).

    Garantiza que las entidades padre (Centros Médicos, Usuarios, Tipos de Consultorio) se serialicen antes que
    las entidades dependientes (Personas, Consultorios, Horarios, Contactos, Logs de Auditoría).

    Parámetros:
        alcance (str): Ámbito de exportación ('FULL', 'USUARIOS', 'CLINICA', 'AUDITORIA').

    Retorna:
        list: Lista de diccionarios serializados listos para su exportación a JSON.
    """
    modelos = []
    if alcance == 'USUARIOS':
        modelos.extend(serializers.serialize('python', CustomUser.objects.all()))
        modelos.extend(serializers.serialize('python', Persona.objects.all()))
        modelos.extend(serializers.serialize('python', ContactoEmergencia.objects.all()))
    elif alcance == 'CLINICA':
        modelos.extend(serializers.serialize('python', CentroMedico.objects.all()))
        modelos.extend(serializers.serialize('python', CentroMedicoTelefono.objects.all()))
        modelos.extend(serializers.serialize('python', ReportHeaderConfig.objects.all()))
        modelos.extend(serializers.serialize('python', TicketConfig.objects.all()))
        modelos.extend(serializers.serialize('python', TipoConsultorio.objects.all()))
        modelos.extend(serializers.serialize('python', Consultorio.objects.all()))
        modelos.extend(serializers.serialize('python', Especialidad.objects.all()))
        modelos.extend(serializers.serialize('python', HorarioMedico.objects.all()))
        modelos.extend(serializers.serialize('python', HorarioNoDisponible.objects.all()))
    elif alcance == 'AUDITORIA':
        modelos.extend(serializers.serialize('python', LogAuditoria.objects.all()))
    else:  # FULL (Sistema Completo)
        # 1. Sedes y configuraciones institucionales
        modelos.extend(serializers.serialize('python', CentroMedico.objects.all()))
        modelos.extend(serializers.serialize('python', CentroMedicoTelefono.objects.all()))
        modelos.extend(serializers.serialize('python', ReportHeaderConfig.objects.all()))
        modelos.extend(serializers.serialize('python', TicketConfig.objects.all()))
        modelos.extend(serializers.serialize('python', TipoConsultorio.objects.all()))
        modelos.extend(serializers.serialize('python', Consultorio.objects.all()))
        modelos.extend(serializers.serialize('python', Especialidad.objects.all()))
        # 2. Usuarios y Personal
        modelos.extend(serializers.serialize('python', CustomUser.objects.all()))
        # 3. Datos Personales y Contactos de Emergencia
        modelos.extend(serializers.serialize('python', Persona.objects.all()))
        modelos.extend(serializers.serialize('python', ContactoEmergencia.objects.all()))
        # 4. Asignaciones de Especialidad, Agendas y Turnos Médicos
        modelos.extend(serializers.serialize('python', MedicoEspecialidad.objects.all()))
        modelos.extend(serializers.serialize('python', HorarioMedico.objects.all()))
        modelos.extend(serializers.serialize('python', HorarioNoDisponible.objects.all()))
        # 5. Citas Médicas y Fichas
        modelos.extend(serializers.serialize('python', CitaMedica.objects.all()))
        # 6. Trazabilidad y Huellas Digitales
        modelos.extend(serializers.serialize('python', LogAuditoria.objects.all()))
    return modelos


def generar_backup(alcance='FULL', formato='JSON_PRETTY', user=None, request=None):
    """
    Genera una copia de seguridad física en formato JSON indentado (.json) y registra el evento en auditoría.

    Flujo de ejecución:
    1. Obtiene los registros serializados llamando a `obtener_queryset_por_alcance(alcance)`.
    2. Construye un nombre único de archivo basado en timestamp UTC (`backup_<alcance>_YYYYMMDD_HHMMSS.json`).
    3. Convierte el payload a JSON UTF-8 con formato legible de sangría (indentation=4).
    4. Crea y almacena la instancia de `RegistroBackup` en la base de datos con su archivo adjunto.
    5. Registra la acción en la bitácora de auditoría (`BACKUP_EXPORT`).

    Parámetros:
        alcance (str, opcional): Ámbito del respaldo ('FULL', 'USUARIOS', 'CLINICA', 'AUDITORIA'). Por defecto 'FULL'.
        formato (str, opcional): Formato de salida. Por defecto 'JSON_PRETTY'.
        user (CustomUser, opcional): Usuario que solicitó el respaldo.
        request (HttpRequest, opcional): Petición HTTP para obtener metadatos de IP/User-Agent.

    Retorna:
        RegistroBackup: Objeto de respaldo guardado exitosamente.
    """
    datos = obtener_queryset_por_alcance(alcance)
    timestamp_str = timezone.now().strftime('%Y%m%d_%H%M%S')
    
    filename = f"backup_{alcance.lower()}_{timestamp_str}.json"
    contenido_str = json.dumps(datos, cls=DjangoJSONEncoder, indent=4, ensure_ascii=False)
    contenido_bytes = contenido_str.encode('utf-8')
    tamano = len(contenido_bytes)

    # Guardar en almacenamiento de Django
    file_content = ContentFile(contenido_bytes, name=filename)

    registro = RegistroBackup.objects.create(
        usuario=user,
        nombre_archivo=filename,
        formato='JSON_PRETTY',
        alcance=alcance,
        tamano_bytes=tamano,
        archivo=file_content
    )

    # Registrar evento en auditoría
    registrar_log_auditoria(
        request=request,
        accion=LogAuditoria.Acciones.BACKUP_EXPORT,
        modulo='Respaldos y Restauración',
        descripcion=f"Generación de copia de seguridad '{filename}' ({registro.get_tamano_formateado()})",
        metadatos={'filename': filename, 'alcance': alcance, 'registros_respaldados': len(datos)},
        user=user
    )

    return registro


MAX_BACKUP_FILE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_MODELS = {
    'usuarios.customuser',
    'usuarios.persona',
    'usuarios.contactoemergencia',
    'clinica.centromedico',
    'clinica.centromedicotelefono',
    'clinica.reportheaderconfig',
    'clinica.ticketconfig',
    'clinica.tipoconsultorio',
    'clinica.consultorio',
    'clinica.especialidad',
    'clinica.medicoespecialidad',
    'clinica.horariomedico',
    'clinica.horarionodisponible',
    'clinica.citamedica',
}


def restaurar_backup(archivo, request=None, user=None):
    """
    Ejecuta una restauración de estado limpio (Disaster Recovery) desde un archivo de respaldo .json.

    Garantía de integridad referencial, lista blanca y atomicidad:
    1. Valida el tamaño máximo del archivo y que todos los registros pertenezcan a `ALLOWED_MODELS`.
    2. Lee y descompone el JSON importado en objetos Django deserializados.
    3. Utiliza `DELETE_PRIORITY` (Hijo -> Padre) para purgar en orden inverso las tablas involucradas,
       previniendo violaciones de IntegrityError por Foreign Keys.
    4. Ordena la reinserción de los nuevos registros usando `MODEL_PRIORITY` (Padre -> Hijo).
    5. Envuelve toda la operación dentro de `transaction.atomic()`: si ocurre cualquier falla o excepción,
       se realiza un rollback completo manteniendo intacta la base de datos.
    6. Asienta la acción en la bitácora de auditoría (`BACKUP_IMPORT`).

    Parámetros:
        archivo (File): Archivo JSON subido por el usuario.
        request (HttpRequest, opcional): Petición HTTP que originó la restauración.
        user (CustomUser, opcional): Administrador que autorizó la operación.

    Retorna:
        int: Número total de registros restaurados exitosamente en la base de datos.
    """
    nombre = getattr(archivo, 'name', 'backup.json')
    file_size = getattr(archivo, 'size', None)
    if file_size is not None and file_size > MAX_BACKUP_FILE_BYTES:
        raise ValueError("El archivo de respaldo excede el tamaño máximo permitido (20 MB).")

    contenido_bytes = archivo.read(MAX_BACKUP_FILE_BYTES + 1)
    if len(contenido_bytes) > MAX_BACKUP_FILE_BYTES:
        raise ValueError("El archivo de respaldo excede el tamaño máximo permitido (20 MB).")

    try:
        contenido = contenido_bytes.decode('utf-8')
        raw_items = json.loads(contenido)
    except Exception as exc:
        raise ValueError(f"El archivo no contiene un JSON UTF-8 válido: {exc}") from exc

    if not isinstance(raw_items, list):
        raise ValueError("Formato de respaldo inválido: se esperaba una lista JSON de registros.")

    for item in raw_items:
        if not isinstance(item, dict) or 'model' not in item:
            raise ValueError("Formato de respaldo inválido: cada elemento debe incluir el campo 'model'.")
        model_label = str(item.get('model', '')).lower().strip()
        if model_label not in ALLOWED_MODELS:
            raise ValueError(f"Modelo no permitido en el archivo de respaldo: '{model_label}'.")

    # Deserializar objetos Django directamente sin re-serialización intermedia
    objetos_deserializados = list(serializers.deserialize('json', contenido, ignorenonexistent=True))
    for deserialized_obj in objetos_deserializados:
        label = deserialized_obj.object._meta.label_lower
        if label not in ALLOWED_MODELS:
            raise ValueError(f"Modelo no permitido tras deserializar: '{label}'.")

    # Prioridad de inserción (Padre -> Hijo) para evitar Foreign Key Violations
    MODEL_PRIORITY = {
        'clinica.centromedico': 1,
        'clinica.centromedicotelefono': 2,
        'clinica.reportheaderconfig': 3,
        'clinica.ticketconfig': 4,
        'clinica.tipoconsultorio': 5,
        'clinica.consultorio': 6,
        'clinica.especialidad': 7,
        'usuarios.customuser': 8,
        'usuarios.persona': 9,
        'usuarios.contactoemergencia': 10,
        'clinica.medicoespecialidad': 11,
        'clinica.horariomedico': 12,
        'clinica.horarionodisponible': 13,
        'clinica.citamedica': 14,
    }

    # Prioridad de eliminación (Hijo -> Padre) para limpiar antes de restaurar sin Foreign Key Violations
    DELETE_PRIORITY = {
        'clinica.citamedica': 1,
        'clinica.medicoespecialidad': 2,
        'clinica.horarionodisponible': 3,
        'clinica.horariomedico': 4,
        'usuarios.contactoemergencia': 5,
        'usuarios.persona': 6,
        'clinica.consultorio': 7,
        'clinica.tipoconsultorio': 8,
        'clinica.especialidad': 9,
        'clinica.ticketconfig': 10,
        'clinica.reportheaderconfig': 11,
        'clinica.centromedicotelefono': 12,
        'usuarios.customuser': 13,
        'clinica.centromedico': 14,
    }

    def get_priority(deserialized_obj):
        label = deserialized_obj.object._meta.label_lower
        return MODEL_PRIORITY.get(label, 50)

    # Ordenar los objetos jerárquicamente antes de guardar en la BD
    objetos_ordenados = sorted(objetos_deserializados, key=get_priority)
    total_objetos = len(objetos_ordenados)

    # Identificar clases de modelos presentes en el respaldo para limpiarlas primero
    modelos_presentes = set(item.object.__class__ for item in objetos_ordenados)

    def get_delete_priority(model_cls):
        label = model_cls._meta.label_lower
        return DELETE_PRIORITY.get(label, 1)

    modelos_a_limpiar = sorted(list(modelos_presentes), key=get_delete_priority)

    # Transacción atómica: si algo falla, revierte todos los cambios y protege el sistema
    with transaction.atomic():
        # 1. Limpieza de estado previo para restaurar el estado exacto del respaldo (Disaster Recovery)
        for model_cls in modelos_a_limpiar:
            model_cls.objects.all().delete()

        # 2. Inserción de los registros del respaldo en orden jerárquico
        for deserialized_object in objetos_ordenados:
            deserialized_object.save()

    # Registrar evento en auditoría
    registrar_log_auditoria(
        request=request,
        accion=LogAuditoria.Acciones.BACKUP_IMPORT,
        modulo='Respaldos y Restauración',
        descripcion=f"Restauración de estado limpio completada ({total_objetos} registros restaurados desde '{nombre}')",
        metadatos={'filename': nombre, 'total_objetos': total_objetos},
        user=user
    )

    return total_objetos

