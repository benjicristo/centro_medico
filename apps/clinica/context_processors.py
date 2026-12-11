from django.utils import timezone
from .models import CentroMedico, ReportHeaderConfig
from .helpers import es_superadmin_global, obtener_sede_activa


def clinica_info(request):
    """
    Context processor global para proveer la información de la clínica activa
    (basada en alcance del usuario y sesión) y la lista de sedes
    para cambiar entre ellas, además del conteo de notificaciones no leídas.
    """
    user_obj = getattr(request, 'user', None)
    es_superadmin = es_superadmin_global(user_obj)

    try:
        todas_las_sedes = list(CentroMedico.objects.filter(activo=True, eliminado=False).prefetch_related('telefonos'))
        clinica = obtener_sede_activa(request)
    except Exception:
        clinica = None
        todas_las_sedes = []

    # Obtener configuración de reportes de la sede activa (multi-sede)
    report_config = ReportHeaderConfig.get_solo(sede=clinica)

    notificaciones_no_leidas = 0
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
        'es_superadmin_global': es_superadmin,
        'puede_cambiar_sede': es_superadmin and len(todas_las_sedes) > 1,
    }

