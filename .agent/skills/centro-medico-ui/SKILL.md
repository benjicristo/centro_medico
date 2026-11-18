---
name: centro-medico-ui
description: >-
  Sistema de diseño e interfaces estandarizadas de Centro Médico Escobar.
  Usar obligatoriamente siempre que se creen, modifiquen o amplíen vistas, plantillas HTML,
  formularios, tablas, tarjetas, modales o componentes de interfaz de usuario del sistema.
---

# Sistema de Diseño Oficial — Centro Médico Escobar
Guía de componentes, tokens semánticos y estructuras reutilizables para garantizar consistencia visual absoluta en todas las pantallas del sistema hospitalario (basado en Hope UI + Material Design 3).

--------------------------------------------------------------------------------

## 1. Estructura Canónica de una Plantilla HTML

Toda nueva vista del sistema debe crearse utilizando obligatoriamente este esqueleto base, extendiendo de `base.html`:

```django
{% extends 'base.html' %}
{% load static %}

{% block title %}Nombre del Módulo - Centro Médico{% endblock %}
{% block breadcrumb %}Categoría / Nombre del Módulo{% endblock %}

{% block extra_css %}
<!-- Hojas de estilo específicas del módulo si son requeridas -->
<link rel="stylesheet" href="{% static 'vendor/datatables/jquery.dataTables.min.css' %}">
<link rel="stylesheet" href="{% static 'vendor/datatables/responsive.dataTables.min.css' %}">
<link rel="stylesheet" href="{% static 'css/libs/datatables.css' %}?v=1.0.9">
{% endblock %}

{% block content %}
<div class="space-y-6">
    <!-- Componentes de la vista colocados aquí -->
</div>
{% endblock %}

{% block extra_js %}
<!-- Scripts específicos del módulo -->
<script src="{% static 'vendor/datatables/jquery.dataTables.min.js' %}"></script>
<script src="{% static 'vendor/datatables/dataTables.responsive.min.js' %}"></script>
<script>
    document.addEventListener('DOMContentLoaded', function() {
        // Inicialización del módulo
    });
</script>
{% endblock %}
```

--------------------------------------------------------------------------------

## 2. Tokens Semánticos de Color (Multi-Tema y Modo Oscuro)

**REGLA ESTRICTA:** No utilices clases estáticas como `bg-white`, `bg-gray-100`, `text-black` o `text-gray-900`. El sistema soporta 15 temas de color institucionales y alternancia automática entre modo claro y oscuro. Utiliza siempre los siguientes tokens:

| Elemento | Token / Clase Obligatoria | Comportamiento |
| :--- | :--- | :--- |
| **Fondo de Tarjetas** | `bg-card` | Blanco en modo claro / Azul grafito profundo en modo oscuro |
| **Borde de Tarjetas** | `border border-card` | Borde sutil adaptable que separa las superficies |
| **Títulos Principales** | `text-title-custom` | Máximo contraste legible en claro y oscuro |
| **Subtítulos y Etiquetas** | `text-subtitle-custom` | Contraste medio para subtítulos y textos informativos |
| **Textos Secundarios/Muted** | `text-muted-custom` | Texto atenuado para fechas, descripciones y placeholders |
| **Color Primario (Fondo)** | `bg-primary` | Color activo del tema seleccionado (ej. Teal Institucional `#0f766e`) |
| **Color Primario (Texto)** | `text-primary` | Color de acento para íconos y textos destacados |
| **Color Primario Translúcido** | `bg-primary-rgba` | Fondo con opacidad del 14% para badges y halos de foco |

--------------------------------------------------------------------------------

## 3. Catálogo de Componentes Oficiales

### A. Tarjeta Contenedora Principal (Estilo Hope UI)
Es el contenedor estándar de módulos, tablas y formularios principales:

```html
<div class="p-6 md:p-8 rounded-[28px] bg-card border border-card shadow-lg transition-all duration-300 space-y-5">
    <!-- Contenido del módulo -->
</div>
```

---

### B. Cabecera de Módulo con Acción Principal
Encabezado estándar con título, ícono temático, descripción y botón de acción alineado a la derecha:

```html
<div class="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 border-b border-card pb-5">
    <div class="space-y-1">
        <h2 class="text-xl md:text-2xl font-black text-title-custom m-0 flex items-center gap-2">
            <i class="fa-solid fa-hospital-user text-primary"></i>
            <span>Título del Módulo</span>
        </h2>
        <p class="text-xs text-muted-custom font-medium m-0">
            Descripción clara y concisa de las operaciones que se realizan en esta pantalla.
        </p>
    </div>
    <div class="flex items-center gap-2.5">
        <a href="{% url 'nombre_ruta' %}" class="btn btn-primary px-5 py-2.5 rounded-2xl text-xs font-black uppercase tracking-wider shadow-sm flex items-center gap-2">
            <i class="fa-solid fa-plus text-sm"></i>
            <span>Nuevo Registro</span>
        </a>
    </div>
</div>
```

---

### C. Pestañas de Filtro Rápido Tipo Píldora
Filtros con conteo de registros para segmentar vistas (sedes, estados, fechas):

```html
<div class="flex flex-wrap items-center gap-2 border-b border-card pb-4">
    <!-- Píldora Activa -->
    <a href="?filtro=activo" class="px-4 py-2 rounded-xl text-xs font-bold transition-all duration-150 flex items-center gap-2 border bg-primary text-white border-primary shadow-xs">
        <i class="fa-solid fa-check-circle text-xs"></i>
        <span>Activos</span>
        <span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-white/20 text-white">24</span>
    </a>

    <!-- Píldora Inactiva -->
    <a href="?filtro=pendientes" class="px-4 py-2 rounded-xl text-xs font-bold transition-all duration-150 flex items-center gap-2 border bg-slate-500/5 text-subtitle-custom border-slate-200 dark:border-slate-800 hover:bg-primary/10 hover:text-primary">
        <i class="fa-solid fa-clock text-xs"></i>
        <span>Pendientes</span>
        <span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-primary/10 text-primary">8</span>
    </a>
</div>
```

---

### D. Tabla de Datos DataTable Estilizada
Estructura responsiva con avatares apilados, badges de estado y menú de acciones:

```html
<div class="overflow-x-auto">
    <table id="tabla-modulo" class="table table-hover align-middle w-full min-w-[900px]">
        <thead>
            <tr class="border-b border-card">
                <th class="text-xs font-bold uppercase tracking-wider text-muted-custom py-3.5 px-4 whitespace-nowrap text-start">Elemento / Usuario</th>
                <th class="text-xs font-bold uppercase tracking-wider text-muted-custom py-3.5 px-4 whitespace-nowrap text-start">Categoría / Rol</th>
                <th class="text-xs font-bold uppercase tracking-wider text-muted-custom py-3.5 px-4 whitespace-nowrap text-start">Estado</th>
                <th class="text-xs font-bold uppercase tracking-wider text-muted-custom py-3.5 px-4 text-end whitespace-nowrap">Acciones</th>
            </tr>
        </thead>
        <tbody>
            <tr class="border-b border-card hover:bg-slate-500/5 transition-colors">
                <!-- Avatar + Título Apilado -->
                <td class="py-3 px-4 whitespace-nowrap">
                    <div class="flex items-center gap-3.5">
                        <div class="w-10 h-10 rounded-full bg-primary-rgba text-primary flex items-center justify-center font-black text-xs border border-primary/10 flex-shrink-0">
                            DR
                        </div>
                        <div class="flex flex-col text-start">
                            <span class="text-xs font-extrabold text-title-custom leading-snug">Dr. Carlos Morales</span>
                            <span class="text-[11px] font-medium text-subtitle-custom mt-0.5">Cardiología Clínica</span>
                        </div>
                    </div>
                </td>

                <!-- Badge de Categoría -->
                <td class="py-3 px-4 whitespace-nowrap">
                    <span class="badge bg-primary-rgba text-primary text-[10px] font-black py-1.5 px-3 rounded-full border border-primary/10 uppercase">
                        Médico Especialista
                    </span>
                </td>

                <!-- Badge de Estado -->
                <td class="py-3 px-4 whitespace-nowrap">
                    <span class="badge bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-[10px] font-black py-1.5 px-3 rounded-full border border-emerald-500/20 uppercase">
                        <i class="fa-solid fa-circle text-[8px] mr-1"></i> Disponible
                    </span>
                </td>

                <!-- Botones de Acción -->
                <td class="py-3 px-4 text-end whitespace-nowrap">
                    <div class="flex items-center justify-end gap-1.5">
                        <button type="button" class="btn btn-sm btn-outline-primary rounded-xl px-2.5 py-1 text-xs" title="Editar">
                            <i class="fa-solid fa-pen-to-square"></i>
                        </button>
                        <button type="button" class="btn btn-sm btn-outline-danger rounded-xl px-2.5 py-1 text-xs" title="Eliminar">
                            <i class="fa-solid fa-trash-can"></i>
                        </button>
                    </div>
                </td>
            </tr>
        </tbody>
    </table>
</div>
```

---

### E. Tarjetas de Métricas / KPI (Dashboard)
Tarjetas de estadísticas para la parte superior de paneles de control y resúmenes:

```html
<div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
    <div class="p-5 rounded-2xl bg-card border border-card shadow-sm flex items-center justify-between transition-all duration-200 hover:-translate-y-0.5">
        <div class="space-y-1">
            <span class="text-[11px] font-bold uppercase tracking-wider text-muted-custom">Total Pacientes</span>
            <h3 class="text-2xl font-black text-title-custom m-0">1,284</h3>
            <span class="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
                <i class="fa-solid fa-arrow-up"></i> +12% este mes
            </span>
        </div>
        <div class="w-12 h-12 rounded-2xl bg-primary-rgba text-primary flex items-center justify-center text-xl shrink-0">
            <i class="fa-solid fa-hospital-user"></i>
        </div>
    </div>
</div>
```

---

### F. Formulario Estandarizado (Grid Responsivo + Validaciones)
Inputs estilizados compatibles con Material Design 3 y adaptables a tema oscuro:

```html
<form method="post" class="space-y-6" novalidate>
    {% csrf_token %}
    
    <div class="grid grid-cols-1 md:grid-cols-2 gap-5">
        <!-- Campo de Texto -->
        <div class="space-y-1.5">
            <label class="block text-xs font-bold uppercase tracking-wider text-subtitle-custom">
                Nombre Completo <span class="text-rose-500">*</span>
            </label>
            <div class="relative">
                <span class="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none text-muted-custom text-xs flex items-center justify-center">
                    <i class="fa-solid fa-user"></i>
                </span>
                <input type="text" name="nombres" required
                       class="w-full pl-10 pr-4 py-2.5 rounded-xl border border-card bg-slate-500/5 text-title-custom text-xs font-medium focus:ring-2 focus:ring-primary focus:border-primary transition-all outline-none"
                       placeholder="Ej. Juan Pérez">
            </div>
        </div>

        <!-- Campo Selector -->
        <div class="space-y-1.5">
            <label class="block text-xs font-bold uppercase tracking-wider text-subtitle-custom">
                Especialidad <span class="text-rose-500">*</span>
            </label>
            <select name="especialidad" required
                    class="w-full px-4 py-2.5 rounded-xl border border-card bg-slate-500/5 text-title-custom text-xs font-medium focus:ring-2 focus:ring-primary focus:border-primary transition-all outline-none">
                <option value="">Selecciona una opción...</option>
                <option value="1">Medicina General</option>
                <option value="2">Pediatría</option>
            </select>
        </div>
    </div>

    <!-- Barra de Acciones del Formulario -->
    <div class="flex items-center justify-end gap-3 pt-4 border-t border-card">
        <a href="javascript:history.back()" class="btn btn-outline-secondary px-5 py-2.5 rounded-xl text-xs font-bold uppercase tracking-wider">
            Cancelar
        </a>
        <button type="submit" class="btn btn-primary px-6 py-2.5 rounded-xl text-xs font-black uppercase tracking-wider shadow-sm flex items-center gap-2">
            <i class="fa-solid fa-floppy-disk"></i>
            <span>Guardar Información</span>
        </button>
    </div>
</form>
```

---

### G. Stepper Wizard de Múltiples Pasos
Para procesos por etapas (ej. admisión de pacientes, registro por nodos, configuración de agendas):

```html
<div class="p-4 rounded-2xl bg-card border border-card shadow-sm">
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3">
        <!-- Paso 1 (Activo) -->
        <div class="flex items-center gap-3 p-3 rounded-xl bg-primary-rgba border border-primary/20">
            <div class="w-9 h-9 rounded-full bg-primary text-white font-black text-xs flex items-center justify-center shrink-0">
                1
            </div>
            <div>
                <h4 class="text-xs font-black text-title-custom m-0 uppercase tracking-wide">Paso 1</h4>
                <p class="text-[10px] text-muted-custom font-medium m-0">Datos Generales</p>
            </div>
        </div>

        <!-- Paso 2 (Inactivo) -->
        <div class="flex items-center gap-3 p-3 rounded-xl opacity-60">
            <div class="w-9 h-9 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-600 dark:text-slate-300 font-bold text-xs flex items-center justify-center shrink-0">
                2
            </div>
            <div>
                <h4 class="text-xs font-black text-title-custom m-0 uppercase tracking-wide">Paso 2</h4>
                <p class="text-[10px] text-muted-custom font-medium m-0">Validación Médica</p>
            </div>
        </div>
    </div>
</div>
```

---

### H. Modales de Acción (Bootstrap / M3 Clean)
Ventanas modales consistentes con el diseño de las tarjetas:

```html
<div class="modal fade" id="modal-accion" tabindex="-1" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content rounded-[24px] bg-card border border-card shadow-2xl p-6 space-y-4">
            <div class="flex items-center justify-between border-b border-card pb-3">
                <h5 class="text-base font-black text-title-custom m-0 flex items-center gap-2">
                    <i class="fa-solid fa-circle-info text-primary"></i>
                    <span>Confirmación de Acción</span>
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="text-xs text-subtitle-custom">
                Contenido descriptivo del modal aquí.
            </div>
            <div class="flex items-center justify-end gap-2.5 pt-3 border-t border-card">
                <button type="button" class="btn btn-sm btn-outline-secondary rounded-xl px-4 py-2 text-xs" data-bs-dismiss="modal">
                    Cancelar
                </button>
                <button type="button" class="btn btn-sm btn-primary rounded-xl px-5 py-2 text-xs font-bold uppercase tracking-wider">
                    Confirmar
                </button>
            </div>
        </div>
    </div>
</div>
```

---

### I. Notificaciones Estandarizadas (SweetAlert2)
Para todas las respuestas asíncronas o avisos al usuario:

```javascript
// Éxito
Swal.fire({
    icon: 'success',
    title: '¡Operación Exitosa!',
    text: 'Los cambios fueron registrados en el sistema.',
    confirmButtonColor: 'var(--primary)',
    customClass: { popup: 'rounded-[24px]' }
});

// Error
Swal.fire({
    icon: 'error',
    title: 'Error de Validación',
    text: 'No fue posible completar la solicitud. Verifica los datos ingresados.',
    confirmButtonColor: 'var(--primary)',
    customClass: { popup: 'rounded-[24px]' }
});
```

--------------------------------------------------------------------------------

## 4. Checklist de Verificación para Toda Nueva Interfaz

Antes de dar por concluida una nueva vista, verifica:
- [ ] ¿Extiende de `base.html` con sus 5 bloques obligatorios?
- [ ] ¿Usa `bg-card`, `border-card`, `text-title-custom` y tokens semánticos en lugar de colores rígidos?
- [ ] ¿Se adapta sin desbordamientos a 4 pantallas: Móvil (<576px), Tablet (768px), Laptop (992px) y Desktop (1200px+)?
- [ ] ¿Las tablas tienen `overflow-x-auto` y `table table-hover align-middle`?
- [ ] ¿Los botones usan clases redondeadas (`rounded-xl` o `rounded-2xl`) con texto en mayúscula y tracking espaciado?
- [ ] ¿Las peticiones asíncronas retornan `{"ok": true/false, "mensaje": "..."}` y muestran alertas SweetAlert2?
