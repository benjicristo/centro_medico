/**
 * Módulo de Gestión de Agenda y Calendario de Médicos
 * Centro Médico - Material Design 3 / Modular Architecture
 */

document.addEventListener('DOMContentLoaded', function () {
    const calendarEl = document.getElementById('calendar-turnos');
    if (!calendarEl) return;

    const selectMedicoEl = document.getElementById('select-medico');
    const noDispModalEl = document.getElementById('modalNoDisponible');
    const verNoDispModalEl = document.getElementById('modalDetalleNoDisponible');

    const bsNoDispModal = noDispModalEl ? new bootstrap.Modal(noDispModalEl) : null;
    const bsVerNoDispModal = verNoDispModalEl ? new bootstrap.Modal(verNoDispModalEl) : null;

    // Obtener ID del médico seleccionado actual
    function getSelectedMedicoId() {
        if (selectMedicoEl) {
            return selectMedicoEl.value;
        }
        const hiddenInput = document.getElementById('current-medico-id');
        return hiddenInput ? hiddenInput.value : '';
    }

    // Obtener nombre del médico seleccionado
    function getSelectedMedicoNombre() {
        if (selectMedicoEl && selectMedicoEl.options[selectMedicoEl.selectedIndex]) {
            return selectMedicoEl.options[selectMedicoEl.selectedIndex].text.trim();
        }
        const nameEl = document.getElementById('current-medico-name');
        return nameEl ? nameEl.textContent.trim() : 'Médico';
    }

    // Actualizar nombre, IDs y enlaces dinámicos según el médico activo
    function syncMedicoInfo() {
        const medicoId = getSelectedMedicoId();
        const medicoNombre = getSelectedMedicoNombre();

        document.querySelectorAll('.input-medico-id').forEach(input => {
            input.value = medicoId;
        });

        document.querySelectorAll('.display-medico-nombre').forEach(span => {
            span.textContent = medicoNombre;
        });

        const linkDropdown = document.getElementById('btn-crear-agenda-dropdown');
        if (linkDropdown && medicoId) {
            linkDropdown.href = `/medicos/turnos/configurar/?medico_id=${encodeURIComponent(medicoId)}&nueva=1`;
        }

        const linkGestionar = document.getElementById('btn-gestionar-agendas-dropdown');
        if (linkGestionar && medicoId) {
            linkGestionar.href = `/medicos/turnos/configurar/?medico_id=${encodeURIComponent(medicoId)}`;
        }
    }

    // Notificación estándar SweetAlert2 centrada del sistema
    function notificar(titulo, icono = 'success', texto = '') {
        if (typeof Swal !== 'undefined') {
            Swal.fire({
                icon: icono,
                title: titulo,
                text: texto,
                confirmButtonText: 'Aceptar',
                confirmButtonColor: 'var(--primary)'
            });
        } else {
            alert(titulo + (texto ? ': ' + texto : ''));
        }
    }

    // Función auxiliar para convertir hex a rgba con opacidad
    function hexToRgba(hex, alpha) {
        if (!hex) return `rgba(11, 128, 67, ${alpha})`;
        let c = hex.replace('#', '');
        if (c.length === 3) c = c.split('').map(x => x + x).join('');
        const num = parseInt(c, 16);
        return `rgba(${(num >> 16) & 255}, ${(num >> 8) & 255}, ${num & 255}, ${alpha})`;
    }

    // ========================================================
    // 1. INICIALIZACIÓN DE FULLCALENDAR (24 HORAS CON SCROLL)
    // ========================================================
    const calendar = new FullCalendar.Calendar(calendarEl, {
        themeSystem: 'standard',
        locale: 'es',
        initialView: 'timeGridWeek',
        firstDay: 1, // Lunes
        height: 750,
        stickyHeaderDates: true,
        slotMinTime: '00:00:00',
        slotMaxTime: '24:00:00',
        scrollTime: '07:00:00',
        allDaySlot: true,
        allDayText: 'Todo el día',
        slotDuration: '00:30:00',
        slotLabelInterval: '01:00',
        slotLabelFormat: {
            hour: '2-digit',
            minute: '2-digit',
            hour12: false
        },
        expandRows: true,
        nowIndicator: true,
        buttonText: {
            today: 'Hoy',
            month: 'Mes',
            week: 'Semana',
            day: 'Día',
            list: 'Lista'
        },
        headerToolbar: {
            left: 'prev,next today',
            center: 'title',
            right: 'dayGridMonth,timeGridWeek,timeGridDay,listWeek'
        },
        events: function (info, successCallback, failureCallback) {
            const medicoId = getSelectedMedicoId();
            if (!medicoId) {
                successCallback([]);
                return;
            }

            const url = `/medicos/turnos/eventos-json/?medico_id=${encodeURIComponent(medicoId)}&start=${encodeURIComponent(info.startStr)}&end=${encodeURIComponent(info.endStr)}`;

            fetch(url, { credentials: 'same-origin' })
                .then(response => {
                    if (!response.ok) throw new Error('Error al cargar eventos.');
                    return response.json();
                })
                .then(data => {
                    successCallback(data);
                })
                .catch(error => {
                    console.error('Error cargando eventos:', error);
                    failureCallback(error);
                });
        },
        eventContent: function (arg) {
            const props = arg.event.extendedProps || {};
            
            // Si es vista mensual (dayGridMonth), renderizar chip compacto
            if (arg.view.type === 'dayGridMonth') {
                const dotColor = props.color || arg.event.backgroundColor || '#0b8043';
                return {
                    html: `
                        <div class="flex items-center gap-1.5 px-1.5 py-0.5 rounded-md truncate text-[11px] font-bold" style="color: ${dotColor};">
                            <span class="w-2 h-2 rounded-full inline-block shrink-0" style="background-color: ${dotColor};"></span>
                            <span class="truncate">${props.hora_inicio ? `${props.hora_inicio} ` : ''}${props.tipo_atencion || arg.event.title}</span>
                        </div>
                    `
                };
            }

            if (props.type === 'no_disponible') {
                return {
                    html: `
                        <div class="fc-agenda-card fc-agenda-card-blocked">
                            <div>
                                <div class="fc-agenda-title text-rose-500 dark:text-rose-400">
                                    <i class="fa-solid fa-ban text-xs shrink-0"></i>
                                    <span class="truncate">${arg.event.title}</span>
                                </div>
                                <div class="fc-agenda-time text-muted-custom">
                                    <i class="fa-regular fa-clock text-[9px] shrink-0"></i>
                                    <span>${props.hora_inicio && props.hora_fin ? `${props.hora_inicio} - ${props.hora_fin}` : 'Todo el día'}</span>
                                </div>
                            </div>
                            ${props.motivo ? `
                                <div class="text-[9px] text-rose-600 dark:text-rose-400 font-semibold italic truncate mt-1">
                                    ${props.motivo}
                                </div>
                            ` : ''}
                        </div>
                    `
                };
            }

            if (props.type === 'por_asignar') {
                return {
                    html: `
                        <div class="h-full w-full rounded-xl p-2 flex items-center justify-center text-center text-xs font-semibold text-muted-custom border border-dashed border-card">
                            <i class="fa-regular fa-clock mr-1.5 opacity-60"></i> Sin horario asignado
                        </div>
                    `
                };
            }

            // Turno Disponible con el color configurado para esta agenda
            const evColor = props.color || arg.event.backgroundColor || '#0b8043';
            const cuposTexto = props.total_cupos ? `~${props.total_cupos} cupos` : '';
            const consultorioTexto = props.consultorio || props.nota || '';

            return {
                html: `
                    <div class="fc-agenda-card" style="--agenda-color: ${evColor};">
                        <div>
                            <div class="fc-agenda-title" title="${props.tipo_atencion || arg.event.title}">
                                <i class="fa-solid fa-calendar-check text-[10px] shrink-0"></i>
                                <span class="truncate">${props.tipo_atencion || arg.event.title}</span>
                            </div>
                            <div class="fc-agenda-time">
                                <i class="fa-regular fa-clock text-[9px] text-muted-custom shrink-0"></i>
                                <span>${props.hora_inicio || ''} - ${props.hora_fin || ''}</span>
                            </div>
                            ${cuposTexto ? `
                                <div class="fc-agenda-badge">
                                    <i class="fa-solid fa-ticket text-[8px] text-primary"></i>
                                    <span>${cuposTexto}</span>
                                    ${props.duracion ? `<span class="opacity-60 font-normal">(${props.duracion}m)</span>` : ''}
                                </div>
                            ` : ''}
                        </div>
                        ${consultorioTexto ? `
                            <div class="fc-agenda-consultorio" title="${consultorioTexto}">
                                <i class="fa-solid fa-door-open text-[8px] text-primary shrink-0"></i>
                                <span class="truncate">${consultorioTexto}</span>
                            </div>
                        ` : ''}
                    </div>
                `
            };
        },
        eventDidMount: function (info) {
            if (info.el) {
                info.el.style.setProperty('background', 'transparent', 'important');
                info.el.style.setProperty('background-color', 'transparent', 'important');
                info.el.style.setProperty('border', 'none', 'important');
                info.el.style.setProperty('border-color', 'transparent', 'important');
                info.el.style.setProperty('box-shadow', 'none', 'important');
                info.el.style.setProperty('padding', '1px', 'important');
            }
            const mainEl = info.el.querySelector('.fc-event-main');
            if (mainEl) {
                mainEl.style.setProperty('padding', '0', 'important');
                mainEl.style.setProperty('background', 'transparent', 'important');
                mainEl.style.setProperty('height', '100%');
            }
        },
        eventClick: function (info) {
            const props = info.event.extendedProps;
            if (props && props.type === 'no_disponible') {
                abrirDetalleNoDisponible(props);
            } else if (props && props.type === 'disponible') {
                const cuposTexto = props.total_cupos ? `<p><strong>Capacidad estimada:</strong> ~${props.total_cupos} cupos (${props.duracion} min/consulta)</p>` : '';
                const salaTexto = props.nota ? `<p><strong>Consultorio / Lugar:</strong> ${props.nota}</p>` : '';
                
                if (typeof Swal !== 'undefined') {
                    Swal.fire({
                        icon: 'info',
                        title: `${props.tipo_atencion}`,
                        html: `
                            <div class="text-left text-xs space-y-2 py-1">
                                <p><strong>Horario:</strong> ${props.hora_inicio} - ${props.hora_fin}</p>
                                ${cuposTexto}
                                ${salaTexto}
                            </div>
                        `,
                        showCancelButton: true,
                        confirmButtonText: '<i class="fa-solid fa-pen-to-square mr-1"></i> Configurar esta agenda',
                        cancelButtonText: 'Cerrar',
                        confirmButtonColor: 'var(--primary)'
                    }).then((result) => {
                        if (result.isConfirmed) {
                            const mId = getSelectedMedicoId();
                            window.location.href = `/medicos/turnos/configurar/?medico_id=${encodeURIComponent(mId)}&agenda=${encodeURIComponent(props.tipo_atencion)}`;
                        }
                    });
                } else {
                    const detalle = `${props.tipo_atencion} (${props.hora_inicio} - ${props.hora_fin})`;
                    notificar('Turno de Atención Médica', 'info', detalle);
                }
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

    // Observador para cambios de modo Claro / Oscuro en tiempo real sin recargar página
    const themeObserver = new MutationObserver(function (mutations) {
        mutations.forEach(function (mutation) {
            if (mutation.attributeName === 'data-mode' || mutation.attributeName === 'class' || mutation.attributeName === 'data-theme') {
                if (calendar) {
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
                }
            }
        });
    });
    themeObserver.observe(document.documentElement, { attributes: true });

    // ========================================================
    // 2. DETALLE DE HORARIO NO DISPONIBLE
    // ========================================================
    function abrirDetalleNoDisponible(props) {
        document.getElementById('nd-det-fecha').textContent = props.fecha || '-';
        const rango = (props.hora_inicio && props.hora_fin)
            ? `${props.hora_inicio} a ${props.hora_fin}`
            : 'Todo el día';
        document.getElementById('nd-det-rango').textContent = rango;
        document.getElementById('nd-det-motivo').textContent = props.motivo || 'Sin motivo especificado';

        const btnEliminar = document.getElementById('btn-eliminar-nodisponible');
        if (btnEliminar) {
            btnEliminar.dataset.id = props.no_disponible_id;
        }

        if (bsVerNoDispModal) {
            bsVerNoDispModal.show();
        }
    }

    const btnEliminarNoDisp = document.getElementById('btn-eliminar-nodisponible');
    if (btnEliminarNoDisp) {
        btnEliminarNoDisp.addEventListener('click', function () {
            const id = this.dataset.id;
            if (!id) return;

            const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]').value;

            Swal.fire({
                title: '¿Rehabilitar horario?',
                text: 'Se eliminará el bloqueo de ausencia y el médico volverá a tener disponible este rango horario.',
                icon: 'question',
                showCancelButton: true,
                confirmButtonColor: '#0f766e',
                cancelButtonColor: '#64748b',
                confirmButtonText: 'Sí, rehabilitar',
                cancelButtonText: 'Cancelar'
            }).then((result) => {
                if (result.isConfirmed) {
                    fetch(`/medicos/turnos/no-disponible/eliminar/${id}/`, {
                        method: 'POST',
                        headers: {
                            'X-CSRFToken': csrfToken,
                            'X-Requested-With': 'XMLHttpRequest'
                        }
                    })
                    .then(res => res.json())
                    .then(data => {
                        if (data.ok) {
                            if (bsVerNoDispModal) bsVerNoDispModal.hide();
                            calendar.refetchEvents();
                            notificar('Operación Exitosa', 'success', data.mensaje);
                        } else {
                            Swal.fire({
                                icon: 'error',
                                title: 'Error',
                                text: data.mensaje || 'No se pudo eliminar el bloqueo.',
                                confirmButtonColor: 'var(--primary)',
                                confirmButtonText: 'Aceptar'
                            });
                        }
                    })
                    .catch(err => {
                        console.error(err);
                        Swal.fire('Error', 'Ocurrió un error en la comunicación con el servidor.', 'error');
                    });
                }
            });
        });
    }

    // ========================================================
    // 3. CAMBIO DE MÉDICO EN SELECTOR (ADMIN)
    // ========================================================
    if (selectMedicoEl) {
        selectMedicoEl.addEventListener('change', function () {
            syncMedicoInfo();
            calendar.refetchEvents();
        });
    }

    // Al abrir el modal de no disponible, sincronizar médico y fecha por defecto hoy
    if (noDispModalEl) {
        noDispModalEl.addEventListener('show.bs.modal', function () {
            syncMedicoInfo();
            const fechaInput = document.querySelector('#form-horario-no-disponible [name="fecha"]');
            if (fechaInput && !fechaInput.value) {
                const now = new Date();
                const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
                fechaInput.value = today;
                fechaInput.min = today;
            }
        });
    }

    // ========================================================
    // 4. ENVÍO DE FORMULARIO DE NO DISPONIBLE VÍA AJAX
    // ========================================================
    const formNoDisp = document.getElementById('form-horario-no-disponible');
    if (formNoDisp) {
        formNoDisp.addEventListener('submit', function (e) {
            e.preventDefault();
            const submitBtn = document.getElementById('btn-submit-nodisponible');
            const originalText = submitBtn.innerHTML;
            submitBtn.disabled = true;
            submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1.5"></i> Registrando...';

            const formData = new FormData(this);

            fetch('/medicos/turnos/no-disponible/guardar/', {
                method: 'POST',
                body: formData,
                headers: {
                    'X-Requested-With': 'XMLHttpRequest'
                }
            })
            .then(res => res.json())
            .then(data => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalText;

                if (data.ok) {
                    if (bsNoDispModal) bsNoDispModal.hide();
                    formNoDisp.reset();
                    calendar.refetchEvents();
                    notificar('Operación Exitosa', 'success', data.mensaje);
                } else {
                    const errorMsg = data.errores ? data.errores.join('<br>') : (data.mensaje || 'Ocurrió un error.');
                    Swal.fire({
                        icon: 'warning',
                        title: 'Error al Registrar Ausencia',
                        html: errorMsg,
                        confirmButtonColor: 'var(--primary)',
                        confirmButtonText: 'Entendido'
                    });
                }
            })
            .catch(err => {
                submitBtn.disabled = false;
                submitBtn.innerHTML = originalText;
                console.error(err);
                Swal.fire('Error', 'Ocurrió un error al registrar la ausencia.', 'error');
            });
        });
    }

    // Inicializar sincronización al cargar la página
    syncMedicoInfo();
});
