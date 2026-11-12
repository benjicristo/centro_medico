from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from apps.usuarios.decorators import requiere_roles
from apps.usuarios.models import CustomUser
from .models import LogAuditoria

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def panel_auditoria(request):
    """Panel de Auditoría y Huella Digital del Sistema"""
    logs = LogAuditoria.objects.select_related('usuario').all()[:500]
    return render(request, 'auditoria/panel.html', {'logs': logs})

@login_required
@requiere_roles(CustomUser.Roles.ADMIN)
def detalle_log_json(request, pk):
    """Devuelve los metadatos JSON completos de un log específico"""
    log = get_object_or_404(LogAuditoria, pk=pk)
    log_data = {
        'id': log.id,
        'usuario': log.usuario.email if log.usuario else 'Sistema',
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
