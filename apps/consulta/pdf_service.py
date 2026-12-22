import base64
import io
import logging
import os
import re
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
    KeepTogether,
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


def _resolver_paleta_pdf(usar_color_tema, theme_color=None):
    """
    Construye la paleta visual del PDF respetando `ReportHeaderConfig.usar_color_tema`.
    En modo clásico (False) usa tonos carbón/gris neutros para ahorrar tinta.
    """
    color_texto = colors.HexColor('#0f172a')
    color_muted = colors.HexColor('#475569')
    color_borde = colors.HexColor('#cbd5e1')

    if usar_color_tema:
        hex_val = str(theme_color or '').strip()
        if not re.match(r'^#[0-9a-fA-F]{6}$', hex_val):
            hex_val = '#0f766e'
        r = int(hex_val[1:3], 16)
        g = int(hex_val[3:5], 16)
        b = int(hex_val[5:7], 16)
        suave_hex = f"#{int(255 * 0.92 + r * 0.08):02x}{int(255 * 0.92 + g * 0.08):02x}{int(255 * 0.92 + b * 0.08):02x}"
        luminancia = 0.299 * r + 0.587 * g + 0.114 * b
        primario = colors.HexColor(hex_val)
        return {
            'primario': primario,
            'primario_suave': colors.HexColor(suave_hex),
            'subtitulo': primario,
            'linea_hdr': primario,
            'tbl_hdr_txt': color_texto if luminancia > 190 else colors.white,
            'borde': color_borde,
            'texto': color_texto,
            'muted': color_muted,
        }

    return {
        'primario': colors.HexColor('#1e293b'),
        'primario_suave': colors.HexColor('#f8fafc'),
        'subtitulo': colors.HexColor('#334155'),
        'linea_hdr': colors.HexColor('#0f172a'),
        'tbl_hdr_txt': colors.white,
        'borde': color_borde,
        'texto': color_texto,
        'muted': color_muted,
    }


def generar_receta_pdf(receta, theme_color=None, incluir_firma=True):
    """
    Genera el PDF de la Receta Digital usando ReportLab en memoria (BytesIO).
    Aplica la configuración institucional `ReportHeaderConfig` de la sede de la cita,
    incluye la firma digital solo si está disponible y habilitada, y dibuja el pie de
    página fijo al final de cada hoja.

    Retorna:
        bytes: Contenido binario del archivo PDF (%PDF-...).
    """
    consulta = receta.consulta
    cita = consulta.cita
    sede = cita.centro_medico or (cita.consultorio.centro_medico if cita.consultorio else None)
    header_cfg = ReportHeaderConfig.get_solo(sede=sede)
    sede_efectiva = sede or header_cfg.centro_medico
    sede_nombre = sede_efectiva.nombre if sede_efectiva else (header_cfg.titulo or 'Centro Médico Escóbar')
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

    paleta = _resolver_paleta_pdf(bool(header_cfg.usar_color_tema), theme_color=theme_color)
    color_primario = paleta['primario']
    color_primario_suave = paleta['primario_suave']
    color_borde = paleta['borde']
    color_texto = paleta['texto']
    color_muted = paleta['muted']

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.4 * cm,
        bottomMargin=2.4 * cm,
        title=f"Receta Digital {receta.codigo_receta}",
        author=header_cfg.titulo or 'Centro Médico Escóbar',
    )

    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        'RecetaTitulo',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=12.5,
        leading=15,
        textColor=color_texto,
        spaceAfter=1.5,
    )
    st_subtitulo = ParagraphStyle(
        'RecetaSubtitulo',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10.2,
        textColor=paleta['subtitulo'],
        spaceAfter=2,
    )
    st_sede_info = ParagraphStyle(
        'RecetaSedeInfo',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.8,
        leading=10,
        textColor=color_muted,
    )
    st_meta_titulo = ParagraphStyle(
        'RecetaMetaTitulo',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=11.5,
        textColor=color_texto,
        alignment=TA_RIGHT,
        spaceAfter=2,
    )
    st_meta_linea = ParagraphStyle(
        'RecetaMetaLinea',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7.3,
        leading=9.2,
        textColor=color_muted,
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
        textColor=paleta['tbl_hdr_txt'],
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

    story = []

    # 1. Encabezado institucional alineado 1:1 con Membrete de Reportes Clínicos
    logo_img = _resolver_logo_buffer(sede_efectiva, max_w=2.2 * cm, max_h=1.6 * cm) if header_cfg.mostrar_logo else None
    info_lineas = [Paragraph(escape((header_cfg.titulo or 'CENTRO MÉDICO').upper()), st_titulo)]
    if header_cfg.subtitulo:
        info_lineas.append(Paragraph(escape(header_cfg.subtitulo.upper()), st_subtitulo))
    if header_cfg.mostrar_sede and sede_efectiva:
        info_lineas.append(Paragraph(escape(f"Establecimiento: {sede_efectiva.nombre}"), st_sede_info))

    meta_bloque = [
        Paragraph('RECETA MÉDICA', st_meta_titulo),
        Paragraph(
            f"<b>Código:</b> {escape(receta.codigo_receta)} · <b>Ficha:</b> #{cita.numero_ficha:02d}",
            st_meta_linea,
        ),
    ]
    if header_cfg.mostrar_fecha:
        meta_bloque.append(Paragraph(
            f"<b>Fecha:</b> {escape(fecha_emision_local.strftime('%d/%m/%Y %H:%M'))}",
            st_meta_linea,
        ))
    if sede_efectiva:
        if sede_efectiva.nit:
            meta_bloque.append(Paragraph(f"<b>NIT:</b> {escape(sede_efectiva.nit)}", st_meta_linea))
        if sede_efectiva.telefono:
            meta_bloque.append(Paragraph(f"<b>Telf:</b> {escape(sede_efectiva.telefono)}", st_meta_linea))
        if sede_efectiva.direccion:
            meta_bloque.append(Paragraph(f"<b>Dirección:</b> {escape(sede_efectiva.direccion)}", st_meta_linea))

    ancho_util = letter[0] - 3.2 * cm
    ancho_izq = ancho_util * 0.57
    ancho_der = ancho_util - ancho_izq
    if logo_img:
        ancho_logo = 2.4 * cm
        hdr_tbl = Table(
            [[logo_img, info_lineas, meta_bloque]],
            colWidths=[ancho_logo, ancho_izq - ancho_logo, ancho_der],
        )
        hdr_tbl.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('VALIGN', (2, 0), (2, 0), 'TOP'),
            ('LEFTPADDING', (0, 0), (0, 0), 0),
            ('RIGHTPADDING', (0, 0), (0, 0), 6),
            ('LEFTPADDING', (1, 0), (1, 0), 2),
            ('RIGHTPADDING', (1, 0), (1, 0), 8),
            ('LEFTPADDING', (2, 0), (2, 0), 6),
            ('RIGHTPADDING', (2, 0), (2, 0), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))
    else:
        hdr_tbl = Table(
            [[info_lineas, meta_bloque]],
            colWidths=[ancho_izq, ancho_der],
        )
        hdr_tbl.setStyle(TableStyle([
            ('VALIGN', (0, 0), (0, 0), 'MIDDLE'),
            ('VALIGN', (1, 0), (1, 0), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (0, 0), 8),
            ('RIGHTPADDING', (1, 0), (1, 0), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 1),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
        ]))

    story.append(hdr_tbl)
    story.append(Spacer(1, 0.25 * cm))
    story.append(HRFlowable(width='100%', thickness=1.5, color=paleta['linea_hdr'], spaceAfter=8))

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
            ('TEXTCOLOR', (0, 0), (-1, 0), paleta['tbl_hdr_txt']),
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

    # 6. Firma médica (digital opcional o espacio limpio para firma manual al imprimir)
    firma_img = _resolver_firma_image(medico_persona) if incluir_firma else None
    celda_firma = []
    if firma_img:
        firma_img.hAlign = 'CENTER'
        celda_firma.append(firma_img)
        etiqueta_firma = 'Firma Digital y Sello Médico'
    else:
        celda_firma.append(Spacer(1, 1.8 * cm))
        etiqueta_firma = 'Firma y Sello Médico'
    celda_firma.append(HRFlowable(width='85%', thickness=0.8, color=color_texto, spaceBefore=2, spaceAfter=4))
    celda_firma.append(Paragraph(f"<b>{escape(medico_nombre)}</b>", st_firma))
    celda_firma.append(Paragraph(escape(servicio), ParagraphStyle('fServ', parent=st_firma, fontSize=7.5, textColor=color_muted)))
    celda_firma.append(Paragraph(etiqueta_firma, ParagraphStyle('fSub', parent=st_firma, fontSize=7.2, textColor=color_muted)))

    firma_tbl = Table(
        [['', celda_firma]],
        colWidths=[ancho_util * 0.52, ancho_util * 0.48],
    )
    firma_tbl.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
        ('ALIGN', (1, 0), (1, 0), 'CENTER'),
    ]))
    story.append(KeepTogether([Spacer(1, 1.0 * cm), firma_tbl]))

    # Pie de página fijo al final de cada hoja
    pie_central = (
        f"Documento clínico emitido por {sede_nombre} · Código: {receta.codigo_receta} · "
        f"No modifique dosis ni duración sin consultar a su médico."
    )

    def _dibujar_pie_pagina(canvas, doc_obj):
        canvas.saveState()
        ancho_pag = letter[0]
        x_izq = doc_obj.leftMargin
        x_der = ancho_pag - doc_obj.rightMargin
        x_centro = ancho_pag / 2.0

        canvas.setStrokeColor(colors.HexColor('#cbd5e1'))
        canvas.setLineWidth(0.6)
        canvas.line(x_izq, 1.80 * cm, x_der, 1.80 * cm)

        canvas.setFont('Helvetica', 7.5)
        canvas.setFillColor(colors.HexColor('#475569'))
        canvas.drawCentredString(x_centro, 1.38 * cm, pie_central)

        canvas.setFont('Helvetica', 7)
        canvas.setFillColor(colors.HexColor('#64748b'))
        canvas.drawString(x_izq, 0.95 * cm, 'Válido para dispensación médica · Conserve esta receta.')
        canvas.drawRightString(x_der, 0.95 * cm, f"Página {doc_obj.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_dibujar_pie_pagina, onLaterPages=_dibujar_pie_pagina)
    return buffer.getvalue()
