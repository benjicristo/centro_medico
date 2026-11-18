from .models import CentroMedico

def obtener_sede_activa(request):
    """
    Obtiene la sede/centro médico activo según la sesión del usuario.
    Si no hay sede en sesión o fue desactivada, utiliza la sede principal como fallback.
    Optimizado: Cachea el resultado en el ciclo de vida del objeto request para evitar consultas repetitivas.
    """
    if request is not None and hasattr(request, '_sede_activa_cache'):
        return request._sede_activa_cache

    sede = None
    try:
        active_sede_id = (request.session.get('active_sede_id') or request.session.get('sede_activa_id')) if request and hasattr(request, 'session') else None
        if active_sede_id:
            sede = CentroMedico.objects.filter(id=int(active_sede_id), activo=True, eliminado=False).first()

        if not sede:
            # Fallback: Sede marcada como principal o la primera sede activa registrada (no eliminada)
            sede = CentroMedico.objects.filter(es_principal=True, activo=True, eliminado=False).first() or CentroMedico.objects.filter(activo=True, eliminado=False).first()
            if sede and request and hasattr(request, 'session'):
                request.session['active_sede_id'] = sede.id
    except Exception:
        sede = None

    if request is not None:
        request._sede_activa_cache = sede

    return sede
