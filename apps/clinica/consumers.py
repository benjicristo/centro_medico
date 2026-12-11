import json
from channels.generic.websocket import AsyncWebsocketConsumer
from apps.usuarios.models import CustomUser


ROLES_PERMITIDOS_SALA = {
    CustomUser.Roles.ADMIN,
    CustomUser.Roles.RECEPCIONISTA,
    CustomUser.Roles.ENFERMERIA,
    CustomUser.Roles.MEDICO,
}


class SalaEsperaConsumer(AsyncWebsocketConsumer):
    """
    Consumer WebSocket en tiempo real para el tablero de Sala de Espera de Hoy.
    Sincroniza instantáneamente llamados, llegadas y finalizaciones entre dispositivos
    (celular, recepción, consultorio y pantalla TV).
    """

    async def connect(self):
        user = self.scope.get('user')
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        rol = getattr(user, 'role', '')
        if not (user.is_superuser or rol in ROLES_PERMITIDOS_SALA):
            await self.close(code=4403)
            return

        sede_param = str(self.scope.get('url_route', {}).get('kwargs', {}).get('sede_id', 'all'))
        if sede_param.isdigit():
            self.group_name = f'sala_espera_sede_{sede_param}'
        else:
            self.group_name = 'sala_espera_sede_all'

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        await self.send(text_data=json.dumps({
            'type': 'ws_connected',
            'group': self.group_name,
        }))

    async def disconnect(self, close_code):
        group_name = getattr(self, 'group_name', None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            data = json.loads(text_data)
        except Exception:
            return

        if data.get('type') == 'ping':
            await self.send(text_data=json.dumps({'type': 'pong'}))

    async def sala_espera_update(self, event):
        await self.send(text_data=json.dumps({
            'type': 'sala_espera_update',
            'evento': event.get('evento', 'actualizacion'),
            'codigo_cita': event.get('codigo_cita'),
            'numero_ficha': event.get('numero_ficha'),
            'nuevo_estado': event.get('nuevo_estado'),
            'sede_id': event.get('sede_id'),
            'timestamp': event.get('timestamp'),
        }))
