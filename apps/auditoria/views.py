from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.db.models import Q
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from apps.clinica.helpers import obtener_sede_activa
from .models import LogAuditoria

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def panel_auditoria(request):
    """Panel de Auditoría y Huella Digital del Sistema con aislamiento multi-sede"""
    sede_actual = obtener_sede_activa(request)
    todas_sedes = request.GET.get('todas_sedes') == '1'

    qs = LogAuditoria.objects.select_related('usuario', 'centro_medico').order_by('-fecha_registro')
    if not todas_sedes and sede_actual:
        qs = qs.filter(Q(centro_medico=sede_actual) | Q(centro_medico__isnull=True))

    logs = qs[:500]
    return render(request, 'auditoria/panel.html', {
        'logs': logs,
        'sede_actual': sede_actual,
        'todas_sedes': todas_sedes,
    })

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def detalle_log_json(request, pk):
    """Devuelve los metadatos JSON completos de un log específico"""
    log = get_object_or_404(LogAuditoria.objects.select_related('centro_medico'), pk=pk)
    log_data = {
        'id': log.id,
        'usuario': log.usuario.email if log.usuario else 'Sistema',
        'sede': log.centro_medico.nombre if log.centro_medico else 'Sede Institucional',
        'accion': log.get_accion_display(),
        'modulo': log.modulo,
        'descripcion': log.descripcion,
        'ip_address': log.ip_address,
        'user_agent': log.user_agent,
        'fecha_registro': log.fecha_registro.strftime('%Y-%m-%d %H:%M:%S'),
        'metadatos': log.metadatos or {}
    }
    # Retorna estándar {'ok': True, 'data': ...} manteniendo claves en raíz para compatibilidad con JS
    response_payload = {'ok': True, 'data': log_data}
    response_payload.update(log_data)
    return JsonResponse(response_payload)
