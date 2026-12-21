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
    CentroMedico, CentroMedicoTelefono, PisoEstablecimiento, Consultorio, TipoConsultorio, ReportHeaderConfig,
    TicketConfig, Especialidad, MedicoEspecialidad,
    HorarioMedico, HorarioNoDisponible, CitaMedica
)
from apps.triaje.models import RegistroTriaje
from apps.consulta.models import ConsultaMedica, RecetaDigital, DetalleReceta
from apps.auditoria.models import LogAuditoria

# Elemento de control que se antepone a cada exportación para identificar su alcance.
MANIFEST_MODEL = 'respaldos.manifiesto'
MANIFEST_VERSION = 1

ALCANCES_VALIDOS = {'FULL', 'USUARIOS', 'CLINICA', 'AUDITORIA'}

# Modelos operativos que componen un respaldo completo (orden Padre -> Hijo).
# LogAuditoria queda fuera a propósito: la bitácora es de solo anexado y nunca se sobrescribe.
MODELOS_FULL = [
    CentroMedico, CentroMedicoTelefono, PisoEstablecimiento, ReportHeaderConfig, TicketConfig,
    TipoConsultorio, Consultorio, Especialidad,
    CustomUser, Persona, ContactoEmergencia,
    MedicoEspecialidad, HorarioMedico, HorarioNoDisponible,
    CitaMedica, RegistroTriaje, ConsultaMedica, RecetaDigital, DetalleReceta,
]

MODELOS_POR_ALCANCE = {
    'FULL': MODELOS_FULL,
    'USUARIOS': [CustomUser, Persona, ContactoEmergencia],
    'CLINICA': [
        CentroMedico, CentroMedicoTelefono, PisoEstablecimiento, ReportHeaderConfig, TicketConfig,
        TipoConsultorio, Consultorio, Especialidad, HorarioMedico, HorarioNoDisponible,
    ],
    'AUDITORIA': [LogAuditoria],
}

MAX_BACKUP_FILE_BYTES = 20 * 1024 * 1024  # 20 MB

ALLOWED_MODELS = {m._meta.label_lower for m in MODELOS_FULL}

# Prioridad de inserción (Padre -> Hijo) para evitar violaciones de llave foránea
MODEL_PRIORITY = {m._meta.label_lower: i for i, m in enumerate(MODELOS_FULL, start=1)}

# Prioridad de eliminación (Hijo -> Padre) para vaciar tablas sin disparar ProtectedError
DELETE_PRIORITY = {
    'consulta.detallereceta': -3,
    'consulta.recetadigital': -2,
    'consulta.consultamedica': -1,
    'triaje.registrotriaje': 0,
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
    'clinica.pisoestablecimiento': 12,
    'clinica.centromedicotelefono': 13,
    'usuarios.customuser': 14,
    'clinica.centromedico': 15,
}


def obtener_queryset_por_alcance(alcance):
    """
    Recopila y serializa los objetos del alcance indicado respetando la jerarquía Padre -> Hijo.

    El primer elemento de la lista es un manifiesto con el alcance del respaldo, que permite
    validar al restaurar que el archivo corresponde a un respaldo completo.

    Parámetros:
        alcance (str): 'FULL', 'USUARIOS', 'CLINICA' o 'AUDITORIA'.

    Retorna:
        list: Manifiesto + registros serializados listos para exportar a JSON.
    """
    modelos = MODELOS_POR_ALCANCE.get(alcance, MODELOS_FULL)
    alcance_real = alcance if alcance in MODELOS_POR_ALCANCE else 'FULL'
    datos = [{
        'model': MANIFEST_MODEL,
        'pk': None,
        'fields': {
            'alcance': alcance_real,
            'version': MANIFEST_VERSION,
            'modelos': [m._meta.label_lower for m in modelos],
        },
    }]
    for modelo in modelos:
        datos.extend(serializers.serialize('python', modelo.objects.all()))
    return datos


def generar_backup(alcance='FULL', formato='JSON_PRETTY', user=None, request=None):
    """
    Genera una copia de seguridad lógica en JSON (.json) y registra el evento en auditoría.

    Solo el alcance FULL es restaurable desde la web; USUARIOS, CLINICA y AUDITORIA son
    exportaciones de consulta.

    Retorna:
        RegistroBackup: Registro del respaldo guardado.
    """
    if alcance not in ALCANCES_VALIDOS:
        raise ValueError(f"Alcance de respaldo no válido: '{alcance}'.")

    datos = obtener_queryset_por_alcance(alcance)
    timestamp_str = timezone.now().strftime('%Y%m%d_%H%M%S')

    filename = f"backup_{alcance.lower()}_{timestamp_str}.json"
    contenido_str = json.dumps(datos, cls=DjangoJSONEncoder, indent=4, ensure_ascii=False)
    contenido_bytes = contenido_str.encode('utf-8')

    registro = RegistroBackup.objects.create(
        usuario=user,
        nombre_archivo=filename,
        formato='JSON_PRETTY',
        alcance=alcance,
        tamano_bytes=len(contenido_bytes),
        archivo=ContentFile(contenido_bytes, name=filename),
    )

    registrar_log_auditoria(
        request=request,
        accion=LogAuditoria.Acciones.BACKUP_EXPORT,
        modulo='Respaldos y Restauración',
        descripcion=f"Generación de copia de seguridad '{filename}' ({registro.get_tamano_formateado()})",
        metadatos={'filename': filename, 'alcance': alcance, 'registros_respaldados': len(datos) - 1},
        user=user
    )

    return registro


def _leer_y_validar_respaldo(archivo):
    """
    Lee el archivo subido (cerrándolo siempre) y valida que sea un respaldo FULL permitido.

    Retorna:
        tuple: (nombre, contenido_json_str_de_datos, cantidad_de_registros)
    """
    nombre = getattr(archivo, 'name', 'backup.json')
    if not str(nombre).lower().endswith('.json'):
        raise ValueError("Solo se permiten archivos de respaldo en formato .json.")

    file_size = getattr(archivo, 'size', None)
    if file_size is not None and file_size > MAX_BACKUP_FILE_BYTES:
        raise ValueError("El archivo de respaldo excede el tamaño máximo permitido (20 MB).")

    try:
        contenido_bytes = archivo.read(MAX_BACKUP_FILE_BYTES + 1)
    finally:
        try:
            archivo.close()
        except Exception:
            pass

    if len(contenido_bytes) > MAX_BACKUP_FILE_BYTES:
        raise ValueError("El archivo de respaldo excede el tamaño máximo permitido (20 MB).")

    try:
        raw_items = json.loads(contenido_bytes.decode('utf-8'))
    except Exception as exc:
        raise ValueError(f"El archivo no contiene un JSON UTF-8 válido: {exc}") from exc

    if not isinstance(raw_items, list):
        raise ValueError("Formato de respaldo inválido: se esperaba una lista JSON de registros.")

    manifiestos = []
    datos = []
    for item in raw_items:
        if not isinstance(item, dict) or 'model' not in item:
            raise ValueError("Formato de respaldo inválido: cada elemento debe incluir el campo 'model'.")
        model_label = str(item.get('model', '')).lower().strip()
        if model_label == MANIFEST_MODEL:
            manifiestos.append(item)
            continue
        if model_label not in ALLOWED_MODELS:
            raise ValueError(f"Modelo no permitido en el archivo de respaldo: '{model_label}'.")
        datos.append(item)

    if len(manifiestos) != 1:
        raise ValueError(
            "El archivo no es un respaldo completo (FULL) generado por el sistema. "
            "La restauración web solo aplica a respaldos completos en formato .json."
        )
    alcance = str((manifiestos[0].get('fields') or {}).get('alcance', '')).upper()
    if alcance != 'FULL':
        raise ValueError(
            f"Los respaldos de alcance '{alcance or 'desconocido'}' son solo de consulta. "
            "La restauración web solo aplica a respaldos completos (FULL)."
        )

    return nombre, json.dumps(datos), len(datos)


def _capturar_referencias(modelo, campos):
    """Guarda las referencias SET_NULL de un modelo para reponerlas tras la restauración."""
    return list(modelo.objects.values_list('pk', *campos))


def _reponer_referencias(modelo, campos, capturado):
    """
    Reasigna las llaves foráneas SET_NULL que se anularon al vaciar tablas, siempre que el
    registro referenciado exista de nuevo tras la restauración.
    """
    destinos = {
        campo: modelo._meta.get_field(campo).related_model for campo in campos
    }
    existentes = {
        campo: set(destinos[campo].objects.values_list('pk', flat=True)) for campo in campos
    }
    grupos = {}
    for fila in capturado:
        pk, valores = fila[0], fila[1:]
        clave = tuple(
            valor if valor in existentes[campo] else None
            for campo, valor in zip(campos, valores)
        )
        if any(v is not None for v in clave):
            grupos.setdefault(clave, []).append(pk)
    for clave, pks in grupos.items():
        asignaciones = {f"{campo}_id": valor for campo, valor in zip(campos, clave)}
        for i in range(0, len(pks), 500):
            modelo.objects.filter(pk__in=pks[i:i + 500]).update(**asignaciones)


def restaurar_backup(archivo, request=None, user=None):
    """
    Restaura el sistema desde un respaldo completo (FULL) en formato .json.

    Reglas:
    1. Solo se aceptan respaldos FULL (identificados por su manifiesto) con modelos de la lista blanca.
       Los respaldos parciales son exportaciones de consulta y se rechazan antes de tocar la base de datos.
    2. Todo ocurre dentro de `transaction.atomic()`: ante cualquier error se revierte por completo.
    3. Se vacían los 14 modelos operativos de hijo a padre (`DELETE_PRIORITY`), por lo que no hay
       ProtectedError, y se reinsertan de padre a hijo (`MODEL_PRIORITY`).
    4. LogAuditoria no se elimina; se conservan sus referencias a usuario y sede y, al terminar,
       se agrega el evento BACKUP_RESTORE.

    Retorna:
        int: Número de registros restaurados.
    """
    nombre, contenido, total_objetos = _leer_y_validar_respaldo(archivo)

    objetos = list(serializers.deserialize('json', contenido, ignorenonexistent=True))
    for obj in objetos:
        if obj.object._meta.label_lower not in ALLOWED_MODELS:
            raise ValueError(f"Modelo no permitido tras deserializar: '{obj.object._meta.label_lower}'.")

    objetos_ordenados = sorted(objetos, key=lambda o: MODEL_PRIORITY.get(o.object._meta.label_lower, 50))
    modelos_a_limpiar = sorted(MODELOS_FULL, key=lambda m: DELETE_PRIORITY.get(m._meta.label_lower, 99))

    with transaction.atomic():
        logs_previos = _capturar_referencias(LogAuditoria, ['usuario', 'centro_medico'])
        respaldos_previos = _capturar_referencias(RegistroBackup, ['usuario'])

        for model_cls in modelos_a_limpiar:
            model_cls.objects.all().delete()

        for deserialized_object in objetos_ordenados:
            deserialized_object.save()

        _reponer_referencias(LogAuditoria, ['usuario', 'centro_medico'], logs_previos)
        _reponer_referencias(RegistroBackup, ['usuario'], respaldos_previos)

    # El evento se registra fuera de la transacción de datos; los logs históricos permanecen intactos.
    usuario_log = user if (user is not None and CustomUser.objects.filter(pk=user.pk).exists()) else None
    registrar_log_auditoria(
        request=request,
        accion=LogAuditoria.Acciones.BACKUP_RESTORE,
        modulo='Respaldos y Restauración',
        descripcion=f"Restauración de respaldo completo ({total_objetos} registros restaurados desde '{nombre}')",
        metadatos={'filename': nombre, 'alcance': 'FULL', 'total_objetos': total_objetos},
        user=usuario_log
    )

    return total_objetos
