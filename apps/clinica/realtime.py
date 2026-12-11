import logging
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


def _enviar_a_grupos_sala(sede_id, payload):
    """Envía el evento de actualización a los grupos WebSocket de la Sala de Espera."""
    try:
        channel_layer = get_channel_layer()
        if channel_layer is None:
            return

        grupos = {'sala_espera_sede_all'}
        if sede_id is not None:
            grupos.add(f'sala_espera_sede_{sede_id}')

        enviar = async_to_sync(channel_layer.group_send)
        for grupo in grupos:
            enviar(grupo, payload)
    except Exception:
        logger.debug('No se pudo emitir evento WebSocket para sala de espera.', exc_info=True)


def notificar_cambio_sala_espera(
    sede_id=None,
    evento='actualizacion',
    codigo_cita=None,
    numero_ficha=None,
    nuevo_estado=None,
):
    """
    Programa la emisión en tiempo real (WebSocket) para la Sala de Espera de Hoy.
    Usa transaction.on_commit para garantizar que la BD ya confirmó el cambio antes
    de que los clientes conectados consulten el tablero actualizado.
    """
    payload = {
        'type': 'sala_espera_update',
        'evento': evento,
        'codigo_cita': codigo_cita,
        'numero_ficha': numero_ficha,
        'nuevo_estado': nuevo_estado,
        'sede_id': sede_id,
        'timestamp': timezone.now().isoformat(),
    }
    transaction.on_commit(lambda: _enviar_a_grupos_sala(sede_id, payload))


def notificar_cita_en_sala_espera(cita, evento='actualizacion'):
    """Emite actualización WebSocket solo si la cita corresponde al día de hoy."""
    if not cita:
        return
    if cita.fecha != timezone.localdate():
        return

    sede_id = cita.centro_medico_id
    if sede_id is None and getattr(cita, 'consultorio_id', None):
        sede_id = getattr(cita.consultorio, 'centro_medico_id', None)

    notificar_cambio_sala_espera(
        sede_id=sede_id,
        evento=evento,
        codigo_cita=cita.codigo_cita,
        numero_ficha=cita.numero_ficha,
        nuevo_estado=cita.estado,
    )
