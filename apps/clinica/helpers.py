from .models import CentroMedico

def obtener_sede_activa(request):
    """
    Obtiene la sede/centro médico activo según la sesión del usuario.
    Si no hay sede en sesión o fue desactivada, utiliza la sede principal como fallback.
    """
    try:
        active_sede_id = request.session.get('active_sede_id')
        if active_sede_id:
            sede = CentroMedico.objects.filter(id=int(active_sede_id), activo=True).first()
            if sede:
                return sede

        # Fallback: Sede marcada como principal o la primera sede activa registrada
        sede = CentroMedico.objects.filter(es_principal=True, activo=True).first() or CentroMedico.objects.filter(activo=True).first()
        if sede:
            request.session['active_sede_id'] = sede.id
        return sede
    except Exception:
        return None
