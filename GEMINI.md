# GEMINI.md — REGLAS MAESTRAS DE DESARROLLO Y SISTEMA DE DISEÑO
## Centro Médico Escobar (Django 4.2 LTS + Python 3.12.10)

Este archivo rige de forma obligatoria para el asistente de IA en este proyecto. Todo código generado debe apegarse estrictamente a estos lineamientos.

---

## 1. SISTEMA DE DISEÑO VISUAL OBLIGATORIO (NO CREAR INTERFACES DESDE CERO)

Toda nueva pantalla, plantilla o componente HTML debe construirse usando el **Sistema de Diseño Oficial de Centro Médico Escobar** documentado en la skill:
👉 [centro-medico-ui](file:///.agent/skills/centro-medico-ui/SKILL.md)

### Reglas de Oro de Interfaz:
1. **Herencia Estricta**: Toda vista del panel interno hereda de `base.html` e implementa obligatoriamente:
   - `{% block title %}`
   - `{% block breadcrumb %}`
   - `{% block extra_css %}`
   - `{% block content %}`
   - `{% block extra_js %}`
2. **Cero Fondos/Colores Estáticos**:
   - **PROHIBIDO** usar `bg-white`, `bg-gray-100`, `text-black` o `text-gray-900` directamente en contenedores o textos del sistema.
   - **OBLIGATORIO** usar tokens semánticos compatibles con los 15 temas de color y el modo oscuro/claro:
     - Fondo de tarjetas: `bg-card`
     - Borde de tarjetas: `border border-card`
     - Textos principales: `text-title-custom`
     - Textos secundarios: `text-subtitle-custom`
     - Textos atenuados/fechas: `text-muted-custom`
     - Colores primarios dinámicos: `bg-primary`, `text-primary`, `bg-primary-rgba`, `var(--primary)`
3. **Contenedor Principal Estilo Hope UI / M3**:
   - Las tarjetas principales deben usar: `p-6 md:p-8 rounded-[28px] bg-card border border-card shadow-lg transition-all duration-300 space-y-5`.
4. **DataTables y Tablas**:
   - Deben estar envueltas en contenedores responsivos con `table table-hover align-middle w-full min-w-[900px]`.
   - Inicializar siempre con `responsive: true` y clases de `static/css/libs/datatables.css`.
5. **Notificaciones y Asincronía**:
   - Toda petición asíncrona (`fetch` / AJAX) debe retornar formato JSON estandarizado:
     `{"ok": true|false, "mensaje": "...", "data": {...}}` y conectarse a **SweetAlert2**.

---

## 2. PROTOCOLO ANTI-ALUCINACIÓN Y PRE-CHEQUEO OBLIGATORIO

1. **PROHIBIDO ADIVINAR EL ESQUEMA**: No inventar nombres de modelos, campos, rutas de `urls.py`, variables de contexto ni paquetes que no figuren en el proyecto o en `requirements.txt`.
2. **VERIFICACIÓN DE CONTEXTO**: Antes de escribir código, verificar:
   - Archivos exactos a modificar o crear.
   - Modelos y campos existentes en `apps/*/models.py`.
   - Si falta información crítica, detenerse y consultar antes de generar código roto.
3. **CERO PLACEHOLDERS**: Prohibido entregar comentarios perezosos como `// continuar igual`, `# resto del código` o `<!-- logica aquí -->`. El código debe ser 100% completo, funcional y ejecutable.

---

## 3. MODULARIDAD Y ARCHIVOS ESTÁTICOS

1. **Cero CSS/JS Inline Masivo**: Cualquier bloque que supere las 15-20 líneas debe residir en `/static/css/` o `/static/js/` e incluirse mediante `extra_css` o `extra_js`.
2. **Procesamiento de Imágenes en Memoria**:
   - Para evitar `PermissionError: [WinError 32]` en Windows, procesar avatares e imágenes en RAM usando `io.BytesIO()` y `Pillow` (formato WebP optimizado) antes de guardar.

---

## 4. BASE DE DATOS (3NF) Y SEGURIDAD

1. **Normalización (3NF)**: Esquemas normalizados, llaves foráneas con `on_delete=models.PROTECT` en datos clínicos.
2. **Nombres en Español**: Modelos con `db_table` explícito (ej. `db_table = 'clinica_consultorios'`), `verbose_name` e índices de búsqueda frecuente.
3. **Zonas Horarias**: Usar `django.utils.timezone.now` y `timezone.localdate()`. Prohibido `datetime.now()` sin zona horaria.
4. **Concurrencia**: En operaciones críticas (asignación de turnos, emisión de fichas, descuentos de inventario), usar obligatoriamente `@transaction.atomic` y `select_for_update()`.
5. **Autenticación**: `USERNAME_FIELD = 'email'`. Vistas protegidas con `@login_required` o `LoginRequiredMixin`.
