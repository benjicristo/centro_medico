/**
 * Módulo de Configuración de Horarios de Médicos
 * Flujo Interactivo de 'Agenda de Citas' estilo Google Calendar
 * Centro Médico - Material Design 3 / Modular Architecture
 */

document.addEventListener('DOMContentLoaded', function () {
    const calendarEl = document.getElementById('calendar-preview-semanal');
    if (!calendarEl) return;

    // Auto-colapsar el sidebar principal desde tablet/desktop (>= 1024px) solo en esta vista
    const mainSidebar = document.getElementById('sidebar');
    if (mainSidebar && window.innerWidth >= 1024 && !mainSidebar.classList.contains('collapsed')) {
        mainSidebar.classList.add('collapsed');
    }

    // Pestañas móvil/tablet (< 1024px) para alternar entre Configurar Días y Ver Calendario
    const tabBtnConfig = document.getElementById('tab-btn-config');
    const tabBtnCalendar = document.getElementById('tab-btn-calendar');
    const configPanel = document.getElementById('config-sidebar-container');
    const calendarPanel = document.getElementById('calendar-panel-container');

    const switchMobileTab = (tab) => {
        if (!configPanel || !calendarPanel || !tabBtnConfig || !tabBtnCalendar) return;
        const isCal = tab === 'calendar';
        configPanel.classList.toggle('hidden', isCal);
        configPanel.classList.toggle('lg:flex', true);
        calendarPanel.classList.toggle('hidden', !isCal);
        calendarPanel.classList.toggle('lg:block', true);

        tabBtnConfig.classList.toggle('bg-primary', !isCal);
        tabBtnConfig.classList.toggle('text-white', !isCal);
        tabBtnConfig.classList.toggle('bg-transparent', isCal);
        tabBtnConfig.classList.toggle('text-subtitle-custom', isCal);

        tabBtnCalendar.classList.toggle('bg-primary', isCal);
        tabBtnCalendar.classList.toggle('text-white', isCal);
        tabBtnCalendar.classList.toggle('bg-transparent', !isCal);
        tabBtnCalendar.classList.toggle('text-subtitle-custom', !isCal);

        if (isCal && typeof calendar !== 'undefined') {
            setTimeout(() => calendar.updateSize(), 60);
        }
    };
    if (tabBtnConfig) tabBtnConfig.addEventListener('click', () => switchMobileTab('config'));
    if (tabBtnCalendar) tabBtnCalendar.addEventListener('click', () => switchMobileTab('calendar'));

    // Elementos del formulario y controles
    const selectMedicoEl = document.getElementById('select-medico');
    const medicoIdInput = document.getElementById('medico-id-val');
    const csrfTokenInput = document.getElementById('csrf-token-val');
    const tituloInput = document.getElementById('agenda-titulo');
    const consultorioSelect = document.getElementById('agenda-consultorio');
    const notaInput = document.getElementById('agenda-nota');
    const duracionSelect = document.getElementById('agenda-duracion-select');
    const boxDuracionCustom = document.getElementById('box-duracion-custom');
    const duracionCustomInput = document.getElementById('agenda-duracion-custom');
    const recesoSelect = document.getElementById('agenda-receso-select');
    const colorCustomPicker = document.getElementById('agenda-color-custom-picker');
    const colorCustomWrap = document.getElementById('btn-color-custom-wrap');
    const diasListContainer = document.getElementById('dias-semana-list');
    const selectRepeticion = document.getElementById('select-repeticion-semanal');
    const btnAplicarTodos = document.getElementById('btn-aplicar-todos-dias');
    const btnAplicarLunVie = document.getElementById('btn-aplicar-lun-vie');
    const btnLimpiarTodos = document.getElementById('btn-limpiar-todos-dias');
    const calculoHorasBadge = document.getElementById('calculo-horas-badge');
    const calculoCuposBadge = document.getElementById('calculo-cupos-badge');
    const btnGuardar = document.getElementById('btn-guardar-agenda-semanal');
    const btnRevertir = document.getElementById('btn-revertir-agenda');

    // Paleta de Color y Swatches
    const colorSwatches = document.querySelectorAll('.color-swatch');
    const selectedColorLabel = document.getElementById('selected-color-label');
    const colorValInput = document.getElementById('agenda-color-val');
    let selectedBlockColor = colorValInput?.value || '#0b8043';

    function actualizarSwatchesUi() {
        let matchedPreset = false;
        colorSwatches.forEach(swatch => {
            const color = (swatch.dataset.color || '').toLowerCase();
            if (color === selectedBlockColor.toLowerCase()) {
                matchedPreset = true;
                swatch.classList.add('ring-2', 'ring-offset-2', 'ring-slate-700', 'dark:ring-white', 'scale-110');
                swatch.classList.remove('border-transparent');
                swatch.classList.add('border-white');
                swatch.innerHTML = '<i class="fa-solid fa-check text-white text-[10px]"></i>';
                if (selectedColorLabel && swatch.dataset.label) {
                    selectedColorLabel.textContent = swatch.dataset.label;
                }
            } else {
                swatch.classList.remove('ring-2', 'ring-offset-2', 'ring-slate-700', 'dark:ring-white', 'border-white', 'scale-110');
                swatch.classList.add('border-transparent');
                swatch.innerHTML = '';
            }
        });
        if (colorCustomWrap) {
            if (!matchedPreset && selectedBlockColor) {
                colorCustomWrap.style.backgroundColor = selectedBlockColor;
                colorCustomWrap.style.color = '#ffffff';
                colorCustomWrap.classList.add('ring-2', 'ring-offset-2', 'ring-slate-700', 'dark:ring-white', 'scale-110', 'border-solid', 'border-white');
                colorCustomWrap.classList.remove('border-dashed');
                if (selectedColorLabel) selectedColorLabel.textContent = `Custom (${selectedBlockColor.toUpperCase()})`;
            } else {
                colorCustomWrap.style.backgroundColor = '';
                colorCustomWrap.style.color = '';
                colorCustomWrap.classList.remove('ring-2', 'ring-offset-2', 'ring-slate-700', 'dark:ring-white', 'scale-110', 'border-solid', 'border-white');
                colorCustomWrap.classList.add('border-dashed');
            }
        }
        if (colorCustomPicker && selectedBlockColor && colorCustomPicker.value.toLowerCase() !== selectedBlockColor.toLowerCase()) {
            colorCustomPicker.value = selectedBlockColor;
        }
    }

    // Controles de Acordeones Adicionales (Plazo de anticipación y Citas reservadas)
    const checkTiempoMargen = document.getElementById('check-tiempo-margen');
    const selectTiempoMargen = document.getElementById('select-tiempo-margen');
    const checkMaxReservas = document.getElementById('check-max-reservas-dia');
    const inputMaxReservas = document.getElementById('input-max-reservas-dia');
    const inputMaxAnticipacion = document.getElementById('input-max-anticipacion-dias');
    const inputMinAnticipacion = document.getElementById('input-min-anticipacion-horas');

    // Botones Topbar estilo Google Calendar
    const btnHoy = document.getElementById('btn-gcal-hoy');
    const btnPrev = document.getElementById('btn-gcal-prev');
    const btnNext = document.getElementById('btn-gcal-next');
    const btnActualizar = document.getElementById('btn-gcal-actualizar');
    const monthTitleEl = document.getElementById('gcal-month-title');

    // Función auxiliar para convertir hex a rgba
    function hexToRgba(hex, alpha) {
        let c = hex.replace('#', '');
        if (c.length === 3) c = c.split('').map(x => x + x).join('');
        const num = parseInt(c, 16);
        return `rgba(${(num >> 16) & 255}, ${(num >> 8) & 255}, ${num & 255}, ${alpha})`;
    }

    // Función auxiliar para alertas rápidas
    function mostrarToastExito(mensaje) {
        if (typeof Swal !== 'undefined') {
            Swal.fire({
                icon: 'success',
                title: 'Disponibilidad Actualizada',
                text: mensaje,
                timer: 1400,
                showConfirmButton: false
            });
        }
    }

    // Obtener ID del médico actual
    function getMedicoId() {
        if (selectMedicoEl) return selectMedicoEl.value;
        return medicoIdInput ? medicoIdInput.value : '';
    }

    // Selector de médico para administradores
    if (selectMedicoEl) {
        selectMedicoEl.addEventListener('change', function () {
            const id = this.value;
            if (id) {
                window.location.href = `?medico_id=${encodeURIComponent(id)}`;
            }
        });
    }

    // Datos iniciales precargados desde el servidor
    let agendaDataOriginal = [];
    let configGeneralOriginal = {};

    try {
        const rawAgenda = document.getElementById('data-agenda-semanal')?.textContent;
        agendaDataOriginal = JSON.parse(rawAgenda || '[]');
    } catch (e) {
        console.error('Error parseando data-agenda-semanal:', e);
    }

    try {
        const rawConfig = document.getElementById('data-config-general')?.textContent;
        configGeneralOriginal = JSON.parse(rawConfig || '{}');
    } catch (e) {
        console.error('Error parseando data-config-general:', e);
    }

    // Mapeo de días ordenados estilo Google Calendar (Iniciando en Domingo)
    // Django: 0=Lun, 1=Mar, 2=Mié, 3=Jue, 4=Vie, 5=Sáb, 6=Dom
    const ORDEN_DIAS_GCAL = [
        { dia_semana: 6, nombre: 'Domingo', corto: 'Dom' },
        { dia_semana: 0, nombre: 'Lunes', corto: 'Lun' },
        { dia_semana: 1, nombre: 'Martes', corto: 'Mar' },
        { dia_semana: 2, nombre: 'Miércoles', corto: 'Mié' },
        { dia_semana: 3, nombre: 'Jueves', corto: 'Jue' },
        { dia_semana: 4, nombre: 'Viernes', corto: 'Vie' },
        { dia_semana: 5, nombre: 'Sábado', corto: 'Sáb' },
    ];

    // Estado reactivo de los 7 días
    let diasState = [];

    function inicializarEstado() {
        const esNuevaInput = document.getElementById('es-nueva-agenda');
        const esNueva = (esNuevaInput && esNuevaInput.value === '1') || 
                        (new URLSearchParams(window.location.search).get('nueva') === '1');

        diasState = ORDEN_DIAS_GCAL.map(meta => {
            // Si es nueva agenda, iniciar 100% LIMPIO en Disponibilidad General (todos inactivos)
            if (esNueva) {
                return {
                    dia_semana: meta.dia_semana,
                    nombre: meta.nombre,
                    corto: meta.corto,
                    activo: false,
                    intervalos: []
                };
            }

            const encontrado = agendaDataOriginal.find(d => d.dia_semana === meta.dia_semana);
            if (encontrado && encontrado.activo && encontrado.intervalos && encontrado.intervalos.length > 0) {
                return {
                    dia_semana: meta.dia_semana,
                    nombre: meta.nombre,
                    corto: meta.corto,
                    activo: true,
                    intervalos: encontrado.intervalos.map(it => ({
                        hora_inicio: it.hora_inicio || '09:00',
                        hora_fin: it.hora_fin || '17:00'
                    }))
                };
            }

            return {
                dia_semana: meta.dia_semana,
                nombre: meta.nombre,
                corto: meta.corto,
                activo: false,
                intervalos: []
            };
        });

        // Configuración general
        if (esNueva) {
            if (tituloInput) tituloInput.value = '';
            if (consultorioSelect) consultorioSelect.selectedIndex = 0;
            if (notaInput) notaInput.value = '';

            const otrasScript = document.getElementById('data-otras-agendas');
            let coloresOcupados = [];
            try {
                if (otrasScript) {
                    const otras = JSON.parse(otrasScript.textContent || '[]');
                    coloresOcupados = otras.map(o => (o.color || '').toLowerCase());
                }
            } catch(e) {}
            const paleta = ['#0b8043', '#d50000', '#f6bf26', '#039be5', '#8e24aa', '#e67c73', '#3f51b5'];
            selectedBlockColor = paleta.find(c => !coloresOcupados.includes(c.toLowerCase())) || '#039be5';
            if (colorValInput) colorValInput.value = selectedBlockColor;
            actualizarSwatchesUi();
        } else if (configGeneralOriginal) {
            if (tituloInput && configGeneralOriginal.tipo_atencion) {
                tituloInput.value = configGeneralOriginal.tipo_atencion;
            } else if (tituloInput && !tituloInput.value) {
                tituloInput.value = 'Consulta General';
            }

            const duracionVal = configGeneralOriginal.duracion_consulta || 20;
            if (duracionSelect) {
                const presetOption = duracionSelect.querySelector(`option[value="${duracionVal}"]`);
                if (presetOption) {
                    duracionSelect.value = duracionVal.toString();
                    if (boxDuracionCustom) boxDuracionCustom.classList.add('hidden');
                } else {
                    duracionSelect.value = 'custom';
                    if (boxDuracionCustom) boxDuracionCustom.classList.remove('hidden');
                    if (duracionCustomInput) duracionCustomInput.value = duracionVal;
                }
            }

            if (consultorioSelect) {
                if (configGeneralOriginal.consultorio_id) {
                    consultorioSelect.value = configGeneralOriginal.consultorio_id.toString();
                } else if (configGeneralOriginal.nota) {
                    for (let i = 0; i < consultorioSelect.options.length; i++) {
                        if (consultorioSelect.options[i].text && configGeneralOriginal.nota.includes(consultorioSelect.options[i].text)) {
                            consultorioSelect.selectedIndex = i;
                            break;
                        }
                    }
                }
            }
            if (notaInput && configGeneralOriginal.nota) {
                notaInput.value = configGeneralOriginal.nota;
            }

            if (recesoSelect) {
                const recesoVal = parseInt(configGeneralOriginal.receso_minutos || 0, 10) || 0;
                recesoSelect.value = recesoVal.toString();
            }

            if (configGeneralOriginal.color) {
                selectedBlockColor = configGeneralOriginal.color;
                if (colorValInput) colorValInput.value = selectedBlockColor;
            }
            actualizarSwatchesUi();
        } else {
            actualizarSwatchesUi();
        }
    }

    inicializarEstado();

    // Protección contra cambios sin guardar al cambiar de agenda o crear nueva
    let isSavingNow = false;
    let pendingNavigationUrl = null;
    const getSnapshotActual = () => JSON.stringify({
        titulo: tituloInput ? tituloInput.value.trim() : '',
        consultorio: consultorioSelect ? consultorioSelect.value : '',
        duracion: getDuracionConsultaMinutos(),
        receso: getRecesoConsultaMinutos(),
        color: (selectedBlockColor || '').toLowerCase(),
        dias: diasState.map(d => ({ a: d.activo, i: d.intervalos }))
    });
    const initialStateSnapshot = getSnapshotActual();
    const hayCambiosSinGuardar = () => !isSavingNow && (getSnapshotActual() !== initialStateSnapshot);

    const confirmarSalidaConCambios = (targetUrl) => {
        if (!hayCambiosSinGuardar()) {
            window.location.href = targetUrl;
            return;
        }
        if (typeof Swal === 'undefined') {
            if (confirm('Tienes cambios sin guardar en esta agenda. ¿Deseas salir sin guardar?')) {
                window.location.href = targetUrl;
            }
            return;
        }
        Swal.fire({
            icon: 'warning',
            title: 'Cambios sin guardar',
            text: 'Realizaste ajustes en esta agenda que aún no se han guardado. ¿Qué deseas hacer?',
            showDenyButton: true,
            showCancelButton: true,
            confirmButtonText: '<i class="fa-solid fa-floppy-disk mr-1"></i> Guardar y continuar',
            denyButtonText: 'Descartar cambios',
            cancelButtonText: 'Seguir editando',
            confirmButtonColor: 'var(--primary)',
            denyButtonColor: '#ef4444'
        }).then(result => {
            if (result.isConfirmed) {
                pendingNavigationUrl = targetUrl;
                if (btnGuardar) btnGuardar.click();
            } else if (result.isDenied) {
                isSavingNow = true;
                window.location.href = targetUrl;
            }
        });
    };

    document.querySelectorAll('.agenda-chip-item, #btn-link-nueva-agenda').forEach(link => {
        link.addEventListener('click', function (e) {
            const href = this.getAttribute('href');
            if (!href) return;
            if (hayCambiosSinGuardar()) {
                e.preventDefault();
                confirmarSalidaConCambios(href);
            }
        });
    });

    // Obtener duración de la cita actual en minutos
    function getDuracionConsultaMinutos() {
        if (!duracionSelect) return 20;
        if (duracionSelect.value === 'custom') {
            const val = parseInt(duracionCustomInput.value, 10);
            return (val && val >= 5) ? val : 20;
        }
        return parseInt(duracionSelect.value, 10) || 20;
    }

    // Receso opcional entre consultas (minutos)
    function getRecesoConsultaMinutos() {
        if (!recesoSelect) return 0;
        const val = parseInt(recesoSelect.value, 10);
        return (!isNaN(val) && val >= 0) ? val : 0;
    }

    // Margen entre citas (buffer time)
    function getMargenMinutos() {
        const receso = getRecesoConsultaMinutos();
        if (receso > 0) return receso;
        if (checkTiempoMargen && checkTiempoMargen.checked && selectTiempoMargen) {
            return parseInt(selectTiempoMargen.value, 10) || 0;
        }
        return 0;
    }

    if (recesoSelect) {
        recesoSelect.addEventListener('change', () => {
            actualizarVistaYCalendario();
            syncResumenDatosAgenda();
        });
    }

    // Eventos de duración
    if (duracionSelect) {
        duracionSelect.addEventListener('change', function () {
            if (this.value === 'custom') {
                if (boxDuracionCustom) boxDuracionCustom.classList.remove('hidden');
                if (duracionCustomInput) duracionCustomInput.focus();
            } else {
                if (boxDuracionCustom) boxDuracionCustom.classList.add('hidden');
            }
            actualizarVistaYCalendario();
        });
    }

    if (duracionCustomInput) {
        duracionCustomInput.addEventListener('input', function () {
            actualizarVistaYCalendario();
        });
    }

    if (tituloInput) {
        tituloInput.addEventListener('input', function () {
            actualizarCalendarioPreview();
        });
    }

    // ========================================================
    // 1. PALETA DE COLORES INTERACTIVA
    // ========================================================
    colorSwatches.forEach(swatch => {
        swatch.addEventListener('click', function () {
            selectedBlockColor = this.dataset.color || '#0b8043';
            if (colorValInput) colorValInput.value = selectedBlockColor;
            actualizarSwatchesUi();
            actualizarCalendarioPreview();
            syncResumenDatosAgenda();
        });
    });

    if (colorCustomPicker) {
        colorCustomPicker.addEventListener('input', function () {
            selectedBlockColor = this.value || '#0b8043';
            if (colorValInput) colorValInput.value = selectedBlockColor;
            actualizarSwatchesUi();
            actualizarCalendarioPreview();
            syncResumenDatosAgenda();
        });
    }

    // ========================================================
    // 2. ACORDEONES EXPANDIBLES (ESTILO GOOGLE CALENDAR)
    // ========================================================
    document.querySelectorAll('.btn-toggle-gcal-acc').forEach(btn => {
        btn.addEventListener('click', function () {
            const targetSel = this.dataset.target;
            const targetEl = document.querySelector(targetSel);
            const chevron = this.querySelector('.chevron-acc');

            if (targetEl) {
                targetEl.classList.toggle('hidden');
                if (chevron) {
                    chevron.classList.toggle('rotate-180');
                }
            }
        });
    });

    if (checkTiempoMargen && selectTiempoMargen) {
        checkTiempoMargen.addEventListener('change', function () {
            selectTiempoMargen.disabled = !this.checked;
            actualizarVistaYCalendario(false);
        });
        selectTiempoMargen.addEventListener('change', function () {
            actualizarVistaYCalendario(false);
        });
    }

    if (checkMaxReservas && inputMaxReservas) {
        checkMaxReservas.addEventListener('change', function () {
            inputMaxReservas.disabled = !this.checked;
        });
    }

    // ========================================================
    // 3. RENDERIZADO DEL PANEL DE DÍAS (GOOGLE CALENDAR STYLE)
    // ========================================================
    function renderDiasSemana() {
        if (!diasListContainer) return;
        diasListContainer.innerHTML = '';

        const otrasScript = document.getElementById('data-otras-agendas');
        let todasOtras = [];
        try {
            if (otrasScript && otrasScript.textContent.trim()) {
                todasOtras = JSON.parse(otrasScript.textContent.trim());
            }
        } catch(e) {}

        diasState.forEach((dia, diaIdx) => {
            const rowEl = document.createElement('div');
            rowEl.className = 'gcal-day-row py-1 px-1.5 rounded-xl transition-colors hover:bg-main/60 space-y-1.5';
            rowEl.dataset.diaIndex = diaIdx;

            const ocupadosDia = todasOtras.filter(oa => oa.dia_semana === dia.dia_semana);

            if (dia.activo && dia.intervalos.length > 0) {
                // Intervalo 0 (Fila Principal)
                const it0 = dia.intervalos[0];
                const choca0 = ocupadosDia.find(oa => it0.hora_inicio && it0.hora_fin && it0.hora_inicio < oa.hora_fin && it0.hora_fin > oa.hora_inicio);
                const errClass0 = choca0 ? '!border-rose-500 !bg-rose-500/10 !text-rose-600 font-bold ring-1 ring-rose-500' : '';
                const errMsg0 = choca0 ? `
                    <div class="text-[10px] text-rose-500 font-bold ml-10 flex items-center gap-1">
                        <i class="fa-solid fa-ban text-[9px]"></i> No disponible: choca con "${choca0.tipo_atencion}" (${choca0.hora_inicio} - ${choca0.hora_fin})
                    </div>
                ` : '';

                let subIntervalosHtml = '';

                // Sub-intervalos adicionales (si hay más de 1 tramo)
                for (let itIdx = 1; itIdx < dia.intervalos.length; itIdx++) {
                    const it = dia.intervalos[itIdx];
                    const chocaSub = ocupadosDia.find(oa => it.hora_inicio && it.hora_fin && it.hora_inicio < oa.hora_fin && it.hora_fin > oa.hora_inicio);
                    const errClassSub = chocaSub ? '!border-rose-500 !bg-rose-500/10 !text-rose-600 font-bold ring-1 ring-rose-500' : '';
                    const errMsgSub = chocaSub ? `
                        <div class="text-[10px] text-rose-500 font-bold ml-10 flex items-center gap-1">
                            <i class="fa-solid fa-ban text-[9px]"></i> No disponible: choca con "${chocaSub.tipo_atencion}" (${chocaSub.hora_inicio} - ${chocaSub.hora_fin})
                        </div>
                    ` : '';

                    subIntervalosHtml += `
                        <div class="space-y-1">
                            <div class="flex items-center justify-between gap-1.5 min-h-[34px]">
                                <!-- Espaciador con el mismo ancho que el nombre del día para indentación exacta -->
                                <span class="w-10 shrink-0 select-none"></span>

                                <!-- Inputs de Hora del tramo adicional -->
                                <div class="flex items-center gap-1 shrink-0">
                                    <input type="time" class="gcal-time-input input-hora-inicio ${errClassSub}" 
                                           value="${it.hora_inicio}" data-dia-idx="${diaIdx}" data-it-idx="${itIdx}">
                                    <span class="text-xs text-muted-custom font-bold select-none px-0.5">-</span>
                                    <input type="time" class="gcal-time-input input-hora-fin ${errClassSub}" 
                                           value="${it.hora_fin}" data-dia-idx="${diaIdx}" data-it-idx="${itIdx}">
                                </div>

                                <!-- 3 Slots: Botón único [🚫 Eliminar período] en Slot 1 + 2 slots vacíos para alineación vertical idéntica -->
                                <div class="w-[88px] flex items-center justify-end gap-0.5 shrink-0">
                                    <button type="button" class="gcal-icon-btn btn-danger-hover btn-eliminar-intervalo" data-dia-idx="${diaIdx}" data-it-idx="${itIdx}" title="Eliminar este período">
                                        <i class="fa-solid fa-ban text-xs"></i>
                                    </button>
                                    <span class="w-7 h-7 shrink-0 inline-block pointer-events-none"></span>
                                    <span class="w-7 h-7 shrink-0 inline-block pointer-events-none"></span>
                                </div>
                            </div>
                            ${errMsgSub}
                        </div>
                    `;
                }

                let advertenciaOcupadoHtml = '';
                if (ocupadosDia.length > 0) {
                    const ocupadosStr = ocupadosDia.map(oa => `<span class="font-bold underline">${oa.hora_inicio}-${oa.hora_fin}</span> (${oa.tipo_atencion})`).join(', ');
                    advertenciaOcupadoHtml = `
                        <div class="text-[10px] text-amber-700 dark:text-amber-300 bg-amber-500/10 border border-amber-500/20 px-2 py-0.5 rounded-lg flex items-center gap-1 font-semibold ml-10">
                            <i class="fa-solid fa-lock text-[9px]"></i> Ya reservado: ${ocupadosStr}
                        </div>
                    `;
                }

                rowEl.innerHTML = `
                    ${advertenciaOcupadoHtml}
                    <!-- Fila Principal: Día + Intervalo 0 + 3 Slots de Acción -->
                    <div class="flex items-center justify-between gap-1.5 min-h-[34px]">
                        <!-- Nombre del día abreviado -->
                        <span class="w-10 text-xs font-bold text-title-custom shrink-0 select-none">
                            ${dia.corto}
                        </span>

                        <!-- Inputs de Hora del primer tramo -->
                        <div class="flex items-center gap-1 shrink-0">
                            <input type="time" class="gcal-time-input input-hora-inicio ${errClass0}" 
                                   value="${it0.hora_inicio}" data-dia-idx="${diaIdx}" data-it-idx="0">
                            <span class="text-xs text-muted-custom font-bold select-none px-0.5">-</span>
                            <input type="time" class="gcal-time-input input-hora-fin ${errClass0}" 
                                   value="${it0.hora_fin}" data-dia-idx="${diaIdx}" data-it-idx="0">
                        </div>

                        <!-- 3 Slots de Acción: [🚫 Desactivar] [+] [📑 Copiar] -->
                        <div class="w-[88px] flex items-center justify-end gap-0.5 shrink-0">
                            <button type="button" class="gcal-icon-btn btn-danger-hover btn-desactivar-dia" data-dia-idx="${diaIdx}" title="No disponible en todo el día">
                                <i class="fa-solid fa-ban text-xs"></i>
                            </button>
                            <button type="button" class="gcal-icon-btn btn-agregar-intervalo" data-dia-idx="${diaIdx}" title="Agregar otro período a este día">
                                <i class="fa-solid fa-circle-plus text-xs"></i>
                            </button>
                            <button type="button" class="gcal-icon-btn btn-copiar-horario" data-dia-idx="${diaIdx}" title="Copiar el horario en todos los días">
                                <i class="fa-regular fa-copy text-xs"></i>
                            </button>
                        </div>
                    </div>
                    ${errMsg0}

                    <!-- Tramos adicionales si existen -->
                    ${subIntervalosHtml}
                `;
            } else {
                // Día NO DISPONIBLE (Estilo Google Calendar idéntico a imagen: Dom No disponible [+] en Slot 2)
                rowEl.innerHTML = `
                    <div class="flex items-center justify-between gap-1.5 min-h-[34px]">
                        <span class="w-10 text-xs font-semibold text-muted-custom shrink-0 select-none">
                            ${dia.corto}
                        </span>
                        <div class="flex-1 min-w-0 pl-1">
                            <span class="text-xs text-muted-custom select-none font-medium">No disponible</span>
                        </div>
                        <div class="w-[88px] flex items-center justify-end gap-0.5 shrink-0">
                            <span class="w-7 h-7 shrink-0 inline-block pointer-events-none"></span>
                            <button type="button" class="gcal-icon-btn btn-activar-dia" data-dia-idx="${diaIdx}" title="Agregar horario a este día">
                                <i class="fa-solid fa-circle-plus text-xs"></i>
                            </button>
                            <span class="w-7 h-7 shrink-0 inline-block pointer-events-none"></span>
                        </div>
                    </div>
                `;
            }

            diasListContainer.appendChild(rowEl);
        });

        enlazarEventosDias();
    }

    function enlazarEventosDias() {
        if (!diasListContainer) return;

        const otrasScript = document.getElementById('data-otras-agendas');
        let todasOtras = [];
        try {
            if (otrasScript && otrasScript.textContent.trim()) {
                todasOtras = JSON.parse(otrasScript.textContent.trim());
            }
        } catch(e) {}

        // Modificación reactiva en tiempo real de horas (soporta input y change)
        const actualizarHora = function () {
            const diaIdx = parseInt(this.dataset.diaIdx, 10);
            const itIdx = parseInt(this.dataset.itIdx, 10);
            if (this.classList.contains('input-hora-inicio')) {
                diasState[diaIdx].intervalos[itIdx].hora_inicio = this.value;
            } else {
                diasState[diaIdx].intervalos[itIdx].hora_fin = this.value;
            }
            actualizarVistaYCalendario(false);
        };

        diasListContainer.querySelectorAll('.input-hora-inicio, .input-hora-fin').forEach(input => {
            input.addEventListener('input', actualizarHora);
            input.addEventListener('change', actualizarHora);
        });

        // Desactivar día (ø) -> "No disponible en todo el día"
        diasListContainer.querySelectorAll('.btn-desactivar-dia').forEach(btn => {
            btn.addEventListener('click', function () {
                const diaIdx = parseInt(this.dataset.diaIdx, 10);
                diasState[diaIdx].activo = false;
                diasState[diaIdx].intervalos = [];
                actualizarVistaYCalendario(true);
            });
        });

        // Activar día (+) -> "Agregar horario a este día" (sugiriendo horarios libres que no choquen)
        diasListContainer.querySelectorAll('.btn-activar-dia').forEach(btn => {
            btn.addEventListener('click', function () {
                const diaIdx = parseInt(this.dataset.diaIdx, 10);
                const diaSemana = diasState[diaIdx].dia_semana;
                const ocupados = todasOtras.filter(o => o.dia_semana === diaSemana);

                let iniSugerido = '09:00';
                let finSugerido = '17:00';

                // Si 09:00 - 17:00 choca con alguna agenda existente en este día, buscar un rango libre
                if (ocupados.some(o => iniSugerido < o.hora_fin && finSugerido > o.hora_inicio)) {
                    const maxFin = ocupados.reduce((acc, o) => o.hora_fin > acc ? o.hora_fin : acc, '00:00');
                    if (maxFin >= '17:00') {
                        iniSugerido = '18:00';
                        finSugerido = '22:00';
                    } else {
                        iniSugerido = '14:00';
                        finSugerido = '20:00';
                    }
                }

                diasState[diaIdx].activo = true;
                diasState[diaIdx].intervalos = [{ hora_inicio: iniSugerido, hora_fin: finSugerido }];
                actualizarVistaYCalendario(true);
            });
        });

        // Agregar intervalo (+) -> "Agregar otro período a este día"
        diasListContainer.querySelectorAll('.btn-agregar-intervalo').forEach(btn => {
            btn.addEventListener('click', function () {
                const diaIdx = parseInt(this.dataset.diaIdx, 10);
                const ultimo = diasState[diaIdx].intervalos[diasState[diaIdx].intervalos.length - 1];
                let ini = '14:00';
                let fin = '18:00';
                if (ultimo && ultimo.hora_fin) {
                    const [h, m] = ultimo.hora_fin.split(':').map(Number);
                    const nuevoH = Math.min(h + 1, 22);
                    ini = `${nuevoH < 10 ? '0' : ''}${nuevoH}:00`;
                    const nuevoHFin = Math.min(nuevoH + 4, 23);
                    fin = `${nuevoHFin < 10 ? '0' : ''}${nuevoHFin}:00`;
                }

                diasState[diaIdx].intervalos.push({ hora_inicio: ini, hora_fin: fin });
                actualizarVistaYCalendario(true);
            });
        });

        // Eliminar intervalo (x)
        diasListContainer.querySelectorAll('.btn-eliminar-intervalo').forEach(btn => {
            btn.addEventListener('click', function () {
                const diaIdx = parseInt(this.dataset.diaIdx, 10);
                const itIdx = parseInt(this.dataset.itIdx, 10);
                diasState[diaIdx].intervalos.splice(itIdx, 1);
                if (diasState[diaIdx].intervalos.length === 0) {
                    diasState[diaIdx].activo = false;
                }
                actualizarVistaYCalendario(true);
            });
        });

        // Copiar horario con selección de días específicos
        diasListContainer.querySelectorAll('.btn-copiar-horario').forEach(btn => {
            btn.addEventListener('click', function () {
                const diaIdx = parseInt(this.dataset.diaIdx, 10);
                const intervalosACopiar = JSON.parse(JSON.stringify(diasState[diaIdx].intervalos));
                const diaNombre = diasState[diaIdx].nombre;
                const intervalosTexto = intervalosACopiar.map(it => `${it.hora_inicio} - ${it.hora_fin}`).join(', ');

                if (typeof Swal !== 'undefined') {
                    const diasCheckboxesHtml = diasState.map((d, idx) => {
                        const esOrigen = idx === diaIdx;
                        return `
                            <label class="flex items-center justify-between gap-2 px-3 py-2 rounded-xl border ${esOrigen ? 'border-primary/40 bg-primary/10 opacity-75 cursor-not-allowed' : 'border-card bg-main hover:border-primary/50 cursor-pointer'} transition-all text-xs font-bold text-title-custom">
                                <span class="flex items-center gap-2">
                                    <input type="checkbox" class="chk-copiar-dia w-4 h-4 accent-primary rounded" value="${idx}" ${esOrigen ? 'disabled' : ''}>
                                    <span>${d.nombre}</span>
                                </span>
                                ${esOrigen ? '<span class="text-[10px] font-black uppercase text-primary">Origen</span>' : ''}
                            </label>
                        `;
                    }).join('');

                    Swal.fire({
                        title: `Copiar horario de ${diaNombre}`,
                        html: `
                            <div class="text-xs text-muted-custom space-y-3 text-left">
                                <p class="m-0">Horario a replicar: <strong class="text-title-custom">${intervalosTexto}</strong></p>
                                <div class="flex items-center justify-between gap-2 pt-1">
                                    <span class="font-bold text-title-custom">Selecciona los días de destino:</span>
                                    <div class="flex items-center gap-2 text-[11px]">
                                        <button type="button" id="swal-copiar-lun-vie" class="text-primary font-bold hover:underline bg-transparent border-0 cursor-pointer p-0">Lun a Vie</button>
                                        <span>•</span>
                                        <button type="button" id="swal-copiar-todos" class="text-primary font-bold hover:underline bg-transparent border-0 cursor-pointer p-0">Todos</button>
                                        <span>•</span>
                                        <button type="button" id="swal-copiar-ninguno" class="text-rose-500 font-bold hover:underline bg-transparent border-0 cursor-pointer p-0">Ninguno</button>
                                    </div>
                                </div>
                                <div class="grid grid-cols-2 gap-2">${diasCheckboxesHtml}</div>
                            </div>
                        `,
                        showCancelButton: true,
                        confirmButtonText: '<i class="fa-solid fa-copy mr-1.5"></i> Aplicar a seleccionados',
                        cancelButtonText: 'Cancelar',
                        confirmButtonColor: 'var(--primary)',
                        didOpen: () => {
                            const popup = Swal.getPopup();
                            const checks = () => popup.querySelectorAll('.chk-copiar-dia:not(:disabled)');
                            popup.querySelector('#swal-copiar-lun-vie')?.addEventListener('click', () => {
                                checks().forEach(chk => {
                                    const i = parseInt(chk.value, 10);
                                    const ds = diasState[i]?.dia_semana;
                                    chk.checked = ds >= 0 && ds <= 4;
                                });
                            });
                            popup.querySelector('#swal-copiar-todos')?.addEventListener('click', () => {
                                checks().forEach(chk => { chk.checked = true; });
                            });
                            popup.querySelector('#swal-copiar-ninguno')?.addEventListener('click', () => {
                                checks().forEach(chk => { chk.checked = false; });
                            });
                        },
                        preConfirm: () => {
                            const seleccionados = Array.from(Swal.getPopup().querySelectorAll('.chk-copiar-dia:checked')).map(el => parseInt(el.value, 10));
                            if (seleccionados.length === 0) {
                                Swal.showValidationMessage('Selecciona al menos un día de destino.');
                                return false;
                            }
                            return seleccionados;
                        }
                    }).then(result => {
                        if (result.isConfirmed && Array.isArray(result.value)) {
                            const nombres = [];
                            result.value.forEach(targetIdx => {
                                if (diasState[targetIdx]) {
                                    diasState[targetIdx].activo = true;
                                    diasState[targetIdx].intervalos = JSON.parse(JSON.stringify(intervalosACopiar));
                                    nombres.push(diasState[targetIdx].nombre);
                                }
                            });
                            actualizarVistaYCalendario(true);
                            mostrarToastExito(`Horario (${intervalosTexto}) copiado a: ${nombres.join(', ')}.`);
                        }
                    });
                } else {
                    diasState.forEach(d => {
                        d.activo = true;
                        d.intervalos = JSON.parse(JSON.stringify(intervalosACopiar));
                    });
                    actualizarVistaYCalendario(true);
                }
            });
        });
    }

    // ========================================================
    // 4. CONTROL DE FRECUENCIA Y ACCIONES RÁPIDAS
    // ========================================================
    function getIntervaloBaseReferencia() {
        const activo = diasState.find(d => d.activo && d.intervalos.length > 0);
        return activo ? JSON.parse(JSON.stringify(activo.intervalos)) : [{ hora_inicio: '09:00', hora_fin: '17:00' }];
    }

    if (selectRepeticion) {
        selectRepeticion.addEventListener('change', function () {
            const modo = this.value;
            const refIntervalos = getIntervaloBaseReferencia();

            if (modo === 'todos') {
                diasState.forEach(d => {
                    d.activo = true;
                    d.intervalos = JSON.parse(JSON.stringify(refIntervalos));
                });
                actualizarVistaYCalendario(true);
                mostrarToastExito('Se configuró horario para toda la semana (7 días).');
            } else if (modo === 'lun_vie' || modo === 'laborables') {
                diasState.forEach(d => {
                    const esHabil = d.dia_semana >= 0 && d.dia_semana <= 4;
                    if (esHabil) {
                        d.activo = true;
                        if (!d.intervalos || d.intervalos.length === 0) {
                            d.intervalos = JSON.parse(JSON.stringify(refIntervalos));
                        }
                    } else {
                        d.activo = false;
                        d.intervalos = [];
                    }
                });
                actualizarVistaYCalendario(true);
                mostrarToastExito('Disponibilidad configurada de Lunes a Viernes.');
            } else if (modo === 'no_repite') {
                if (typeof Swal !== 'undefined') {
                    Swal.fire({
                        icon: 'info',
                        title: 'Modo Semana Única',
                        text: 'Los horarios definidos aplicarán de forma exclusiva para la semana seleccionada.',
                        confirmButtonColor: 'var(--primary)'
                    });
                }
            }
        });
    }

    if (btnAplicarTodos) {
        btnAplicarTodos.addEventListener('click', function () {
            const refIntervalos = getIntervaloBaseReferencia();
            diasState.forEach(d => {
                d.activo = true;
                d.intervalos = JSON.parse(JSON.stringify(refIntervalos));
            });
            if (selectRepeticion) selectRepeticion.value = 'todos';
            actualizarVistaYCalendario(true);
            mostrarToastExito('Se habilitaron los 7 días de la semana con horario.');
        });
    }

    if (btnAplicarLunVie) {
        btnAplicarLunVie.addEventListener('click', function () {
            const refIntervalos = getIntervaloBaseReferencia();
            diasState.forEach(d => {
                const esHabil = d.dia_semana >= 0 && d.dia_semana <= 4;
                if (esHabil) {
                    d.activo = true;
                    d.intervalos = JSON.parse(JSON.stringify(refIntervalos));
                } else {
                    d.activo = false;
                    d.intervalos = [];
                }
            });
            if (selectRepeticion) selectRepeticion.value = 'lun_vie';
            actualizarVistaYCalendario(true);
            mostrarToastExito('Horario asignado de Lunes a Viernes.');
        });
    }

    if (btnLimpiarTodos) {
        btnLimpiarTodos.addEventListener('click', function () {
            diasState.forEach(d => {
                d.activo = false;
                d.intervalos = [];
            });
            actualizarVistaYCalendario(true);
            mostrarToastExito('Todos los días han sido marcados como No disponible.');
        });
    }

    // ========================================================
    // 5. INICIALIZACIÓN DE FULLCALENDAR (VISTA PREVIA ESTILO GCAL)
    // ========================================================
    const calendar = new FullCalendar.Calendar(calendarEl, {
        themeSystem: 'standard',
        locale: 'es',
        initialView: 'timeGridWeek',
        firstDay: 0, // Domingo (Idéntico a Google Calendar)
        height: '100%',
        stickyHeaderDates: true,
        slotMinTime: '00:00:00', // Vista de 24 horas completa
        slotMaxTime: '24:00:00',
        scrollTime: '07:00:00',  // Auto-scroll ergonómico a las 7:00 AM
        slotDuration: '00:30:00',
        slotLabelInterval: '01:00',
        slotLabelFormat: {
            hour: '2-digit',
            minute: '2-digit',
            hour12: false
        },
        allDaySlot: false,
        expandRows: true,
        nowIndicator: true,      // Línea roja y punto de hora actual
        headerToolbar: false,    // Desactivamos barra interna para sincronizar con la barra superior integrada

        // Formato de cabecera con día abreviado y número circular
        dayHeaderContent: function (arg) {
            const date = arg.date;
            const dayNames = ['DOM', 'LUN', 'MAR', 'MIÉ', 'JUE', 'VIE', 'SÁB'];
            const name = dayNames[date.getDay()];
            const num = date.getDate();
            const isToday = arg.isToday;

            return {
                html: `
                    <div class="gcal-day-header-col ${isToday ? 'is-today' : ''}">
                        <div class="gcal-day-name">${name}</div>
                        <div class="gcal-day-number ${isToday ? 'today-badge' : ''}">${num}</div>
                    </div>
                `
            };
        },

        // Sincronización del mes/año en la barra superior al navegar
        datesSet: function (info) {
            if (monthTitleEl) {
                const start = info.view.currentStart;
                const meses = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre'];
                const mesStr = meses[start.getMonth()];
                const anioStr = start.getFullYear();
                monthTitleEl.textContent = `${mesStr} ${anioStr}`;
            }
            actualizarCalendarioPreview();
        },

        // Renderizado de bloques de cita estilo Google Calendar con franjas/slots individuales
        eventContent: function (arg) {
            const props = arg.event.extendedProps || {};
            if (props.is_ausencia) {
                return {
                    html: `
                        <div class="h-full flex items-center justify-center p-2 text-center text-xs font-bold text-slate-300">
                            <i class="fa-solid fa-ban mr-1.5 text-rose-400"></i> ${arg.event.title}
                        </div>
                    `
                };
            }

            if (props.is_otra_agenda) {
                const agColor = props.color || '#64748b';
                const isDark = document.documentElement.getAttribute('data-mode') === 'dark' || 
                               document.documentElement.classList.contains('dark') || 
                               (document.body && document.body.classList.contains('dark'));
                const bgTint = hexToRgba(agColor, isDark ? 0.35 : 0.22);
                return {
                    html: `
                        <div class="h-full w-full rounded-xl p-2 flex flex-col justify-between overflow-hidden shadow-xs border border-card/40" 
                             style="background-color: ${bgTint} !important; border-left: 5px solid ${agColor} !important;">
                            <div>
                                <div class="text-[11px] font-black uppercase tracking-wider flex items-center gap-1.5" style="color: ${agColor} !important;">
                                    <i class="fa-solid fa-calendar-check text-[10px]"></i> ${arg.event.title}
                                </div>
                                <div class="text-[10px] font-bold text-subtitle-custom mt-0.5">
                                    ${props.start_time} - ${props.end_time}
                                </div>
                            </div>
                            ${props.nota ? `<div class="text-[9px] text-muted-custom truncate">${props.nota}</div>` : ''}
                        </div>
                    `
                };
            }

            const duracion = getDuracionConsultaMinutos();
            const margen = getMargenMinutos();
            const slotCycle = duracion + margen;
            const totalMin = props.duracion_total_min || 480;
            const numSlots = Math.max(1, Math.floor(totalMin / (slotCycle > 0 ? slotCycle : duracion)));
            const startHour = props.start_time || '09:00';

            // Generar franjas interiores estilo Google Calendar (Pills blancas con bordes y tooltips)
            const customColor = selectedBlockColor || '#0b8043';
            const isDark = document.documentElement.getAttribute('data-mode') === 'dark' || 
                           document.documentElement.classList.contains('dark') || 
                           (document.body && document.body.classList.contains('dark'));
            const bgOpacity = isDark ? 0.35 : 0.20;
            const bgTint = hexToRgba(customColor, bgOpacity);
            const stripeBg = isDark ? 'rgba(255, 255, 255, 0.20)' : '#ffffff';
            const stripeBorder = hexToRgba(customColor, 0.28);

            // Generar franjas interiores estilo Google Calendar
            let slotStripes = '';
            const renderLimit = Math.min(numSlots, 48);

            const [baseH, baseM] = startHour.split(':').map(Number);
            for (let i = 0; i < renderLimit; i++) {
                const slotStartMin = baseH * 60 + baseM + (i * slotCycle);
                const slotEndMin = slotStartMin + duracion;
                const h1 = Math.floor(slotStartMin / 60) % 24;
                const m1 = slotStartMin % 60;
                const h2 = Math.floor(slotEndMin / 60) % 24;
                const m2 = slotEndMin % 60;
                const t1 = `${String(h1).padStart(2, '0')}:${String(m1).padStart(2, '0')}`;
                const t2 = `${String(h2).padStart(2, '0')}:${String(m2).padStart(2, '0')}`;
                const margenInfo = margen > 0 ? ` (+${margen}m margen)` : '';

                slotStripes += `<div class="fc-gcal-slot-stripe" style="background-color: ${stripeBg} !important; border: 1px solid ${stripeBorder} !important;" title="Cupo #${i + 1}: ${t1} - ${t2} (${duracion} min)${margenInfo}"></div>`;
            }

            const html = `
                <div class="fc-gcal-appointment-block" style="border: 2px solid ${customColor} !important; background-color: ${bgTint} !important;">
                    <div class="fc-gcal-appointment-header" style="border-bottom: 1px dashed ${hexToRgba(customColor, isDark ? 0.45 : 0.35)} !important;">
                        <div class="fc-gcal-icon-badge" style="background-color: ${customColor} !important;">
                            <i class="fa-solid fa-table-cells"></i>
                        </div>
                        <span class="fc-gcal-cupos-text" style="color: ${customColor} !important; font-weight: 800;">${numSlots} cupos</span>
                    </div>
                    <div class="fc-gcal-stripes-container">
                        ${slotStripes}
                    </div>
                </div>
            `;
            return { html: html };
        },

        // Limpiar el marco externo nativo de FullCalendar
        eventDidMount: function (info) {
            if (info.el) {
                info.el.style.setProperty('background', 'transparent', 'important');
                info.el.style.setProperty('background-color', 'transparent', 'important');
                info.el.style.setProperty('border', 'none', 'important');
                info.el.style.setProperty('border-color', 'transparent', 'important');
                info.el.style.setProperty('box-shadow', 'none', 'important');
                info.el.style.setProperty('padding', '0', 'important');
                info.el.style.setProperty('margin', '0', 'important');
            }
            const mainEl = info.el.querySelector('.fc-event-main');
            if (mainEl) {
                mainEl.style.setProperty('padding', '0', 'important');
                mainEl.style.setProperty('background', 'transparent', 'important');
                mainEl.style.setProperty('height', '100%', 'important');
                mainEl.style.setProperty('width', '100%', 'important');
            }
        }
    });

    calendar.render();

    // Recalcular tamaño del calendario automáticamente al colapsar/expandir el sidebar
    if (typeof ResizeObserver !== 'undefined') {
        let resizeRaf = null;
        const calendarResizeObserver = new ResizeObserver(() => {
            if (resizeRaf) cancelAnimationFrame(resizeRaf);
            resizeRaf = requestAnimationFrame(() => {
                calendar.updateSize();
            });
        });
        calendarResizeObserver.observe(calendarEl);
    }
    setTimeout(() => calendar.updateSize(), 340);

    // Observador para cambios dinámicos de tema (Claro / Oscuro)
    const themeObserver = new MutationObserver(function (mutations) {
        for (const m of mutations) {
            if (m.attributeName === 'data-mode' || m.attributeName === 'class') {
                actualizarCalendarioPreview();
                break;
            }
        }
    });
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-mode', 'class'] });
    if (document.body) {
        themeObserver.observe(document.body, { attributes: true, attributeFilter: ['class'] });
    }

    // ========================================================
    // 6. NAVEGACIÓN DE FECHAS EN TOPBAR
    // ========================================================
    if (btnHoy) {
        btnHoy.addEventListener('click', function () {
            calendar.today();
        });
    }

    if (btnPrev) {
        btnPrev.addEventListener('click', function () {
            calendar.prev();
        });
    }

    if (btnNext) {
        btnNext.addEventListener('click', function () {
            calendar.next();
        });
    }

    if (btnActualizar) {
        btnActualizar.addEventListener('click', function () {
            actualizarVistaYCalendario(true);
            mostrarToastExito('Se refrescaron los cupos y la vista previa.');
        });
    }

    // ========================================================
    // 7. SINCRONIZACIÓN REACTIVA DE EVENTOS Y CÁLCULOS
    // ========================================================
    function actualizarVistaYCalendario(reRenderHtml = true) {
        if (reRenderHtml) {
            renderDiasSemana();
        }

        const duracion = getDuracionConsultaMinutos();
        const margen = getMargenMinutos();
        const slotCycle = duracion + margen;
        let totalMinutosSemana = 0;
        let totalCuposSemana = 0;

        diasState.forEach(d => {
            if (d.activo) {
                d.intervalos.forEach(it => {
                    if (it.hora_inicio && it.hora_fin) {
                        const [h1, m1] = it.hora_inicio.split(':').map(Number);
                        const [h2, m2] = it.hora_fin.split(':').map(Number);
                        const minIni = h1 * 60 + m1;
                        const minFin = h2 * 60 + m2;
                        if (minFin > minIni) {
                            const diff = minFin - minIni;
                            totalMinutosSemana += diff;
                            if (diff >= duracion) {
                                totalCuposSemana += (margen > 0)
                                    ? (1 + Math.floor((diff - duracion) / (duracion + margen)))
                                    : Math.floor(diff / duracion);
                            }
                        }
                    }
                });
            }
        });

        // Actualizar badges de capacidad
        if (calculoHorasBadge) {
            const horas = Math.floor(totalMinutosSemana / 60);
            const mins = totalMinutosSemana % 60;
            calculoHorasBadge.textContent = `${horas}h ${mins < 10 ? '0' : ''}${mins}m total`;
        }
        if (calculoCuposBadge) {
            calculoCuposBadge.innerHTML = `<i class="fa-solid fa-ticket mr-1"></i> ~${totalCuposSemana} fichas / sem`;
        }

        actualizarCalendarioPreview();
    }

    function actualizarCalendarioPreview() {
        if (!calendar) return;

        const duracion = getDuracionConsultaMinutos();
        const titulo = (tituloInput && tituloInput.value.trim()) ? tituloInput.value.trim() : 'Consulta General';
        const customColor = selectedBlockColor || '#0b8043';

        // Obtener la fecha inicial de la semana visible en FullCalendar
        const view = calendar.view;
        const startWeek = new Date(view.activeStart);

        const eventos = [];

        // 1. Cargar y pintar las OTRAS agendas ya asignadas de este médico (fondo ocupado)
        const otrasAgendasScript = document.getElementById('data-otras-agendas');
        let otrasAgendas = [];
        try {
            if (otrasAgendasScript && otrasAgendasScript.textContent.trim()) {
                otrasAgendas = JSON.parse(otrasAgendasScript.textContent.trim());
            }
        } catch (e) {
            console.error('Error parseando otras agendas:', e);
        }

        otrasAgendas.forEach(oa => {
            const diaFecha = new Date(startWeek);
            const offset = (oa.dia_semana === 6) ? 0 : (oa.dia_semana + 1);
            diaFecha.setDate(diaFecha.getDate() + offset);

            const yyyy = diaFecha.getFullYear();
            const mm = String(diaFecha.getMonth() + 1).padStart(2, '0');
            const dd = String(diaFecha.getDate()).padStart(2, '0');
            const fechaStr = `${yyyy}-${mm}-${dd}`;

            eventos.push({
                id: `otra_${oa.id}_${oa.dia_semana}`,
                title: oa.tipo_atencion,
                start: `${fechaStr}T${oa.hora_inicio}:00`,
                end: `${fechaStr}T${oa.hora_fin}:00`,
                display: 'auto',
                backgroundColor: 'transparent',
                borderColor: 'transparent',
                textColor: oa.color || '#64748b',
                extendedProps: {
                    is_otra_agenda: true,
                    tipo_atencion: oa.tipo_atencion,
                    color: oa.color || '#64748b',
                    nota: oa.nota,
                    start_time: oa.hora_inicio,
                    end_time: oa.hora_fin
                }
            });
        });

        // 2. Generar eventos interactivos para la agenda que se está editando
        diasState.forEach(d => {
            if (!d.activo || !d.intervalos || d.intervalos.length === 0) return;

            const diaFecha = new Date(startWeek);
            const offset = (d.dia_semana === 6) ? 0 : (d.dia_semana + 1);
            diaFecha.setDate(diaFecha.getDate() + offset);

            const yyyy = diaFecha.getFullYear();
            const mm = String(diaFecha.getMonth() + 1).padStart(2, '0');
            const dd = String(diaFecha.getDate()).padStart(2, '0');
            const fechaStr = `${yyyy}-${mm}-${dd}`;

            d.intervalos.forEach((it, itIdx) => {
                if (!it.hora_inicio || !it.hora_fin) return;
                const [h1, m1] = it.hora_inicio.split(':').map(Number);
                const [h2, m2] = it.hora_fin.split(':').map(Number);
                const diffMin = (h2 * 60 + m2) - (h1 * 60 + m1);

                if (diffMin > 0) {
                    eventos.push({
                        id: `preview_${d.dia_semana}_${itIdx}`,
                        title: titulo,
                        start: `${fechaStr}T${it.hora_inicio}:00`,
                        end: `${fechaStr}T${it.hora_fin}:00`,
                        display: 'auto',
                        backgroundColor: 'transparent',
                        borderColor: 'transparent',
                        textColor: customColor,
                        extendedProps: {
                            is_ausencia: false,
                            duracion_total_min: diffMin,
                            duracion_consulta: duracion,
                            start_time: it.hora_inicio
                        }
                    });
                }
            });
        });

        // Reemplazar eventos en FullCalendar
        calendar.removeAllEvents();
        calendar.addEventSource(eventos);
    }

    // Función para detectar solapamientos entre la agenda actual y las demás agendas del médico
    function detectarConflictosOtrasAgendas() {
        const otrasAgendasScript = document.getElementById('data-otras-agendas');
        let otrasAgendas = [];
        try {
            if (otrasAgendasScript && otrasAgendasScript.textContent.trim()) {
                otrasAgendas = JSON.parse(otrasAgendasScript.textContent.trim());
            }
        } catch (e) {
            return [];
        }

        if (!otrasAgendas || otrasAgendas.length === 0) return [];

        const conflictos = [];
        diasState.forEach(d => {
            if (!d.activo || !d.intervalos) return;
            d.intervalos.forEach(it => {
                if (!it.hora_inicio || !it.hora_fin) return;
                otrasAgendas.forEach(oa => {
                    if (oa.dia_semana === d.dia_semana) {
                        // Comprobar colisión: iniA < finB && finA > iniB
                        if (it.hora_inicio < oa.hora_fin && it.hora_fin > oa.hora_inicio) {
                            conflictos.push({
                                dia: d.nombre,
                                nuevo: `${it.hora_inicio} - ${it.hora_fin}`,
                                existente: `${oa.tipo_atencion} (${oa.hora_inicio} - ${oa.hora_fin})`
                            });
                        }
                    }
                });
            });
        });
        return conflictos;
    }

    // Validación en tiempo real para evitar duplicar nombres de agendas existentes
    function validarTituloAgenda() {
        if (!tituloInput) return true;
        const titulo = tituloInput.value.trim();
        const originalInput = document.getElementById('original-tipo-atencion');
        const original = originalInput ? originalInput.value.trim().toLowerCase() : '';
        const alertaEl = document.getElementById('alerta-titulo-duplicado');
        const alertaTexto = document.getElementById('alerta-titulo-texto');

        if (!titulo) {
            if (alertaEl) alertaEl.classList.add('hidden');
            tituloInput.classList.remove('border-rose-500', 'ring-1', 'ring-rose-500');
            return true;
        }

        const otrasScript = document.getElementById('data-otras-agendas');
        let nombresOcupados = [];
        try {
            if (otrasScript && otrasScript.textContent.trim()) {
                const otras = JSON.parse(otrasScript.textContent.trim());
                nombresOcupados = [...new Set(otras.map(o => (o.tipo_atencion || '').trim()))];
            }
        } catch(e) {}

        const esDuplicado = nombresOcupados.some(n => n.toLowerCase() === titulo.toLowerCase() && n.toLowerCase() !== original);

        if (esDuplicado) {
            tituloInput.classList.add('border-rose-500', 'ring-1', 'ring-rose-500');
            if (alertaEl && alertaTexto) {
                alertaTexto.textContent = `Este médico ya tiene una agenda llamada "${titulo}". No se permite duplicar nombres de agenda; ingrese un nombre distintivo (ej. Emergencias, Turno Noche).`;
                alertaEl.classList.remove('hidden');
            }
            return false;
        } else {
            tituloInput.classList.remove('border-rose-500', 'ring-1', 'ring-rose-500');
            if (alertaEl) alertaEl.classList.add('hidden');
            return true;
        }
    }

    function syncResumenDatosAgenda() {
        const resTitulo = document.getElementById('resumen-agenda-titulo');
        const resConsultorio = document.getElementById('resumen-agenda-consultorio');
        const resDuracion = document.getElementById('resumen-agenda-duracion');
        const resDot = document.getElementById('resumen-agenda-color-dot');

        if (resTitulo && tituloInput) {
            resTitulo.textContent = tituloInput.value.trim() || 'Sin nombre asignado';
        }
        if (resConsultorio && consultorioSelect) {
            const opt = consultorioSelect.options[consultorioSelect.selectedIndex];
            const txt = (opt && consultorioSelect.value) ? opt.text.split(' - ')[0].trim() : 'Sin consultorio fijo';
            resConsultorio.innerHTML = `<i class="fa-solid fa-door-open text-primary mr-1"></i>${txt}`;
        }
        if (resDuracion && duracionSelect) {
            const mins = (duracionSelect.value === 'custom' && duracionCustomInput)
                ? (duracionCustomInput.value || '20')
                : duracionSelect.value;
            const receso = getRecesoConsultaMinutos();
            const recesoTxt = receso > 0 ? ` + ${receso}m receso` : '';
            resDuracion.innerHTML = `<i class="fa-regular fa-clock text-primary mr-1"></i>${mins} min${recesoTxt}`;
        }
        if (resDot && colorValInput) {
            resDot.style.backgroundColor = colorValInput.value || selectedBlockColor || '#0b8043';
        }
    }

    if (tituloInput) {
        tituloInput.addEventListener('input', () => { validarTituloAgenda(); syncResumenDatosAgenda(); });
        tituloInput.addEventListener('change', () => { validarTituloAgenda(); syncResumenDatosAgenda(); });
    }
    if (consultorioSelect) {
        consultorioSelect.addEventListener('change', syncResumenDatosAgenda);
    }
    if (duracionSelect) {
        duracionSelect.addEventListener('change', syncResumenDatosAgenda);
    }
    if (duracionCustomInput) {
        duracionCustomInput.addEventListener('input', syncResumenDatosAgenda);
    }
    colorSwatches.forEach(s => s.addEventListener('click', () => setTimeout(syncResumenDatosAgenda, 10)));

    // Primera ejecución para pintar estado inicial
    syncResumenDatosAgenda();
    actualizarVistaYCalendario(true);

    // ========================================================
    // 8. GUARDAR AGENDA SEMANAL POR LOTE (AJAX POST)
    // ========================================================
    if (btnGuardar) {
        btnGuardar.addEventListener('click', function () {
            const medicoId = getMedicoId();
            if (!medicoId) {
                Swal.fire({
                    icon: 'warning',
                    title: 'Seleccione un médico',
                    text: 'Debe seleccionar un médico para configurar su agenda.',
                    confirmButtonColor: 'var(--primary)'
                });
                return;
            }

            const abrirModalDatos = () => {
                const modalEl = document.getElementById('modalDatosAgenda');
                if (modalEl && typeof bootstrap !== 'undefined') {
                    bootstrap.Modal.getOrCreateInstance(modalEl).show();
                }
            };

            const tipoAtencion = (tituloInput && tituloInput.value.trim()) ? tituloInput.value.trim() : '';
            if (!tipoAtencion) {
                abrirModalDatos();
                Swal.fire({
                    icon: 'warning',
                    title: 'Título Obligatorio',
                    text: 'Debe ingresar un título o tipo de atención para la agenda (ej. Consulta General, Emergencias).',
                    confirmButtonColor: 'var(--primary)'
                });
                if (tituloInput) setTimeout(() => tituloInput.focus(), 250);
                return;
            }

            if (!validarTituloAgenda()) {
                abrirModalDatos();
                Swal.fire({
                    icon: 'warning',
                    title: 'Nombre de Agenda Duplicado',
                    text: `El médico ya cuenta con una agenda llamada "${tipoAtencion}". Elija un nombre diferente para esta nueva agenda (ej. Emergencias, Turno Noche, etc.).`,
                    confirmButtonColor: 'var(--primary)'
                });
                if (tituloInput) setTimeout(() => tituloInput.focus(), 250);
                return;
            }

            const duracion = getDuracionConsultaMinutos();
            let nota = '';
            if (notaInput) {
                nota = notaInput.value.trim();
            }

            // Verificar que al menos un día esté activo
            const tieneDiasActivos = diasState.some(d => d.activo && d.intervalos.length > 0);
            if (!tieneDiasActivos) {
                Swal.fire({
                    icon: 'warning',
                    title: 'Disponibilidad Vacía',
                    text: 'Debe habilitar al menos un día con horario de atención para guardar la agenda.',
                    confirmButtonColor: 'var(--primary)'
                });
                return;
            }

            // Validar que todas las horas sean lógicas (inicio < fin)
            for (const d of diasState) {
                if (d.activo) {
                    for (const it of d.intervalos) {
                        if (!it.hora_inicio || !it.hora_fin || it.hora_inicio >= it.hora_fin) {
                            Swal.fire({
                                icon: 'error',
                                title: `Horario Inválido en ${d.nombre}`,
                                text: `La hora de inicio (${it.hora_inicio || '--:--'}) debe ser anterior a la hora de fin (${it.hora_fin || '--:--'}).`,
                                confirmButtonColor: 'var(--primary)'
                            });
                            return;
                        }
                    }
                }
            }

            // Validar prevención de colisiones con otras agendas del médico
            const conflictos = detectarConflictosOtrasAgendas();
            if (conflictos.length > 0) {
                const c = conflictos[0];
                Swal.fire({
                    icon: 'error',
                    title: 'Conflicto de Horario',
                    html: `
                        <div class="text-left text-xs space-y-2">
                            <p>El horario configurado colisiona con otra agenda de este médico:</p>
                            <div class="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-600 font-bold">
                                • ${c.dia}: ${c.nuevo}
                            </div>
                            <p class="text-subtitle-custom">Se solapa con: <strong>${c.existente}</strong></p>
                            <p class="text-muted-custom">Modifique el horario para que no coincida con turnos ya programados.</p>
                        </div>
                    `,
                    confirmButtonColor: 'var(--primary)'
                });
                return;
            }

            const originalInput = document.getElementById('original-tipo-atencion');
            const esNuevaInput = document.getElementById('es-nueva-agenda');
            const originalTipoAtencion = originalInput ? originalInput.value.trim() : '';
            const esNueva = esNuevaInput ? (esNuevaInput.value === '1') : false;

            const payload = {
                medico_id: medicoId,
                tipo_atencion: tipoAtencion,
                original_tipo_atencion: originalTipoAtencion,
                es_nueva: esNueva,
                consultorio_id: (consultorioSelect && consultorioSelect.value) ? consultorioSelect.value : null,
                duracion_consulta: duracion,
                receso_minutos: getRecesoConsultaMinutos(),
                nota: nota,
                color: selectedBlockColor,
                dias: diasState.map(d => ({
                    dia_semana: d.dia_semana,
                    activo: d.activo,
                    intervalos: d.intervalos
                }))
            };

            const csrfToken = csrfTokenInput ? csrfTokenInput.value : '';

            isSavingNow = true;
            btnGuardar.disabled = true;
            btnGuardar.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Guardando...';

            fetch('/medicos/turnos/guardar-lote/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken
                },
                body: JSON.stringify(payload)
            })
            .then(res => res.json())
            .then(data => {
                btnGuardar.disabled = false;
                btnGuardar.innerHTML = '<i class="fa-solid fa-floppy-disk text-sm"></i> <span>Guardar Agenda</span> <i class="fa-solid fa-arrow-right text-xs"></i>';
                if (data && data.ok && pendingNavigationUrl) {
                    const dest = pendingNavigationUrl;
                    pendingNavigationUrl = null;
                    window.location.href = dest;
                    return;
                }
                if (!data || !data.ok) {
                    isSavingNow = false;
                    pendingNavigationUrl = null;
                }

                if (data.ok) {
                    Swal.fire({
                        icon: 'success',
                        title: `¡Agenda "${data.tipo_atencion}" Guardada!`,
                        text: `Se configuraron ${data.total_turnos} turnos con ~${data.total_cupos_semanales} cupos semanales.`,
                        showCancelButton: true,
                        confirmButtonText: '<i class="fa-solid fa-calendar-days mr-1"></i> Ver en Agenda General',
                        cancelButtonText: 'Continuar editando',
                        confirmButtonColor: 'var(--primary)'
                    }).then((result) => {
                        if (result.isConfirmed) {
                            window.location.href = `/medicos/turnos/?medico_id=${encodeURIComponent(medicoId)}`;
                        } else {
                            window.location.href = `/medicos/turnos/configurar/?medico_id=${encodeURIComponent(medicoId)}&agenda=${encodeURIComponent(data.tipo_atencion)}`;
                        }
                    });
                } else {
                    Swal.fire({
                        icon: 'error',
                        title: 'Error al Guardar',
                        text: data.mensaje || 'No se pudo procesar la configuración.',
                        confirmButtonColor: 'var(--primary)'
                    });
                }
            })
            .catch(err => {
                btnGuardar.disabled = false;
                btnGuardar.innerHTML = '<i class="fa-solid fa-floppy-disk text-sm"></i> <span>Guardar Agenda</span> <i class="fa-solid fa-arrow-right text-xs"></i>';
                if (data && data.ok && pendingNavigationUrl) {
                    const dest = pendingNavigationUrl;
                    pendingNavigationUrl = null;
                    window.location.href = dest;
                    return;
                }
                if (!data || !data.ok) {
                    isSavingNow = false;
                    pendingNavigationUrl = null;
                }
                console.error('Error guardando agenda:', err);
                Swal.fire({
                    icon: 'error',
                    title: 'Error de Conexión',
                    text: 'Ocurrió un error al comunicarse con el servidor.',
                    confirmButtonColor: 'var(--primary)'
                });
            });
        });
    }

    // 9. ELIMINAR AGENDA COMPLETA
    const btnEliminarAgenda = document.getElementById('btn-eliminar-agenda');
    if (btnEliminarAgenda) {
        btnEliminarAgenda.addEventListener('click', function () {
            const medicoId = getMedicoId();
            const originalInput = document.getElementById('original-tipo-atencion');
            const tipoAtencion = originalInput ? originalInput.value.trim() : '';
            if (!medicoId || !tipoAtencion) return;

            Swal.fire({
                icon: 'warning',
                title: `¿Eliminar agenda "${tipoAtencion}"?`,
                text: 'Se eliminarán todos los turnos asignados a esta agenda. Las demás agendas del médico permanecerán sin cambios.',
                showCancelButton: true,
                confirmButtonText: '<i class="fa-solid fa-trash-can mr-1"></i> Sí, eliminar agenda',
                cancelButtonText: 'Cancelar',
                confirmButtonColor: '#ef4444'
            }).then((result) => {
                if (result.isConfirmed) {
                    fetch('/medicos/turnos/agenda/eliminar/', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRFToken': csrfTokenInput ? csrfTokenInput.value : ''
                        },
                        body: JSON.stringify({
                            medico_id: medicoId,
                            tipo_atencion: tipoAtencion
                        })
                    })
                    .then(res => res.json())
                    .then(resData => {
                        if (resData.ok) {
                            Swal.fire({
                                icon: 'success',
                                title: 'Agenda Eliminada',
                                text: resData.mensaje,
                                confirmButtonColor: 'var(--primary)'
                            }).then(() => {
                                window.location.href = `/medicos/turnos/configurar/?medico_id=${encodeURIComponent(medicoId)}`;
                            });
                        } else {
                            Swal.fire({
                                icon: 'error',
                                title: 'Error',
                                text: resData.mensaje || 'No se pudo eliminar la agenda.',
                                confirmButtonColor: 'var(--primary)'
                            });
                        }
                    })
                    .catch(err => {
                        console.error('Error eliminando agenda:', err);
                    });
                }
            });
        });
    }

    // 10. BUSCADOR INTERACTIVO EN VIVO PARA 50+ AGENDAS
    const filtroAgendasInput = document.getElementById('filtro-agendas-input');
    const btnLimpiarFiltro = document.getElementById('btn-limpiar-filtro-agendas');
    const chipsAgendas = document.querySelectorAll('.agenda-chip-item');
    const noMatchEl = document.getElementById('no-agendas-filter-match');

    if (filtroAgendasInput) {
        filtroAgendasInput.addEventListener('input', function () {
            const query = this.value.trim().toLowerCase();
            let visibles = 0;
            chipsAgendas.forEach(chip => {
                const nombre = chip.dataset.nombre || '';
                const matches = !query || nombre.includes(query);
                chip.classList.toggle('hidden', !matches);
                if (matches) visibles++;
            });
            if (btnLimpiarFiltro) {
                btnLimpiarFiltro.classList.toggle('hidden', query === '');
            }
            if (noMatchEl) {
                noMatchEl.classList.toggle('hidden', visibles > 0);
            }
        });

        if (btnLimpiarFiltro) {
            btnLimpiarFiltro.addEventListener('click', function () {
                filtroAgendasInput.value = '';
                filtroAgendasInput.dispatchEvent(new Event('input'));
                filtroAgendasInput.focus();
            });
        }
    }

    // Revertir a valores iniciales
    if (btnRevertir) {
        btnRevertir.addEventListener('click', function () {
            inicializarEstado();

    // Protección contra cambios sin guardar al cambiar de agenda o crear nueva
    let isSavingNow = false;
    let pendingNavigationUrl = null;
    const getSnapshotActual = () => JSON.stringify({
        titulo: tituloInput ? tituloInput.value.trim() : '',
        consultorio: consultorioSelect ? consultorioSelect.value : '',
        duracion: getDuracionConsultaMinutos(),
        receso: getRecesoConsultaMinutos(),
        color: (selectedBlockColor || '').toLowerCase(),
        dias: diasState.map(d => ({ a: d.activo, i: d.intervalos }))
    });
    const initialStateSnapshot = getSnapshotActual();
    const hayCambiosSinGuardar = () => !isSavingNow && (getSnapshotActual() !== initialStateSnapshot);

    const confirmarSalidaConCambios = (targetUrl) => {
        if (!hayCambiosSinGuardar()) {
            window.location.href = targetUrl;
            return;
        }
        if (typeof Swal === 'undefined') {
            if (confirm('Tienes cambios sin guardar en esta agenda. ¿Deseas salir sin guardar?')) {
                window.location.href = targetUrl;
            }
            return;
        }
        Swal.fire({
            icon: 'warning',
            title: 'Cambios sin guardar',
            text: 'Realizaste ajustes en esta agenda que aún no se han guardado. ¿Qué deseas hacer?',
            showDenyButton: true,
            showCancelButton: true,
            confirmButtonText: '<i class="fa-solid fa-floppy-disk mr-1"></i> Guardar y continuar',
            denyButtonText: 'Descartar cambios',
            cancelButtonText: 'Seguir editando',
            confirmButtonColor: 'var(--primary)',
            denyButtonColor: '#ef4444'
        }).then(result => {
            if (result.isConfirmed) {
                pendingNavigationUrl = targetUrl;
                if (btnGuardar) btnGuardar.click();
            } else if (result.isDenied) {
                isSavingNow = true;
                window.location.href = targetUrl;
            }
        });
    };

    document.querySelectorAll('.agenda-chip-item, #btn-link-nueva-agenda').forEach(link => {
        link.addEventListener('click', function (e) {
            const href = this.getAttribute('href');
            if (!href) return;
            if (hayCambiosSinGuardar()) {
                e.preventDefault();
                confirmarSalidaConCambios(href);
            }
        });
    });
            actualizarVistaYCalendario(true);
            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'info',
                    title: 'Valores Revertidos',
                    text: 'Se restablecieron los horarios a los valores cargados inicialmente.',
                    timer: 1400,
                    showConfirmButton: false
                });
            }
        });
    }

});
