import json
from django.utils import timezone
from .models import CentroMedico, ReportHeaderConfig
from .helpers import es_superadmin_global, obtener_sede_activa


def clinica_info(request):
    """
    Context processor global para proveer la información de la clínica activa
    (basada en alcance del usuario y sesión) y la lista de sedes
    para cambiar entre ellas, además del conteo de notificaciones no leídas
    y las preferencias de guías interactivas (Product Tour).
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
    mostrar_guias_auto = False
    tour_prefs_json = '{}'
    if user_obj and user_obj.is_authenticated:
        try:
            from apps.usuarios.models import NotificacionUsuario, PreferenciaUsuario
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

            pref = PreferenciaUsuario.obtener_para_usuario(user_obj)
            mostrar_guias_auto = bool(pref.mostrar_guias_auto)
            tours_raw = pref.tours_completados if isinstance(pref.tours_completados, dict) else {}
            rol_actual = getattr(user_obj, 'role', '')
            tour_prefs_json = json.dumps({
                'user_id': user_obj.id,
                'rol': rol_actual,
                'es_admin': bool(rol_actual == 'ADMIN' or user_obj.is_superuser),
                'tiene_sede': bool(clinica),
                'mostrar_guias_auto': mostrar_guias_auto,
                'tours_completados': tours_raw,
                'api_url': '/usuarios/api/tour-estado/',
                'guias_url': '/ajustes/guias/',
            }, ensure_ascii=False)
        except Exception:
            notificaciones_no_leidas = 0
            mostrar_guias_auto = False
            tour_prefs_json = '{}'

    return {
        'clinica_actual': clinica,
        'todas_las_sedes': todas_las_sedes,
        'report_config': report_config,
        'notificaciones_no_leidas': notificaciones_no_leidas,
        'es_superadmin_global': es_superadmin,
        'puede_cambiar_sede': es_superadmin and len(todas_las_sedes) > 1,
        'tour_prefs_json': tour_prefs_json,
        'mostrar_guias_auto': mostrar_guias_auto,
    }

