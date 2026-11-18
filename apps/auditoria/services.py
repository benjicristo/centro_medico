from .models import LogAuditoria

def get_client_ip(request):
    """
    Extrae la dirección IP real del cliente considerando capas intermedias como proxies o balanceadores de carga.

    Estrategia de resolución:
    - Inspecciona el encabezado 'HTTP_X_FORWARDED_FOR' tomando la primera dirección de la cadena.
    - Si no existe proxy intermediario, utiliza directamente 'REMOTE_ADDR'.
    - Si el objeto request es None, retorna el valor por defecto '127.0.0.1'.

    Parámetros:
        request (HttpRequest): Objeto de petición HTTP actual.

    Retorna:
        str: Dirección IP del cliente en formato IPv4 o IPv6.
    """
    if not request:
        return '127.0.0.1'
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
    return ip


def registrar_log_auditoria(request, accion, modulo, descripcion, metadatos=None, user=None):
    """
    Servicio centralizado para la grabación de huellas digitales de auditoría e inspección de seguridad.

    Información registrada por cada evento:
    - `usuario`: Cuenta de usuario ejecutor (obtenida del parámetro `user` o del objeto `request.user`).
    - `accion`: Tipo de operación realizada (LOGIN, LOGOUT, CREAR, EDITAR, ELIMINAR, SISTEMA, etc.).
    - `modulo`: Nombre del componente o área funcional donde ocurrió el evento.
    - `descripcion`: Resumen técnico o narrativo del suceso.
    - `ip_address`: Dirección IP cliente capturada de manera segura.
    - `user_agent`: Navegador o dispositivo de origen (acortado a 255 caracteres).
    - `metadatos`: Diccionario con información técnica contextual adicional.

    Parámetros:
        request (HttpRequest): Petición HTTP asociada (opcional si es invocado desde procesos background).
        accion (str): Identificador de la acción ejecutada.
        modulo (str): Módulo funcional del sistema.
        descripcion (str): Detalle descriptivo del evento.
        metadatos (dict, opcional): Metadatos en formato JSON.
        user (CustomUser, opcional): Usuario ejecutor explícito.

    Retorna:
        LogAuditoria | None: Instancia del log guardado en la base de datos o None en caso de fallo no bloqueante.
    """
    usuario_ejecutor = user
    ip_addr = '127.0.0.1'
    ua_str = 'Sistema Interno / Script'
    sede_obj = None

    if request:
        try:
            from apps.clinica.citas_views import obtener_sede_activa
            sede_obj = obtener_sede_activa(request)
        except Exception:
            sede_obj = None

        if not usuario_ejecutor and hasattr(request, 'user') and request.user.is_authenticated:
            usuario_ejecutor = request.user
        ip_addr = get_client_ip(request)
        ua_str = request.META.get('HTTP_USER_AGENT', 'Desconocido')[:255]

    try:
        log = LogAuditoria.objects.create(
            usuario=usuario_ejecutor,
            centro_medico=sede_obj,
            accion=accion,
            modulo=modulo,
            descripcion=descripcion,
            ip_address=ip_addr,
            user_agent=ua_str,
            metadatos=metadatos or {}
        )
        return log
    except Exception as e:
        print(f"Error al registrar log de auditoría: {e}")
        return None

