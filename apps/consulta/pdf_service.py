import base64
import io
import logging
import os
from urllib.parse import unquote

from django.conf import settings
from django.utils import timezone
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from xml.sax.saxutils import escape

from apps.clinica.helpers import formatear_nombre_doctor
from apps.clinica.models import ReportHeaderConfig
from apps.triaje.fuzzy_engine import calcular_edad

logger = logging.getLogger(__name__)


def _bytes_imagen_a_png_buffer(raw_bytes):
    """
    Convierte cualquier imagen soportada por Pillow (WebP, JPEG, PNG, etc.)
    a un buffer PNG en memoria compatible con ReportLab.
    """
    img = PILImage.open(io.BytesIO(raw_bytes))
    if img.mode in ('RGBA', 'LA'):
        fondo = PILImage.new('RGB', img.size, (255, 255, 255))
        fondo.paste(img, mask=img.split()[-1])
        img = fondo
    elif img.mode == 'P':
        img = img.convert('RGBA')
        fondo = PILImage.new('RGB', img.size, (255, 255, 255))
        fondo.paste(img, mask=img.split()[-1])
        img = fondo
    elif img.mode != 'RGB':
        img = img.convert('RGB')

    out = io.BytesIO()
    img.save(out, format='PNG')
    out.seek(0)
    return out, img.size


def _resolver_firma_bytes(firma_valor):
    """
    Resuelve `Persona.firma_digital` de forma defensiva:
    soporta `data:image/...;base64,...` y rutas `/media/...` en disco.
    """
    if not firma_valor or not isinstance(firma_valor, str):
        return None
    valor = firma_valor.strip()
    if not valor:
        return None

    try:
        if valor.startswith('data:image') and ';base64,' in valor:
            _, b64_data = valor.split(';base64,', 1)
            return base64.b64decode(b64_data)

        media_url = getattr(settings, 'MEDIA_URL', '/media/') or '/media/'
        media_root = str(getattr(settings, 'MEDIA_ROOT', '') or '')
        if media_root and valor.startswith(media_url):
            rel_path = unquote(valor[len(media_url):]).lstrip('/\\')
            full_path = os.path.normpath(os.path.join(media_root, rel_path))
            if full_path.startswith(os.path.normpath(media_root)) and os.path.isfile(full_path):
                with open(full_path, 'rb') as fh:
                    return fh.read()
        elif os.path.isfile(valor):
            with open(valor, 'rb') as fh:
                return fh.read()
    except Exception:
        logger.debug('No se pudo cargar la firma digital para la receta PDF.', exc_info=True)
    return None


def _resolver_logo_buffer(sede, max_w=2.4 * cm, max_h=2.0 * cm):
    """Obtiene el logotipo institucional en formato Image de ReportLab de manera segura."""
    raw_bytes = None
    try:
        if sede and getattr(sede, 'logo', None) and sede.logo.name:
            with sede.logo.open('rb') as fh:
                raw_bytes = fh.read()
        else:
            fallback = os.path.join(settings.BASE_DIR, 'static', 'img', 'logo.png')
            if os.path.isfile(fallback):
                with open(fallback, 'rb') as fh:
                    raw_bytes = fh.read()
    except Exception:
        logger.debug('No se pudo abrir el logotipo institucional para la receta PDF.', exc_info=True)
        return None

    if not raw_bytes:
        return None

    try:
        buf, (w, h) = _bytes_imagen_a_png_buffer(raw_bytes)
        if w <= 0 or h <= 0:
            return None
        scale = min(max_w / float(w), max_h / float(h))
        return Image(buf, width=w * scale, height=h * scale)
    except Exception:
        logger.debug('No se pudo procesar el logotipo institucional para ReportLab.', exc_info=True)
        return None


def _resolver_firma_image(persona, max_w=4.6 * cm, max_h=1.9 * cm):
    """Construye un Image de ReportLab para la firma digital del médico."""
    if not persona or not getattr(persona, 'firma_digital', None):
        return None
    raw_bytes = _resolver_firma_bytes(persona.firma_digital)
    if not raw_bytes:
        return None
    try:
        buf, (w, h) = _bytes_imagen_a_png_buffer(raw_bytes)
        if w <= 0 or h <= 0:
            return None
        scale = min(max_w / float(w), max_h / float(h))
        return Image(buf, width=w * scale, height=h * scale)
    except Exception:
        logger.debug('No se pudo renderizar la firma digital en ReportLab.', exc_info=True)
        return None


def _p(texto, style):
    """Envuelve texto escapado preservando saltos de línea para Paragraph."""
    seguro = escape(str(texto or '')).replace('\r\n', '\n').replace('\n', '<br/>')
    return Paragraph(seguro, style)


def generar_receta_pdf(receta):
    """
    Genera el PDF de la Receta Digital usando ReportLab en memoria (BytesIO).
    Utiliza la configuración institucional `ReportHeaderConfig` de la sede de la cita
    y la firma digital del médico tratante cuando está disponible.

    Retorna:
        bytes: Contenido binario del archivo PDF (%PDF-...).
    """
    consulta = receta.consulta
    cita = consulta.cita
    sede = cita.centro_medico or (cita.consultorio.centro_medico if cita.consultorio else None)
    header_cfg = ReportHeaderConfig.get_solo(sede=sede)
    detalles = list(receta.detalles.all().order_by('orden', 'id'))

    paciente_persona = getattr(cita.paciente, 'persona', None)
    medico_user = consulta.medico or cita.medico
    medico_persona = getattr(medico_user, 'persona', None)

    paciente_nombre = paciente_persona.get_nombre_completo() if paciente_persona else cita.paciente.email
    paciente_doc = paciente_persona.get_documento_formateado() if paciente_persona else 'Sin documento'
    edad = calcular_edad(paciente_persona.fecha_nacimiento) if (paciente_persona and paciente_persona.fecha_nacimiento) else None
    edad_txt = f"{edad} años" if edad is not None else "No registrada"

    medico_nombre_raw = medico_persona.get_nombre_completo() if medico_persona else medico_user.email
    medico_nombre = formatear_nombre_doctor(medico_nombre_raw)
    servicio = cita.especialidad.nombre if cita.especialidad else (cita.tipo_atencion or 'Consulta General')
    consultorio_nombre = cita.consultorio.nombre if cita.consultorio else 'Consultorio General'
    fecha_emision_local = timezone.localtime(receta.fecha_emision) if receta.fecha_emision else timezone.localtime(timezone.now())

    color_primario = colors.HexColor('#0f766e')
    color_primario_suave = colors.HexColor('#f0fdfa')
    color_borde = colors.HexColor('#cbd5e1')
    color_texto = colors.HexColor('#0f172a')
    color_muted = colors.HexColor('#475569')

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.4 * cm,
        bottomMargin=1.6 * cm,
        title=f"Receta Digital {receta.codigo_receta}",
        author=header_cfg.titulo or 'Centro Médico Escóbar',
    )

    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        'RecetaTitulo',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=18,
        textColor=color_primario,
        spaceAfter=2,
    )
    st_subtitulo = ParagraphStyle(
        'RecetaSubtitulo',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11,
        textColor=color_muted,
    )
    st_meta_right = ParagraphStyle(
        'RecetaMetaRight',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11.5,
        textColor=color_texto,
        alignment=TA_RIGHT,
    )
    st_seccion = ParagraphStyle(
        'RecetaSeccion',
        parent=styles['Heading3'],
        fontName='Helvetica-Bold',
        fontSize=9,
        leading=12,
        textColor=color_primario,
        spaceBefore=8,
        spaceAfter=4,
    )
    st_label = ParagraphStyle(
        'RecetaLabel',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=9.5,
        textColor=color_muted,
    )
    st_valor = ParagraphStyle(
        'RecetaValor',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=color_texto,
    )
    st_valor_bold = ParagraphStyle(
        'RecetaValorBold',
        parent=st_valor,
        fontName='Helvetica-Bold',
    )
    st_tbl_hdr = ParagraphStyle(
        'RecetaTblHdr',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.white,
    )
    st_tbl_cell = ParagraphStyle(
        'RecetaTblCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.3,
        leading=11,
        textColor=color_texto,
    )
    st_firma = ParagraphStyle(
        'RecetaFirma',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11,
        textColor=color_texto,
        alignment=TA_CENTER,
    )
    st_pie = ParagraphStyle(
        'RecetaPie',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.5,
        leading=10,
        textColor=color_muted,
        alignment=TA_CENTER,
    )

    story = []

    # 1. Encabezado institucional
    logo_img = _resolver_logo_buffer(sede) if header_cfg.mostrar_logo else None
    info_lineas = []
    info_lineas.append(Paragraph(escape(header_cfg.titulo or 'CENTRO MÉDICO ESCÓBAR'), st_titulo))
    if header_cfg.subtitulo:
        info_lineas.append(Paragraph(escape(header_cfg.subtitulo), st_subtitulo))
    if header_cfg.mostrar_sede and sede:
        sede_txt = f"Sede: {sede.nombre}"
        if sede.direccion:
            sede_txt += f" · {sede.direccion}"
        if sede.nit:
            sede_txt += f" · NIT: {sede.nit}"
        info_lineas.append(Paragraph(escape(sede_txt), st_subtitulo))

    meta_lineas = [
        f"RECETA DIGITAL",
        f"Código: {receta.codigo_receta}",
        f"Ficha #{cita.numero_ficha:02d} ({cita.codigo_cita})",
    ]
    if header_cfg.mostrar_fecha:
        meta_lineas.append(f"Emisión: {fecha_emision_local.strftime('%d/%m/%Y %H:%M')}")

    meta_para = _p('\n'.join(meta_lineas), st_meta_right)

    ancho_util = letter[0] - 3.2 * cm
    if logo_img:
        hdr_tbl = Table(
            [[logo_img, info_lineas, meta_para]],
            colWidths=[2.6 * cm, ancho_util - 7.6 * cm, 5.0 * cm],
        )
        hdr_tbl.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
    else:
        hdr_tbl = Table(
            [[info_lineas, meta_para]],
            colWidths=[ancho_util - 5.2 * cm, 5.2 * cm],
        )
        hdr_tbl.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 2),
            ('RIGHTPADDING', (0, 0), (-1, -1), 2),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))

    story.append(hdr_tbl)
    story.append(Spacer(1, 0.25 * cm))
    story.append(HRFlowable(width='100%', thickness=1.5, color=color_primario, spaceAfter=8))

    # 2. Datos del paciente y de la cita
    datos_pac_tbl = Table(
        [
            [
                [_p('PACIENTE', st_label), _p(paciente_nombre, st_valor_bold)],
                [_p('DOCUMENTO', st_label), _p(paciente_doc, st_valor)],
                [_p('EDAD', st_label), _p(edad_txt, st_valor)],
            ],
            [
                [_p('ESPECIALIDAD / SERVICIO', st_label), _p(servicio, st_valor_bold)],
                [_p('MÉDICO TRATANTE', st_label), _p(medico_nombre, st_valor)],
                [_p('CONSULTORIO', st_label), _p(consultorio_nombre, st_valor)],
            ],
        ],
        colWidths=[ancho_util * 0.44, ancho_util * 0.30, ancho_util * 0.26],
    )
    datos_pac_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), color_primario_suave),
        ('BOX', (0, 0), (-1, -1), 0.75, color_borde),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(datos_pac_tbl)

    # 3. Diagnóstico clínico
    story.append(Paragraph('DIAGNÓSTICO CLÍNICO', st_seccion))
    dx_tbl = Table(
        [[_p(consulta.diagnostico or 'Sin diagnóstico registrado.', st_valor)]],
        colWidths=[ancho_util],
    )
    dx_tbl.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.75, color_borde),
        ('LEFTPADDING', (0, 0), (-1, -1), 9),
        ('RIGHTPADDING', (0, 0), (-1, -1), 9),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('BACKGROUND', (0, 0), (-1, -1), colors.white),
    ]))
    story.append(dx_tbl)

    # 4. Prescripción / Tabla de medicamentos
    story.append(Paragraph('Rp / PRESCRIPCIÓN MÉDICA', st_seccion))
    if detalles:
        filas = [[
            Paragraph('#', ParagraphStyle('hdrC', parent=st_tbl_hdr, alignment=TA_CENTER)),
            Paragraph('MEDICAMENTO / CONCENTRACIÓN', st_tbl_hdr),
            Paragraph('DOSIS', st_tbl_hdr),
            Paragraph('FRECUENCIA', st_tbl_hdr),
            Paragraph('DURACIÓN', st_tbl_hdr),
            Paragraph('CANT.', ParagraphStyle('hdrCant', parent=st_tbl_hdr, alignment=TA_CENTER)),
        ]]
        for idx, item in enumerate(detalles, start=1):
            med_txt = item.medicamento
            if item.concentracion:
                med_txt = f"{item.medicamento}\n({item.concentracion})"
            filas.append([
                Paragraph(str(idx), ParagraphStyle('numC', parent=st_tbl_cell, alignment=TA_CENTER)),
                _p(med_txt, st_tbl_cell),
                _p(item.dosis, st_tbl_cell),
                _p(item.frecuencia, st_tbl_cell),
                _p(item.duracion or '-', st_tbl_cell),
                Paragraph(str(item.cantidad), ParagraphStyle('cantC', parent=st_tbl_cell, alignment=TA_CENTER)),
            ])

        med_tbl = Table(
            filas,
            colWidths=[
                ancho_util * 0.06,
                ancho_util * 0.34,
                ancho_util * 0.17,
                ancho_util * 0.19,
                ancho_util * 0.15,
                ancho_util * 0.09,
            ],
            repeatRows=1,
        )
        med_tbl.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), color_primario),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
            ('BOX', (0, 0), (-1, -1), 0.75, color_borde),
            ('INNERGRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#e2e8f0')),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ]))
        story.append(med_tbl)
    else:
        story.append(_p('Receta emitida únicamente con indicaciones generales (sin medicamentos farmacológicos).', st_valor))

    # 5. Indicaciones generales
    indicaciones_txt = (receta.indicaciones_generales or '').strip()
    plan_txt = (consulta.indicaciones or '').strip()
    if indicaciones_txt or plan_txt:
        story.append(Paragraph('INDICACIONES Y PLAN DE MANEJO', st_seccion))
        bloque_ind = []
        if indicaciones_txt:
            bloque_ind.append(indicaciones_txt)
        if plan_txt and plan_txt != indicaciones_txt:
            bloque_ind.append(plan_txt)
        ind_tbl = Table(
            [[_p('\n\n'.join(bloque_ind), st_valor)]],
            colWidths=[ancho_util],
        )
        ind_tbl.setStyle(TableStyle([
            ('BOX', (0, 0), (-1, -1), 0.75, color_borde),
            ('LEFTPADDING', (0, 0), (-1, -1), 9),
            ('RIGHTPADDING', (0, 0), (-1, -1), 9),
            ('TOPPADDING', (0, 0), (-1, -1), 7),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ]))
        story.append(ind_tbl)

    # 6. Firma digital del médico
    story.append(Spacer(1, 1.4 * cm))
    firma_img = _resolver_firma_image(medico_persona)
    celda_firma = []
    if firma_img:
        firma_img.hAlign = 'CENTER'
        celda_firma.append(firma_img)
    else:
        celda_firma.append(Spacer(1, 1.1 * cm))
    celda_firma.append(HRFlowable(width='85%', thickness=0.8, color=color_texto, spaceBefore=2, spaceAfter=4))
    celda_firma.append(Paragraph(f"<b>{escape(medico_nombre)}</b>", st_firma))
    celda_firma.append(Paragraph(escape(servicio), ParagraphStyle('fServ', parent=st_firma, fontSize=7.5, textColor=color_muted)))
    celda_firma.append(Paragraph('Firma y Sello Médico', ParagraphStyle('fSub', parent=st_firma, fontSize=7.2, textColor=color_muted)))

    firma_tbl = Table(
        [['', celda_firma]],
        colWidths=[ancho_util * 0.52, ancho_util * 0.48],
    )
    firma_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
    ]))
    story.append(firma_tbl)

    story.append(Spacer(1, 0.8 * cm))
    story.append(HRFlowable(width='100%', thickness=0.5, color=color_borde, spaceAfter=5))
    pie_txt = (
        f"Documento clínico emitido digitalmente · Código de verificación: {receta.codigo_receta} · "
        f"No modifique dosis ni duración sin consultar a su médico."
    )
    story.append(Paragraph(escape(pie_txt), st_pie))

    doc.build(story)
    return buffer.getvalue()
