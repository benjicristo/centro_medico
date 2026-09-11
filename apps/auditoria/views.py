from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.http import JsonResponse
from .models import LogAuditoria

def es_administrador(user):
    return user.is_authenticated and (user.is_superuser or getattr(user, 'role', '') == 'ADMIN')

@login_required
@user_passes_test(es_administrador)
def panel_auditoria(request):
    """Panel de Auditoría y Huella Digital del Sistema"""
    logs = LogAuditoria.objects.select_related('usuario').all()[:500]
    return render(request, 'auditoria/panel.html', {'logs': logs})

@login_required
@user_passes_test(es_administrador)
def detalle_log_json(request, pk):
    """Devuelve los metadatos JSON completos de un log específico"""
    log = get_object_or_404(LogAuditoria, pk=pk)
    return JsonResponse({
        'id': log.id,
        'usuario': log.usuario.email if log.usuario else 'Sistema',
        'accion': log.get_accion_display(),
        'modulo': log.modulo,
        'descripcion': log.descripcion,
        'ip_address': log.ip_address,
        'user_agent': log.user_agent,
        'fecha_registro': log.fecha_registro.strftime('%Y-%m-%d %H:%M:%S'),
        'metadatos': log.metadatos or {}
    })
