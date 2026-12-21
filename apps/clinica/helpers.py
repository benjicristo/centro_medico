import re
from .models import CentroMedico


def formatear_nombre_doctor(nombre):
    """Formatea el nombre de un médico asegurando un único prefijo 'Dr.' o 'Dra.'."""
    texto = (nombre or '').strip()
    if not texto:
        return 'Dr. Sin asignar'
    if re.match(r'^dr\.?\s+', texto, flags=re.IGNORECASE):
        limpio = re.sub(r'^dr\.?\s+', '', texto, flags=re.IGNORECASE).strip()
        return f"Dr. {limpio}"
    if re.match(r'^dra\.?\s+', texto, flags=re.IGNORECASE):
        limpio = re.sub(r'^dra\.?\s+', '', texto, flags=re.IGNORECASE).strip()
        return f"Dra. {limpio}"
    return f"Dr. {texto}"


def obtener_sede_asignada_usuario(user):
    """Retorna el CentroMedico activo asignado al perfil Persona del usuario, o None si no tiene sede fija."""
    if not user or not getattr(user, 'is_authenticated', False):
        return None
    try:
        persona = getattr(user, 'persona', None)
    except Exception:
        persona = None
    if persona and getattr(persona, 'centro_medico_id', None):
        sede = CentroMedico.objects.filter(
            id=persona.centro_medico_id,
            activo=True,
            eliminado=False,
        ).prefetch_related('telefonos').first()
        return sede
    return None


def es_superadmin_global(user):
    """
    Retorna True si el usuario tiene alcance global multi-sede:
    - Superadministrador (is_superuser=True), o
    - Administrador global sin sede fija asignada en Persona.
    Un Administrador con sede fija solo puede gestionar su propio establecimiento.
    """
    if not user or not getattr(user, 'is_authenticated', False):
        return False
    if getattr(user, 'is_superuser', False):
        return True
    if getattr(user, 'role', '') == 'ADMIN':
        try:
            persona = getattr(user, 'persona', None)
        except Exception:
            persona = None
        return not (persona and getattr(persona, 'centro_medico_id', None))
    return False


def obtener_sede_activa(request):
    """
    Obtiene la sede/centro médico activo según el alcance del usuario y su sesión.
    - Usuarios con sede fija (incluyendo Admins de sede secundaria): quedan vinculados a su establecimiento.
    - Superadministrador global: usa la sede seleccionada en sesión (o la sede principal como fallback).
    Optimizado: Cachea el resultado en el ciclo de vida del objeto request para evitar consultas repetitivas.
    """
    if request is not None and hasattr(request, '_sede_activa_cache'):
        return request._sede_activa_cache

    sede = None
    try:
        user = getattr(request, 'user', None) if request is not None else None
        if user and getattr(user, 'is_authenticated', False) and not es_superadmin_global(user):
            sede_fija = obtener_sede_asignada_usuario(user)
            if sede_fija:
                sede = sede_fija
                if hasattr(request, 'session') and request.session.get('active_sede_id') != sede.id:
                    request.session['active_sede_id'] = sede.id

        if not sede:
            active_sede_id = (request.session.get('active_sede_id') or request.session.get('sede_activa_id')) if request and hasattr(request, 'session') else None
            if active_sede_id:
                sede = CentroMedico.objects.filter(id=int(active_sede_id), activo=True, eliminado=False).prefetch_related('telefonos').first()

        if not sede:
            # Fallback: Sede marcada como principal o la primera sede activa registrada (no eliminada)
            sede = (
                CentroMedico.objects.filter(es_principal=True, activo=True, eliminado=False).prefetch_related('telefonos').first()
                or CentroMedico.objects.filter(activo=True, eliminado=False).prefetch_related('telefonos').first()
            )
            if sede and request and hasattr(request, 'session'):
                request.session['active_sede_id'] = sede.id
    except Exception:
        sede = None

    if request is not None:
        request._sede_activa_cache = sede

    return sede


def obtener_url_qr(request=None, path='/', token=None):
    """
    Construye la URL pública absoluta óptima para incrustar en los Códigos QR de los tickets de atención.
    1. Si se definió QR_HOST en entorno o settings, lo utiliza con máxima prioridad.
    2. Si la petición proviene de un túnel o proxy inverso (ej. VS Code Dev Tunnels *.devtunnels.ms, ngrok, Cloudflare)
       o si el host no es localhost/127.0.0.1, utiliza el host público y protocolo seguro (https/http) del túnel.
    3. Si la petición proviene directamente de localhost o 127.0.0.1 en la máquina local (sin túnel),
       auto-detecta la IP local LAN de la máquina (ej. 192.168.0.15:8000) para permitir escaneo por Wi-Fi.
    Si se proporciona `token`, lo adjunta como parámetro de consulta `?t=<token>`.
    """
    import os
    import socket
    from urllib.parse import urlencode
    from django.conf import settings

    path = ('/' + path.lstrip('/')) if path else '/'
    if token:
        sep = '&' if '?' in path else '?'
        path = f"{path}{sep}{urlencode({'t': token})}"

    # 1. Host configurado explícitamente en variables de entorno o settings
    env_host = os.getenv('QR_HOST') or getattr(settings, 'QR_HOST', None)
    if env_host:
        env_host = env_host.strip().rstrip('/')
        if env_host.startswith('http://') or env_host.startswith('https://'):
            return f"{env_host}{path}"
        return f"https://{env_host}{path}"

    scheme = 'http'
    raw_host = 'localhost:8000'
    if request is not None:
        try:
            # Detectar protocolo (respetando X-Forwarded-Proto enviado por túneles/proxies)
            if request.is_secure() or request.META.get('HTTP_X_FORWARDED_PROTO') == 'https':
                scheme = 'https'
            else:
                scheme = getattr(request, 'scheme', 'http')

            # Detectar host (priorizando X-Forwarded-Host enviado por Dev Tunnels / proxies)
            forwarded_host = request.META.get('HTTP_X_FORWARDED_HOST')
            if forwarded_host:
                raw_host = forwarded_host.split(',')[0].strip()
            else:
                raw_host = request.get_host()
        except Exception:
            raw_host = 'localhost:8000'

    # 2. Si es un dominio público, túnel (ej. devtunnels.ms) o IP remota:
    host_only = raw_host.split(':')[0].lower()
    if host_only not in ['localhost', '127.0.0.1']:
        return f"{scheme}://{raw_host}{path}"

    # 3. Fallback: Si es loopback local directo, traducir a la IP de red local (Wi-Fi / Ethernet)
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        local_ip = s.getsockname()[0]
        s.close()
        port = raw_host.split(':')[1] if ':' in raw_host else '8000'
        return f"http://{local_ip}:{port}{path}"
    except Exception:
        pass

    return f"http://{raw_host}{path}"


def obtener_host_qr(request=None):
    """
    Retorna el netloc (host:puerto o dominio) resuelto por obtener_url_qr.
    """
    from urllib.parse import urlparse
    url = obtener_url_qr(request, '/')
    return urlparse(url).netloc


def generar_ticket_png(cita, config_ticket=None, sede=None, qr_url=None, request=None):
    """
    Genera una imagen PNG del ticket de atención médica térmica en alta resolución.
    Retorna un buffer BytesIO listo para descarga directa o envío por correo.
    """
    import os
    import io
    import textwrap
    from django.utils import timezone
    from django.conf import settings
    from PIL import Image, ImageDraw, ImageFont
    import qrcode

    if sede is None:
        sede = cita.consultorio.centro_medico if (cita.consultorio and cita.consultorio.centro_medico) else (cita.centro_medico or obtener_sede_activa(request))

    if config_ticket is None:
        from .models import TicketConfig
        config_ticket = TicketConfig.get_solo(sede=sede)

    if qr_url is None:
        from django.urls import reverse
        path_verif = reverse('cita_verificar_qr_view', kwargs={'codigo_cita': cita.codigo_cita})
        qr_url = obtener_url_qr(request, path_verif, token=cita.qr_codigo_seguro)

    width = 540
    img = Image.new('RGB', (width, 1700), color='#FFFFFF')
    draw = ImageDraw.Draw(img)

    # Carga de fuentes con fallback seguro
    try:
        font_mono_lg = ImageFont.truetype(r'C:\Windows\Fonts\consolab.ttf', 24)
        font_mono_md = ImageFont.truetype(r'C:\Windows\Fonts\consolab.ttf', 16)
        font_mono_sm = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 14)
        font_mono_xs = ImageFont.truetype(r'C:\Windows\Fonts\consola.ttf', 12)
        font_bold_num = ImageFont.truetype(r'C:\Windows\Fonts\consolab.ttf', 40)
    except Exception:
        font_mono_lg = ImageFont.load_default()
        font_mono_md = font_mono_lg
        font_mono_sm = font_mono_lg
        font_mono_xs = font_mono_lg
        font_bold_num = font_mono_lg

    def draw_centered(text, y_pos, font, fill='#0f172a', line_spacing=6):
        for line in str(text).split('\n'):
            line_str = line.strip()
            if line_str:
                bbox = draw.textbbox((0, 0), line_str, font=font)
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]
                x = (width - w) // 2
                draw.text((x, y_pos), line_str, fill=fill, font=font)
                y_pos += h + line_spacing
        return y_pos

    def draw_right(text, y_pos, font, fill='#0f172a', margin=35):
        val = str(text).strip()
        bbox = draw.textbbox((0, 0), val, font=font)
        w = bbox[2] - bbox[0]
        x = width - margin - w
        draw.text((x, y_pos), val, fill=fill, font=font)

    y = 25

    # 1. Logotipo corporativo
    if getattr(config_ticket, 'mostrar_logo', True):
        logo_img = None
        if sede and getattr(sede, 'logo', None) and hasattr(sede.logo, 'path') and os.path.exists(sede.logo.path):
            try:
                logo_img = Image.open(sede.logo.path).convert('RGBA')
            except Exception:
                logo_img = None

        if not logo_img:
            default_logo = os.path.join(settings.BASE_DIR, 'static', 'img', 'logo.png')
            if os.path.exists(default_logo):
                try:
                    logo_img = Image.open(default_logo).convert('RGBA')
                except Exception:
                    logo_img = None

        if logo_img:
            logo_img.thumbnail((240, 70), Image.Resampling.LANCZOS)
            logo_x = (width - logo_img.width) // 2
            img.paste(logo_img, (logo_x, y), logo_img)
            y += logo_img.height + 15

    # 2. Encabezado principal
    titulo = getattr(config_ticket, 'titulo', 'CENTRO MÉDICO ESCÓBAR') or 'CENTRO MÉDICO ESCÓBAR'
    y = draw_centered(titulo.upper(), y, font_mono_lg, fill='#0f172a', line_spacing=8)

    subtitulo = getattr(config_ticket, 'subtitulo', 'FICHA DE ATENCIÓN MÉDICA') or 'FICHA DE ATENCIÓN MÉDICA'
    y = draw_centered(subtitulo.upper(), y, font_mono_md, fill='#334155', line_spacing=6)

    # Fecha de emisión
    if getattr(config_ticket, 'mostrar_fecha_emision', True):
        hoy_str = timezone.localtime(timezone.now()).strftime('%d/%m/%Y %H:%M')
        y = draw_centered(hoy_str, y, font_mono_sm, fill='#475569', line_spacing=8)

    # Metadatos institucionales
    if getattr(config_ticket, 'mostrar_sede', True) and sede and getattr(sede, 'nombre', None):
        y = draw_centered(f"Sede: {sede.nombre}", y, font_mono_xs, fill='#334155', line_spacing=4)
    if getattr(config_ticket, 'mostrar_nit', True) and sede and getattr(sede, 'nit', None):
        y = draw_centered(f"NIT: {sede.nit}", y, font_mono_xs, fill='#475569', line_spacing=4)
    if getattr(config_ticket, 'mostrar_telefono', True) and sede and getattr(sede, 'telefono', None):
        y = draw_centered(f"Telf: {sede.telefono}", y, font_mono_xs, fill='#475569', line_spacing=4)
    if getattr(config_ticket, 'mostrar_direccion', True) and sede and getattr(sede, 'direccion', None):
        for line in textwrap.wrap(sede.direccion, width=50):
            y = draw_centered(line, y, font_mono_xs, fill='#64748b', line_spacing=3)

    y += 10
    draw.line([(30, y), (width - 30, y)], fill='#0f172a', width=2)
    y += 18

    # 3. Filas de Datos Clínicos
    paciente_nombre = cita.paciente.persona.get_nombre_completo() if (hasattr(cita.paciente, 'persona') and cita.paciente.persona) else cita.paciente.email
    paciente_ci = cita.paciente.persona.get_documento_formateado() if (hasattr(cita.paciente, 'persona') and cita.paciente.persona) else '-'
    dr_nombre = cita.medico.persona.get_nombre_completo() if (hasattr(cita.medico, 'persona') and cita.medico.persona) else str(cita.medico)
    consultorio_str = f"{cita.consultorio.nombre} (Piso {cita.consultorio.piso})" if cita.consultorio else "Por asignar"

    filas = [
        ("1. PACIENTE", paciente_nombre),
        ("2. C.I. / DOC", paciente_ci),
        ("3. SERVICIO", cita.tipo_atencion.upper()),
        ("4. MÉDICO", formatear_nombre_doctor(dr_nombre)),
        ("5. CONSULTORIO", consultorio_str),
        ("6. FECHA ATENCIÓN", cita.fecha.strftime('%d/%m/%Y')),
        ("7. HORARIO", f"{cita.hora_inicio.strftime('%H:%M')} - {cita.hora_fin.strftime('%H:%M')}"),
        ("8. ESTADO", cita.get_estado_display().upper()),
    ]

    for label, valor in filas:
        draw.text((35, y), label, fill='#334155', font=font_mono_sm)
        val_str = str(valor)
        if len(val_str) > 28:
            val_str = val_str[:26] + '..'
        draw_right(val_str, y, font_mono_md, fill='#0f172a', margin=35)
        y += 25

    y += 5
    draw.line([(30, y), (width - 30, y)], fill='#0f172a', width=2)
    y += 20

    # 4. Sección Hero: Ficha y Código
    draw.text((35, y + 10), "FICHA ATENCIÓN:", fill='#0f172a', font=font_mono_md)
    draw_right(f"# {cita.numero_ficha:02d}", y + 5, font_bold_num, fill='#0f172a', margin=35)
    y += 48

    draw.text((35, y), "CÓDIGO DE RESERVA:", fill='#475569', font=font_mono_sm)
    draw_right(cita.codigo_cita, y, font_mono_md, fill='#0f172a', margin=35)
    y += 26

    draw.line([(30, y), (width - 30, y)], fill='#0f172a', width=2)
    y += 20

    # 5. Código QR de Verificación
    if getattr(config_ticket, 'mostrar_qr', True):
        qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=5, border=1)
        qr.add_data(qr_url)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white").convert('RGB')
        qr_x = (width - qr_img.width) // 2
        img.paste(qr_img, (qr_x, y))
        y += qr_img.height + 12

        y = draw_centered(f"#{cita.codigo_cita}#", y, font_mono_sm, fill='#334155', line_spacing=4)
        y = draw_centered("PASE DIGITAL / CHECK-IN EN RECEPCIÓN", y, font_mono_xs, fill='#64748b', line_spacing=8)

        draw.line([(30, y), (width - 30, y)], fill='#94a3b8', width=1)
        y += 18

    # 6. Instrucciones al pie
    msg_pie = getattr(config_ticket, 'mensaje_pie', '') or 'Favor presentarse 15 minutos antes de su horario.\nPresente este comprobante en recepción al llegar.'
    for line in msg_pie.split('\n'):
        if line.strip():
            y = draw_centered(line.strip(), y, font_mono_xs, fill='#475569', line_spacing=4)

    y += 8
    y = draw_centered("SISTEMA MÉDICO ESCÓBAR · TICKETING POS", y, font_mono_xs, fill='#94a3b8', line_spacing=12)
    y += 16

    final_img = img.crop((0, 0, width, y))

    buffer = io.BytesIO()
    final_img.save(buffer, format='PNG', optimize=True)
    buffer.seek(0)
    return buffer

