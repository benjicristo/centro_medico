(function () {
    'use strict';

    let estadoFiltroActual = {
        search: '',
        uso: '',
        piso: '',
        status: 'all'
    };

    function leerConfig() {
        const el = document.getElementById('consultorios-config-data');
        if (!el) return {};
        try {
            return JSON.parse(el.textContent) || {};
        } catch (e) {
            return {};
        }
    }

    // 1. Asignador inteligente de íconos médicos según uso operativo y nombre
    function aplicarIconosClinicos() {
        document.querySelectorAll('.room-smart-icon').forEach(box => {
            const uso = box.getAttribute('data-room-uso') || 'CONSULTA';
            const text = (box.getAttribute('data-room-text') || '').toLowerCase();
            let iconClass = 'fa-solid fa-stethoscope';

            if (uso === 'TRIAJE' || text.includes('triaje') || text.includes('enfermer')) {
                iconClass = 'fa-solid fa-heart-pulse';
            } else if (uso === 'COMUN' || text.includes('espera') || text.includes('recepci')) {
                iconClass = 'fa-solid fa-users';
            } else if (text.includes('laboratorio') || text.includes('muestra') || text.includes('sangre')) {
                iconClass = 'fa-solid fa-flask-vial';
            } else if (text.includes('ecograf') || text.includes('rayos') || text.includes('imagen')) {
                iconClass = 'fa-solid fa-wave-square';
            } else if (text.includes('odont') || text.includes('dental')) {
                iconClass = 'fa-solid fa-tooth';
            } else if (text.includes('quir') || text.includes('cirug')) {
                iconClass = 'fa-solid fa-kit-medical';
            } else if (uso === 'APOYO' || text.includes('proced') || text.includes('curaci')) {
                iconClass = 'fa-solid fa-syringe';
            } else if (text.includes('emergencia') || text.includes('urgencia')) {
                iconClass = 'fa-solid fa-truck-medical';
            }
            box.innerHTML = `<i class="${iconClass}"></i>`;
        });
    }

    // 2. Motor de Filtrado en Vivo sobre el Plano Jenga 2D
    function aplicarFiltrosEnVivo(cfg) {
        const { search, uso, piso, status } = estadoFiltroActual;
        const hayFiltroDetalle = search !== '' || uso !== '' || status !== 'all';

        document.querySelectorAll('#plano-view-container .consultorio-item').forEach(card => {
            const matchSearch = !search || (card.dataset.search || '').includes(search);
            const matchUso = !uso || card.dataset.uso === uso;
            const matchPiso = piso === '' || card.dataset.piso === String(piso);
            const matchStatus = status === 'all' || card.dataset.status === status;

            card.classList.toggle('hidden', !(matchSearch && matchUso && matchPiso && matchStatus));
        });

        let pisosVisibles = 0;
        document.querySelectorAll('.edificio-nivel-bloque').forEach(bloque => {
            const bloquePiso = bloque.getAttribute('data-nivel-piso');
            const matchPiso = piso === '' || bloquePiso === String(piso);
            const salasVisiblesEnPiso = bloque.querySelectorAll('.consultorio-item:not(.hidden)').length;

            bloque.querySelectorAll('.consultorio-slot-vacio').forEach(slot => {
                slot.classList.toggle('hidden', hayFiltroDetalle);
            });

            const mostrarBloque = matchPiso && (!hayFiltroDetalle || salasVisiblesEnPiso > 0);
            bloque.classList.toggle('hidden', !mostrarBloque);
            if (mostrarBloque) pisosVisibles++;
        });

        const planoNoResults = document.getElementById('plano-no-results');
        if (planoNoResults) {
            planoNoResults.classList.toggle('hidden', pisosVisibles > 0);
        }

        const contadorEl = document.getElementById('contador-resultados');
        if (contadorEl && cfg) {
            if (hayFiltroDetalle || piso !== '') {
                const visibles = document.querySelectorAll('#plano-view-container .consultorio-item:not(.hidden)').length;
                contadorEl.textContent = `Mostrando ${visibles} sala${visibles === 1 ? '' : 's'}`;
            } else {
                contadorEl.textContent = `${cfg.totalSalas || 0} de ${cfg.capacidadTotal || 0} espacios identificados`;
            }
        }

        const hayFiltrosActivos = hayFiltroDetalle || piso !== '';
        const btnReset = document.getElementById('btn-reset-filtros');
        if (btnReset) {
            if (hayFiltrosActivos) {
                btnReset.classList.remove('hidden');
                btnReset.classList.add('inline-flex', 'items-center', 'justify-center', 'gap-1.5');
            } else {
                btnReset.classList.add('hidden');
                btnReset.classList.remove('inline-flex', 'items-center', 'justify-center', 'gap-1.5');
            }
        }
        document.getElementById('btn-clear-search')?.classList.toggle('hidden', search === '');
    }

    $(document).ready(function () {
        const cfg = leerConfig();
        const pisosInfo = cfg.pisosInfo || {};
        aplicarIconosClinicos();

        // Mostrar toast pendiente tras un movimiento Drag & Drop exitoso
        const toastPendiente = sessionStorage.getItem('cm_consultorios_toast');
        if (toastPendiente) {
            sessionStorage.removeItem('cm_consultorios_toast');
            if (typeof window.mostrarToast === 'function') {
                window.mostrarToast('success', toastPendiente, 2800);
            }
        }

        window.resetearFiltros = function () {
            estadoFiltroActual = { search: '', uso: '', piso: '', status: 'all' };
            $('#filtro-busqueda').val('');
            $('#filtro-uso').val('');
            $('.floor-pill').removeClass('active');
            $('.floor-pill[data-floor=""]').addClass('active');
            $('.kpi-filter-card').removeClass('ring-active');
            $('.kpi-filter-card[data-filter-status="all"]').addClass('ring-active');
            aplicarFiltrosEnVivo(cfg);
        };

        // --- Eventos de Filtros Instantáneos ---
        $('#filtro-busqueda').on('input', function () {
            estadoFiltroActual.search = $(this).val().trim().toLowerCase();
            aplicarFiltrosEnVivo(cfg);
        });

        $('#btn-clear-search').on('click', function () {
            $('#filtro-busqueda').val('').trigger('input');
        });

        $('#filtro-uso').on('change', function () {
            estadoFiltroActual.uso = $(this).val();
            aplicarFiltrosEnVivo(cfg);
        });

        $('.floor-pill').on('click', function () {
            $('.floor-pill').removeClass('active');
            $(this).addClass('active');
            estadoFiltroActual.piso = $(this).attr('data-floor');
            aplicarFiltrosEnVivo(cfg);
        });

        $('.kpi-filter-card').on('click', function () {
            const targetStatus = $(this).data('filter-status');
            $('.kpi-filter-card').removeClass('ring-active');
            $(this).addClass('ring-active');
            estadoFiltroActual.status = targetStatus;
            aplicarFiltrosEnVivo(cfg);
        });

        $('#btn-reset-filtros').on('click', window.resetearFiltros);

        // =========================================================================
        // MODAL OOP DE CONSULTORIO / SALA
        // =========================================================================
        const modalEl = document.getElementById('consultorioFormModal');
        const modal = modalEl ? new bootstrap.Modal(modalEl) : null;
        const $formConsultorio = $('#consultorio-form');
        const modalTitle = $('#consultorioFormModalLabel');
        const submitBtnText = $('#submit-btn-text');
        const hiddenId = $('#modal-consultorio-id');
        const inputNombre = $formConsultorio.find('[name="nombre"]');
        const inputPiso = $formConsultorio.find('[name="piso"]');
        const inputPosicion = $formConsultorio.find('[name="posicion"]');
        const selectUso = $formConsultorio.find('[name="uso_sala"]');
        const inputUsoPersonalizado = $formConsultorio.find('[name="uso_personalizado"]');
        const usoPersonalizadoWrap = $('#uso-personalizado-wrap');
        const inputEquipamiento = $formConsultorio.find('[name="equipamiento"]');
        const checkActivo = $formConsultorio.find('[name="activo"]');
        const pisoBadge = $('#modal-piso-capacidad-badge');
        const ubicacionResumen = $('#modal-ubicacion-resumen');
        const pisoSelectWrap = $('#modal-piso-select-wrap');

        const totalSalasActuales = parseInt(cfg.totalSalas || 0, 10);
        const capacidadTotalSede = parseInt(cfg.capacidadTotal || 0, 10);
        let originalEditPiso = null;

        function setFieldError(errId, $field, msg) {
            const $err = $('#' + errId);
            if (msg) {
                $err.text(msg).removeClass('hidden');
                if ($field) $field.addClass('border-rose-500');
            } else {
                $err.text('').addClass('hidden');
                if ($field) $field.removeClass('border-rose-500');
            }
        }

        function limpiarErroresConsultorio() {
            setFieldError('error-cons-piso', inputPiso, '');
            setFieldError('error-cons-nombre', inputNombre, '');
        }

        function actualizarBadgePiso() {
            if (!pisoBadge.length || !inputPiso.length) return;
            const pVal = String(inputPiso.val() ?? '');
            const info = pisosInfo[pVal];
            const posVal = inputPosicion.length ? inputPosicion.val() : '';
            if (ubicacionResumen.length) {
                const nombreP = info ? info.nombre : (Number(pVal) === 0 ? 'Planta Baja' : `Piso ${pVal}`);
                ubicacionResumen.text(posVal ? `${nombreP} · Espacio #${posVal}` : nombreP);
            }
            if (!info) {
                pisoBadge.text('').addClass('hidden');
                return;
            }
            pisoBadge.removeClass('hidden');
            const editandoMismoPiso = hiddenId.val() && String(originalEditPiso) === pVal;
            if (info.capacidad > 0 && info.libres === 0 && !editandoMismoPiso) {
                pisoBadge
                    .text(`${info.usadas}/${info.capacidad} · Nivel lleno`)
                    .removeClass('bg-primary-rgba text-primary')
                    .addClass('bg-rose-500/10 text-rose-600 dark:text-rose-400');
            } else {
                pisoBadge
                    .text(`${info.libres} libre${info.libres === 1 ? '' : 's'} de ${info.capacidad}`)
                    .removeClass('bg-rose-500/10 text-rose-600 dark:text-rose-400')
                    .addClass('bg-primary-rgba text-primary');
            }
        }

        function seleccionarPisoValido(pisoObjetivo) {
            if (!inputPiso.length) return;
            const targetStr = String(pisoObjetivo);
            if (inputPiso.find(`option[value="${targetStr}"]`).length) {
                inputPiso.val(targetStr);
            } else {
                const firstOpt = inputPiso.find('option').first().val();
                if (firstOpt !== undefined) inputPiso.val(firstOpt);
            }
            actualizarBadgePiso();
        }

        function seleccionarUso(usoVal) {
            const val = usoVal || 'CONSULTA';
            if (selectUso.length) selectUso.val(val);
            $('.uso-sala-card').each(function () {
                const isSelected = $(this).data('uso-val') === val;
                $(this).toggleClass('selected', isSelected);
            });
            if (usoPersonalizadoWrap.length) {
                usoPersonalizadoWrap.toggleClass('hidden', val !== 'OTRO');
            }
        }

        function sincronizarChipsEquipamiento() {
            const actual = (inputEquipamiento.val() || '')
                .split(',')
                .map(s => s.trim().toLowerCase())
                .filter(Boolean);
            $('.equip-chip').each(function () {
                const item = ($(this).data('equip') || '').trim().toLowerCase();
                $(this).toggleClass('active', actual.includes(item));
            });
        }

        $('.uso-sala-card').on('click', function () {
            const val = $(this).data('uso-val');
            seleccionarUso(val);
            if (val === 'OTRO') {
                setTimeout(() => inputUsoPersonalizado.focus(), 80);
            }
        });

        $('#btn-toggle-cambiar-piso').on('click', function () {
            pisoSelectWrap.toggleClass('hidden');
        });

        $('.equip-chip').on('click', function () {
            const item = ($(this).data('equip') || '').trim();
            if (!item || !inputEquipamiento.length) return;
            let lista = (inputEquipamiento.val() || '')
                .split(',')
                .map(s => s.trim())
                .filter(Boolean);

            const idx = lista.findIndex(x => x.toLowerCase() === item.toLowerCase());
            if (idx >= 0) {
                lista.splice(idx, 1);
            } else {
                lista.push(item);
            }
            inputEquipamiento.val(lista.join(', '));
            sincronizarChipsEquipamiento();
        });

        inputEquipamiento.on('input', sincronizarChipsEquipamiento);

        function abrirModalNuevoEspacio(pisoTarget, posicionTarget, nombreSugerido) {
            if (!modal) return;
            if (totalSalasActuales >= capacidadTotalSede) {
                Swal.fire({
                    icon: 'info',
                    title: 'Capacidad de Salas Completa',
                    html: `Esta sede ya tiene identificadas todas sus <strong>${capacidadTotalSede} salas configuradas</strong>.<br><br>Si habilitaste más espacios físicos, amplía los pisos o salas desde <strong>Sedes y Clínicas</strong>.`,
                    confirmButtonText: 'Entendido',
                    confirmButtonColor: 'var(--primary)'
                });
                return;
            }

            limpiarErroresConsultorio();
            originalEditPiso = null;
            const pisoSel = pisoTarget !== undefined && pisoTarget !== null ? pisoTarget : cfg.defaultPiso;
            const posNum = posicionTarget ? parseInt(posicionTarget, 10) : null;
            const infoP = pisosInfo[String(pisoSel)];
            const nombreNivel = infoP ? infoP.nombre : (Number(pisoSel) === 0 ? 'Planta Baja' : `Piso ${pisoSel}`);

            modalTitle.text(posNum ? `Configurar Espacio #${posNum} (${nombreNivel})` : 'Configurar Espacio Físico');
            submitBtnText.text('Guardar Espacio');
            hiddenId.val('');
            inputNombre.val('');
            inputNombre.attr('placeholder', nombreSugerido ? `Ej. ${nombreSugerido}` : 'Ej. Consultorio 101, Triaje PB, Ecografía...');
            if (inputPosicion.length) inputPosicion.val(posNum || '');
            if (pisoSelectWrap.length) pisoSelectWrap.addClass('hidden');
            seleccionarPisoValido(pisoSel);
            seleccionarUso('CONSULTA');
            if (inputUsoPersonalizado.length) inputUsoPersonalizado.val('');
            inputEquipamiento.val('');
            sincronizarChipsEquipamiento();
            checkActivo.prop('checked', true);

            modal.show();
            setTimeout(() => inputNombre.focus(), 250);
        }

        $(document).on('click', '.btn-asignar-slot', function () {
            const piso = $(this).data('piso');
            const posicion = $(this).data('posicion') || '';
            const sugerido = $(this).data('sugerido') || '';
            abrirModalNuevoEspacio(piso, posicion, sugerido);
        });

        $(document).on('click', '.btn-editar-consultorio', function () {
            if (!modal) return;
            const btn = $(this);
            const activo = btn.data('activo') === true || btn.data('activo') === 'true';

            limpiarErroresConsultorio();
            originalEditPiso = String(btn.data('piso'));
            modalTitle.text('Editar Consultorio o Sala');
            submitBtnText.text('Actualizar Espacio');
            hiddenId.val(btn.data('id'));
            inputNombre.val(btn.data('nombre'));
            if (inputPosicion.length) inputPosicion.val(btn.data('posicion') || '');
            if (pisoSelectWrap.length) pisoSelectWrap.addClass('hidden');
            seleccionarPisoValido(btn.data('piso'));
            seleccionarUso(btn.data('uso') || 'CONSULTA');
            if (inputUsoPersonalizado.length) inputUsoPersonalizado.val(btn.data('uso-personalizado') || '');
            inputEquipamiento.val(btn.data('equipamiento') || '');
            sincronizarChipsEquipamiento();
            checkActivo.prop('checked', activo);

            modal.show();
            setTimeout(() => inputNombre.focus(), 250);
        });

        inputPiso.on('change', function () {
            setFieldError('error-cons-piso', inputPiso, '');
            if (inputPosicion.length && (!hiddenId.val() || String(originalEditPiso) !== String($(this).val()))) {
                inputPosicion.val('');
            }
            actualizarBadgePiso();
        });

        inputNombre.on('input', function () {
            const limpio = $(this).val().replace(/[^A-Za-zÁÉÍÓÚáéíóúÑñ0-9\s.,\-\/#]/g, '');
            if (limpio !== $(this).val()) $(this).val(limpio);
            setFieldError('error-cons-nombre', inputNombre, '');
        });

        $formConsultorio.on('submit', function (e) {
            limpiarErroresConsultorio();
            let valid = true;

            const nombreVal = (inputNombre.val() || '').trim();
            if (nombreVal.length < 2) {
                setFieldError('error-cons-nombre', inputNombre, 'Ingresa un nombre o número de al menos 2 caracteres.');
                valid = false;
            } else {
                const currentId = String(hiddenId.val() || '');
                let duplicado = false;
                document.querySelectorAll('#plano-view-container .btn-editar-consultorio').forEach(b => {
                    if (String(b.dataset.id) !== currentId && (b.dataset.nombre || '').trim().toLowerCase() === nombreVal.toLowerCase()) {
                        duplicado = true;
                    }
                });
                if (duplicado) {
                    setFieldError('error-cons-nombre', inputNombre, `Ya existe un espacio llamado "${nombreVal}" en esta sede.`);
                    valid = false;
                }
            }

            const pisoVal = String(inputPiso.val() ?? '');
            const infoPiso = pisosInfo[pisoVal];
            const isEdit = Boolean(hiddenId.val());
            const editandoMismoPiso = isEdit && String(originalEditPiso) === pisoVal;

            if (!pisoVal) {
                setFieldError('error-cons-piso', inputPiso, 'Selecciona un nivel o piso válido.');
                valid = false;
            } else if (infoPiso && infoPiso.capacidad > 0 && infoPiso.libres <= 0 && !editandoMismoPiso) {
                setFieldError('error-cons-piso', inputPiso, `${infoPiso.nombre} ya tiene todas sus salas ocupadas (${infoPiso.usadas}/${infoPiso.capacidad}). Elige otro piso o amplía su capacidad en Sedes y Clínicas.`);
                valid = false;
            }

            if (!valid) {
                e.preventDefault();
                e.stopImmediatePropagation();
            }
        });

        // Reapertura automática si hubo errores de servidor o ?edit=ID
        if (cfg.abrirModalForm || (cfg.editMode && cfg.editId)) {
            originalEditPiso = cfg.editMode ? String(inputPiso.val() ?? '') : null;
            actualizarBadgePiso();
            seleccionarUso(selectUso.val() || 'CONSULTA');
            sincronizarChipsEquipamiento();
            modal?.show();
        } else {
            actualizarBadgePiso();
            seleccionarUso(selectUso.val() || 'CONSULTA');
        }

        // =========================================================================
        // DRAG & DROP ENTRE ESPACIOS Y PISOS (CON AMPLIACIÓN AUTOMÁTICA DE SEDE)
        // =========================================================================
        let draggedItem = null;

        function limpiarClasesDrag() {
            document.querySelectorAll('.drop-over').forEach(el => el.classList.remove('drop-over'));
            document.querySelectorAll('.drop-over-floor, .drop-over-full').forEach(el => {
                el.classList.remove('drop-over-floor', 'drop-over-full');
            });
        }

        function ejecutarMovimientoSala(salaId, salaNombre, payload) {
            if (!cfg.urlMoverPattern) return;
            const url = cfg.urlMoverPattern.replace('/0/', `/${salaId}/`);

            fetch(url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': cfg.csrfToken,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify(payload)
            })
            .then(r => r.json())
            .then(resp => {
                if (resp.ok) {
                    sessionStorage.setItem('cm_consultorios_toast', resp.mensaje || 'Ubicación actualizada.');
                    window.location.reload();
                    return;
                }

                if (resp.data && resp.data.code === 'PISO_LLENO' && !payload.ampliar_piso) {
                    const { piso_nombre, usadas, capacidad } = resp.data;
                    Swal.fire({
                        icon: 'question',
                        title: `${piso_nombre} está lleno (${usadas}/${capacidad})`,
                        html: `No quedan espacios libres en <strong>${piso_nombre}</strong>.<br><br>¿Deseas agregar <strong>+1 espacio adicional</strong> a ${piso_nombre} en la configuración de la sede y mover <strong>"${salaNombre}"</strong> allí?`,
                        showCancelButton: true,
                        confirmButtonText: 'Sí, ampliar (+1) y mover',
                        cancelButtonText: 'Cancelar',
                        confirmButtonColor: 'var(--primary)'
                    }).then(result => {
                        if (result.isConfirmed) {
                            ejecutarMovimientoSala(salaId, salaNombre, Object.assign({}, payload, { ampliar_piso: true }));
                        }
                    });
                } else {
                    Swal.fire({
                        icon: 'error',
                        title: 'No se pudo mover',
                        text: resp.mensaje || 'Ocurrió un error al actualizar la ubicación.',
                        confirmButtonColor: 'var(--primary)'
                    });
                }
            })
            .catch(() => {
                Swal.fire({
                    icon: 'error',
                    title: 'Error de conexión',
                    text: 'No fue posible comunicarse con el servidor.',
                    confirmButtonColor: 'var(--primary)'
                });
            });
        }

        document.querySelectorAll('#plano-view-container .consultorio-item[draggable="true"]').forEach(card => {
            card.addEventListener('dragstart', function (e) {
                draggedItem = this;
                this.classList.add('is-dragging');
                if (e.dataTransfer) {
                    e.dataTransfer.effectAllowed = 'move';
                    e.dataTransfer.setData('text/plain', this.dataset.id || '');
                }
            });

            card.addEventListener('dragend', function () {
                this.classList.remove('is-dragging');
                limpiarClasesDrag();
                draggedItem = null;
            });

            // Permitir soltar sobre otra tarjeta para intercambiar posición
            card.addEventListener('dragover', function (e) {
                if (!draggedItem || draggedItem === this) return;
                e.preventDefault();
                e.stopPropagation();
                limpiarClasesDrag();
                this.classList.add('drop-over');
            });

            card.addEventListener('dragleave', function () {
                this.classList.remove('drop-over');
            });

            card.addEventListener('drop', function (e) {
                if (!draggedItem || draggedItem === this) return;
                e.preventDefault();
                e.stopPropagation();
                limpiarClasesDrag();
                ejecutarMovimientoSala(draggedItem.dataset.id, draggedItem.dataset.nombre, {
                    swap_consultorio_id: parseInt(this.dataset.id, 10)
                });
            });
        });

        // Soltar sobre un espacio vacío específico (conserva la posición exacta)
        document.querySelectorAll('#plano-view-container .consultorio-slot-vacio').forEach(slot => {
            slot.addEventListener('dragover', function (e) {
                if (!draggedItem) return;
                e.preventDefault();
                e.stopPropagation();
                limpiarClasesDrag();
                this.classList.add('drop-over');
            });

            slot.addEventListener('dragleave', function () {
                this.classList.remove('drop-over');
            });

            slot.addEventListener('drop', function (e) {
                if (!draggedItem) return;
                e.preventDefault();
                e.stopPropagation();
                limpiarClasesDrag();
                ejecutarMovimientoSala(draggedItem.dataset.id, draggedItem.dataset.nombre, {
                    target_piso: parseInt(this.dataset.piso, 10),
                    target_posicion: parseInt(this.dataset.posicion, 10)
                });
            });
        });

        // Soltar sobre el bloque general de otro piso (si está lleno, ofrece ampliar +1)
        document.querySelectorAll('#plano-view-container .edificio-nivel-bloque').forEach(bloque => {
            bloque.addEventListener('dragover', function (e) {
                if (!draggedItem) return;
                const targetPiso = String(this.dataset.nivelPiso);
                if (String(draggedItem.dataset.piso) === targetPiso) return;
                e.preventDefault();
                limpiarClasesDrag();
                const libres = parseInt(this.dataset.nivelLibres || '0', 10);
                this.classList.add(libres > 0 ? 'drop-over-floor' : 'drop-over-full');
            });

            bloque.addEventListener('dragleave', function (e) {
                if (!this.contains(e.relatedTarget)) {
                    this.classList.remove('drop-over-floor', 'drop-over-full');
                }
            });

            bloque.addEventListener('drop', function (e) {
                if (!draggedItem) return;
                const targetPiso = String(this.dataset.nivelPiso);
                if (String(draggedItem.dataset.piso) === targetPiso) return;
                e.preventDefault();
                limpiarClasesDrag();
                ejecutarMovimientoSala(draggedItem.dataset.id, draggedItem.dataset.nombre, {
                    target_piso: parseInt(targetPiso, 10)
                });
            });
        });

        // =========================================================================
        // ACCIONES DE CONSULTORIO (TOGGLE ACTIVO / PAPELERA)
        // =========================================================================
        $(document).on('click', '.btn-toggle-consultorio', function (e) {
            e.preventDefault();
            const id = $(this).data('id');
            const nombre = $(this).data('nombre');
            const activo = $(this).data('activo') === true || $(this).data('activo') === 'true';
            const accion = activo ? 'desactivar' : 'activar';

            Swal.fire({
                title: `¿Desea ${accion} este espacio?`,
                text: `"${nombre}" cambiará a estado ${activo ? 'pausado' : 'operativo'}.`,
                icon: 'question',
                showCancelButton: true,
                confirmButtonText: `Sí, ${accion}`,
                cancelButtonText: 'Cancelar',
                confirmButtonColor: activo ? '#f59e0b' : '#10b981'
            }).then((result) => {
                if (result.isConfirmed) {
                    const form = document.getElementById('toggle-consultorio-form');
                    form.action = `/clinica/consultorios/toggle/${id}/`;
                    form.submit();
                }
            });
        });

        $(document).on('click', '.btn-eliminar-consultorio', function (e) {
            e.preventDefault();
            const id = $(this).data('id');
            const nombre = $(this).data('nombre');

            Swal.fire({
                title: '¿Mover a papelera de reciclaje?',
                text: `El consultorio "${nombre}" se moverá a la papelera. Podrá ser restaurado por un administrador cuando sea requerido.`,
                icon: 'warning',
                showCancelButton: true,
                confirmButtonText: 'Sí, mover a papelera',
                cancelButtonText: 'Cancelar',
                confirmButtonColor: '#ef4444'
            }).then((result) => {
                if (result.isConfirmed) {
                    const form = document.getElementById('delete-consultorio-form');
                    form.action = `/clinica/consultorios/eliminar/${id}/`;
                    form.submit();
                }
            });
        });
    });
})();
