from django.utils import timezone
from .models import CentroMedico, ReportHeaderConfig


def clinica_info(request):
    """
    Context processor global para proveer la información de la clínica activa
    (basada en sesión para permitir cambio de sede) y la lista de sedes
    para cambiar entre ellas, además del conteo de notificaciones no leídas.
    """
    try:
        todas_las_sedes = list(CentroMedico.objects.filter(activo=True, eliminado=False).prefetch_related('telefonos'))

        # Intentar obtener la sede seleccionada en la sesión
        active_sede_id = request.session.get('active_sede_id')
        clinica = None

        if active_sede_id:
            # Buscar la sede guardada en la lista de sedes activas
            clinica = next((c for c in todas_las_sedes if c.id == int(active_sede_id)), None)

        if not clinica:
            # Fallback: Sede principal o la primera sede activa
            clinica = next((c for c in todas_las_sedes if c.es_principal), None)
            if not clinica and todas_las_sedes:
                clinica = todas_las_sedes[0]

            # Guardar la sede seleccionada por defecto en la sesión
            if clinica:
                request.session['active_sede_id'] = clinica.id
    except Exception:
        clinica = None
        todas_las_sedes = []

    # Obtener configuración de reportes de la sede activa (multi-sede)
    report_config = ReportHeaderConfig.get_solo(sede=clinica)

    notificaciones_no_leidas = 0
    user_obj = getattr(request, 'user', None)
    if user_obj and user_obj.is_authenticated:
        try:
            from apps.usuarios.models import NotificacionUsuario
            from apps.usuarios.notifications import sincronizar_recordatorios_citas

            ahora_ts = int(timezone.now().timestamp())
            ultimo_sync = request.session.get('notif_sync_ts', 0)
            if ahora_ts - int(ultimo_sync or 0) >= 300:
                sincronizar_recordatorios_citas(user_obj)
                request.session['notif_sync_ts'] = ahora_ts

            notificaciones_no_leidas = NotificacionUsuario.objects.filter(
                user=user_obj,
                leida=False,
            ).count()
        except Exception:
            notificaciones_no_leidas = 0

    return {
        'clinica_actual': clinica,
        'todas_las_sedes': todas_las_sedes,
        'report_config': report_config,
        'notificaciones_no_leidas': notificaciones_no_leidas,
    }

