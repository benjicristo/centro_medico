(function () {
    'use strict';

    const root = document.getElementById('triaje-app');
    if (!root) return;

    const apiColaUrl = root.dataset.apiCola;
    const apiCalendarioUrl = root.dataset.apiCalendario;
    const apiEvaluarUrl = root.dataset.apiEvaluar;
    const apiRegistrarBase = root.dataset.apiRegistrarBase;
    const sedeId = root.dataset.sedeId || 'all';
    const editarCodigoInicial = (root.dataset.editarCodigo || '').trim();

    let estado = null;
    let tabActiva = 'pendientes';
    let modoVista = 'tarjetas';
    let pasoActual = 1;
    let codigoSeleccionado = null;
    let itemSeleccionado = null;
    let esMenorSeleccionado = false;
    let soloLecturaModal = false;
    let ultimaEvaluacion = null;
    let calendarInstance = null;

    let wsSocket = null;
    let wsReconnectTimer = null;
    let wsPingTimer = null;
    let pollingTimer = null;
    let cerrandoPagina = false;
    let editarInicialAplicado = false;

    const elBadgePend = document.getElementById('badge-tab-pendientes');
    const elBadgeReal = document.getElementById('badge-tab-realizados');
    const elChipUrg = document.getElementById('chip-urgentes');
    const elUltimaAct = document.getElementById('triaje-ultima-act');
    const elWsDot = document.getElementById('triaje-ws-dot');
    const elWsLabel = document.getElementById('triaje-ws-label');
    const elListaCola = document.getElementById('triaje-lista-cola');
    const elBuscar = document.getElementById('triaje-buscar');

    const tabPendBtn = document.getElementById('tab-pendientes');
    const tabRealBtn = document.getElementById('tab-realizados');
    const btnModoTarjetas = document.getElementById('btn-modo-tarjetas');
    const btnModoCalendario = document.getElementById('btn-modo-calendario');
    const vistaTarjetas = document.getElementById('vista-triaje-tarjetas');
    const vistaCalendario = document.getElementById('vista-triaje-calendario');
    const btnRefrescar = document.getElementById('btn-refrescar-triaje');

    const elModal = document.getElementById('modal-evaluar-triaje');
    const elStepper = document.getElementById('triaje-stepper');
    const elStepInd1 = document.getElementById('step-ind-1');
    const elStepInd2 = document.getElementById('step-ind-2');
    const elPaso1 = document.getElementById('triaje-paso-1');
    const elPaso2 = document.getElementById('triaje-paso-2');
    const elForm = document.getElementById('triaje-form');
    const elCodigoInput = document.getElementById('triaje-codigo-cita');
    const elSelFicha = document.getElementById('sel-ficha');
    const elSelPaciente = document.getElementById('sel-paciente');
    const elSelBadgeEdad = document.getElementById('sel-badge-edad');
    const elSelBadgeReadonly = document.getElementById('sel-badge-readonly');
    const elSelMeta = document.getElementById('sel-meta');
    const elSelCitaInfo = document.getElementById('sel-cita-info');

    const inputPas = document.getElementById('input-pas');
    const inputPad = document.getElementById('input-pad');
    const inputFc = document.getElementById('input-fc');
    const inputFr = document.getElementById('input-fr');
    const inputTemp = document.getElementById('input-temp');
    const inputSpo2 = document.getElementById('input-spo2');
    const inputPeso = document.getElementById('input-peso');
    const inputTalla = document.getElementById('input-talla');
    const detailsAntro = document.getElementById('details-antropometria');
    const elImcValor = document.getElementById('triaje-imc-valor');
    const inputObs = document.getElementById('input-observaciones');
    const elAvisoMenorP1 = document.getElementById('aviso-menor-paso1');

    const elResBadge = document.getElementById('res-badge-prioridad');
    const elResDetalle = document.getElementById('res-detalle-motor');
    const elResPuntajeWrap = document.getElementById('res-puntaje-wrap');
    const elResZ = document.getElementById('res-puntaje-z');
    const elResPad = document.getElementById('res-badge-pad');
    const elResAlertas = document.getElementById('res-alertas-lista');
    const elResPlaceholder = document.getElementById('res-placeholder-msg');
    const elBarUrg = document.getElementById('bar-urg');
    const elBarPref = document.getElementById('bar-pref');
    const elBarNorm = document.getElementById('bar-norm');
    const elBarTxtUrg = document.getElementById('bar-txt-urg');
    const elBarTxtPref = document.getElementById('bar-txt-pref');
    const elBarTxtNorm = document.getElementById('bar-txt-norm');
    const elPreviewGrid = document.getElementById('preview-signos-grid');
    const elPreviewExtra = document.getElementById('preview-extra-box');

    const elBloqueManual = document.getElementById('bloque-manual-wrap');
    const elToggleManualLabel = document.getElementById('toggle-manual-label');
    const chkUsarManual = document.getElementById('chk-usar-manual');
    const elAvisoMenor = document.getElementById('aviso-menor-edad');
    const elCamposManual = document.getElementById('campos-manual');
    const selectManual = document.getElementById('select-prioridad-manual');
    const inputMotivoManual = document.getElementById('input-motivo-manual');
    const reqMotivoManual = document.getElementById('req-motivo-manual');

    const btnVolverP1 = document.getElementById('btn-volver-paso1');
    const btnCancelar = document.getElementById('btn-cancelar-triaje-modal');
    const btnRevisar = document.getElementById('btn-revisar-triaje');
    const btnGuardar = document.getElementById('btn-guardar-triaje');

    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text == null ? '' : String(text);
        return div.innerHTML;
    }

    function getCsrfToken() {
        const cookie = document.cookie.split('; ').find(r => r.startsWith('csrftoken='));
        if (cookie) return decodeURIComponent(cookie.split('=')[1]);
        const input = document.querySelector('[name=csrfmiddlewaretoken]');
        return input ? input.value : '';
    }

    function claseBadgePrioridad(nivel) {
        if (nivel === 'URGENTE') return 'triaje-prio-urgente';
        if (nivel === 'PREFERENTE') return 'triaje-prio-preferente';
        if (nivel === 'NORMAL') return 'triaje-prio-normal';
        return 'triaje-prio-manual';
    }

    // Semáforo local inmediato (coherente con curvas Mamdani calibradas a El Alto)
    function semaforoLocal(campo, rawVal) {
        if (rawVal === '' || rawVal == null || isNaN(Number(rawVal))) {
            return { color: 'vacio', etiqueta: '' };
        }
        if (esMenorSeleccionado) {
            return { color: 'neutro', etiqueta: 'Evaluación pediátrica' };
        }
        const v = Number(rawVal);
        if (campo === 'pas') {
            if (v <= 86 || v >= 158) return { color: 'rojo', etiqueta: v <= 86 ? 'Hipotensión' : 'Crisis HTA' };
            if (v < 90 || v > 139) return { color: 'amarillo', etiqueta: 'Rango límite' };
            return { color: 'verde', etiqueta: 'Normal' };
        }
        if (campo === 'pad') {
            if (v < 50 || v >= 110) return { color: 'rojo', etiqueta: v < 50 ? 'PAD crítica baja' : 'PAD crítica alta' };
            if (v < 60 || v >= 90) return { color: 'amarillo', etiqueta: v < 60 ? 'PAD baja (<60)' : 'PAD alta (≥90)' };
            return { color: 'verde', etiqueta: 'Normal' };
        }
        if (campo === 'fc') {
            if (v <= 50 || v >= 122) return { color: 'rojo', etiqueta: v <= 50 ? 'Bradicardia' : 'Taquicardia' };
            if (v < 60 || v > 100) return { color: 'amarillo', etiqueta: 'Moderada' };
            return { color: 'verde', etiqueta: 'Normal' };
        }
        if (campo === 'fr') {
            if (v <= 9 || v >= 26) return { color: 'rojo', etiqueta: v <= 9 ? 'Bradipnea' : 'Taquipnea' };
            if (v < 12 || v > 20) return { color: 'amarillo', etiqueta: 'Límite' };
            return { color: 'verde', etiqueta: 'Normal' };
        }
        if (campo === 'temperatura') {
            if (v <= 35.8 || v >= 38.4) return { color: 'rojo', etiqueta: v <= 35.8 ? 'Hipotermia' : 'Fiebre alta' };
            if (v > 37.4) return { color: 'amarillo', etiqueta: 'Febrícula' };
            return { color: 'verde', etiqueta: 'Normal' };
        }
        if (campo === 'spo2') {
            if (v < 87) return { color: 'rojo', etiqueta: 'Hipoxemia' };
            if (v < 90) return { color: 'amarillo', etiqueta: 'Límite altura' };
            return { color: 'verde', etiqueta: 'Normal (altura)' };
        }
        return { color: 'vacio', etiqueta: '' };
    }

    const rangosDefault = {
        pas: 'Normal: 90–139 mmHg',
        pad: 'Alerta: <60 o ≥90 mmHg',
        fc: 'Normal: 60–100 lpm',
        fr: 'Normal: 12–20 rpm',
        temperatura: 'Normal: 36.0–37.4 °C',
        spo2: 'El Alto normal: ≥90%',
    };

    function pintarSemaforoCampo(campo, inputEl) {
        const dot = document.getElementById(`dot-${campo}`);
        const txt = document.getElementById(`txt-${campo}`);
        if (!dot || !txt || !inputEl) return;

        const info = semaforoLocal(campo, inputEl.value.trim());
        dot.className = `signo-dot signo-dot-${info.color}`;
        if (info.color === 'vacio') {
            txt.className = campo === 'spo2' ? 'text-[10px] text-primary font-bold block' : 'text-[10px] text-muted-custom block font-medium';
            txt.textContent = rangosDefault[campo];
        } else {
            txt.className = `text-[10px] font-bold block signo-txt-${info.color}`;
            txt.textContent = info.etiqueta;
        }
    }

    function pintarTodosSemaforos() {
        pintarSemaforoCampo('pas', inputPas);
        pintarSemaforoCampo('pad', inputPad);
        pintarSemaforoCampo('fc', inputFc);
        pintarSemaforoCampo('fr', inputFr);
        pintarSemaforoCampo('temperatura', inputTemp);
        pintarSemaforoCampo('spo2', inputSpo2);
    }

    function actualizarConteos(data) {
        if (!data || !data.conteos) return;
        if (elBadgePend) elBadgePend.textContent = data.conteos.en_triaje;
        if (elBadgeReal) elBadgeReal.textContent = data.conteos.realizados_hoy;
        if (elChipUrg) elChipUrg.textContent = data.conteos.urgentes;
        if (elUltimaAct) elUltimaAct.textContent = data.hora_servidor || '';
    }

    function renderListaCola() {
        if (!estado || !elListaCola) return;
        const fuente = tabActiva === 'pendientes' ? estado.en_triaje : estado.realizados_hoy;
        const q = (elBuscar ? elBuscar.value : '').trim().toLowerCase();
        const filtrados = q
            ? fuente.filter(item =>
                (item.paciente || '').toLowerCase().includes(q) ||
                (item.documento || '').toLowerCase().includes(q) ||
                (item.ficha_label || '').toLowerCase().includes(q) ||
                (item.codigo_cita || '').toLowerCase().includes(q)
            )
            : fuente;

        if (!filtrados.length) {
            elListaCola.innerHTML = `
                <div class="md:col-span-2 p-10 rounded-2xl border border-dashed border-card bg-main text-center space-y-2">
                    <div class="w-14 h-14 mx-auto rounded-2xl bg-primary-rgba text-primary flex items-center justify-center text-2xl">
                        <i class="fa-solid ${tabActiva === 'pendientes' ? 'fa-mug-hot' : 'fa-clipboard-list'}"></i>
                    </div>
                    <p class="text-sm font-black text-title-custom m-0">
                        ${tabActiva === 'pendientes' ? 'No hay pacientes esperando triaje' : 'Aún no hay triajes registrados hoy'}
                    </p>
                    <p class="text-xs text-muted-custom m-0">
                        ${tabActiva === 'pendientes' ? 'Cuando recepción confirme una llegada aparecerá aquí en tiempo real.' : 'Los pacientes evaluados en la jornada se listarán aquí.'}
                    </p>
                </div>
            `;
            return;
        }

        elListaCola.innerHTML = filtrados.map(item => {
            const edadTxt = item.edad != null ? `${item.edad} años` : 'Edad s/r';
            const badgeEdad = item.es_menor_edad
                ? '<span class="px-2 py-0.5 rounded-full text-[9px] font-black uppercase triaje-prio-manual">Menor &lt;18</span>'
                : '';
            const bordeCls = item.tiene_triaje
                ? (item.nivel_prioridad === 'URGENTE' ? 'borde-urgente' : (item.nivel_prioridad === 'PREFERENTE' ? 'borde-preferente' : 'borde-normal'))
                : '';
            const badgePrio = item.tiene_triaje
                ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase ${claseBadgePrioridad(item.nivel_prioridad)}">${escapeHtml(item.nivel_prioridad_display)}${item.puntaje_difuso != null ? ' · <span class="normal-case">z*</span> ' + Number(item.puntaje_difuso).toFixed(1) : ''}</span>`
                : `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase bg-primary-rgba text-primary border border-primary/20">Por evaluar</span>`;
            const badgePad = item.alerta_diastolica
                ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black uppercase triaje-alerta-pad">PAD</span>'
                : '';
            const resumenSignos = item.tiene_triaje
                ? `<p class="text-[11px] font-semibold text-subtitle-custom m-0 triaje-num-tabular">PA ${escapeHtml(item.presion_sistolica)}/${escapeHtml(item.presion_diastolica)} · SpO2 ${escapeHtml(item.saturacion_oxigeno)}% · ${escapeHtml(item.temperatura)}°C</p>`
                : '';
            const editable = item.puede_editar !== false;
            const btnTxt = !item.tiene_triaje ? 'Evaluar Signos' : (editable ? 'Ver / Editar' : 'Ver Ficha');
            const btnIcon = !item.tiene_triaje ? 'fa-heart-pulse' : (editable ? 'fa-pen-to-square' : 'fa-eye');
            const btnClass = !item.tiene_triaje ? 'btn-primary' : 'btn-outline-secondary';

            return `
                <div class="triaje-queue-card ${bordeCls} p-4 rounded-2xl flex flex-col justify-between gap-3.5">
                    <div class="flex items-start gap-3.5 min-w-0">
                        <div class="w-12 h-12 rounded-2xl bg-primary-rgba text-primary border border-primary/20 font-black text-base flex items-center justify-center triaje-num-tabular shrink-0">
                            ${escapeHtml(item.ficha_label)}
                        </div>
                        <div class="min-w-0 flex-1 space-y-1">
                            <div class="flex items-center gap-1.5 flex-wrap">
                                <span class="text-sm font-black text-title-custom truncate">${escapeHtml(item.paciente)}</span>
                                ${badgeEdad}
                            </div>
                            <div class="flex items-center gap-1.5 flex-wrap">
                                ${badgePrio}
                                ${badgePad}
                            </div>
                            <p class="text-[11px] font-medium text-muted-custom m-0 truncate">
                                ${escapeHtml(item.documento)} · ${escapeHtml(edadTxt)} · ${escapeHtml(item.hora_llegada || item.hora_inicio)}
                            </p>
                            ${resumenSignos}
                        </div>
                    </div>
                    <div class="flex items-center justify-between gap-2 pt-2.5 border-t border-card">
                        <span class="text-[10px] font-semibold text-muted-custom truncate">
                            ${escapeHtml(item.servicio)} · ${escapeHtml(item.consultorio)}
                        </span>
                        <button type="button" data-seleccionar-cita="${escapeHtml(item.codigo_cita)}"
                                class="btn ${btnClass} px-3.5 py-2 rounded-xl text-xs font-black uppercase tracking-wider inline-flex items-center gap-1.5 shrink-0 cursor-pointer whitespace-nowrap">
                            <i class="fa-solid ${btnIcon}"></i>
                            <span>${btnTxt}</span>
                        </button>
                    </div>
                </div>
            `;
        }).join('');
    }

    function buscarItem(codigo) {
        if (!estado) return null;
        return estado.en_triaje.find(i => i.codigo_cita === codigo)
            || estado.realizados_hoy.find(i => i.codigo_cita === codigo)
            || null;
    }

    function actualizarImcLocal() {
        const peso = parseFloat(inputPeso.value);
        const talla = parseFloat(inputTalla.value);
        if (!isNaN(peso) && !isNaN(talla) && peso > 0 && talla > 0) {
            const tm = talla / 100;
            elImcValor.textContent = (peso / (tm * tm)).toFixed(1) + ' kg/m²';
        } else {
            elImcValor.textContent = '—';
        }
    }

    function aplicarModoManualSegunEdad() {
        if (elAvisoMenorP1) elAvisoMenorP1.classList.toggle('hidden', !esMenorSeleccionado);
        if (esMenorSeleccionado) {
            elToggleManualLabel.classList.add('hidden');
            elAvisoMenor.classList.remove('hidden');
            elCamposManual.classList.remove('hidden');
            reqMotivoManual.classList.add('hidden');
            chkUsarManual.checked = true;
        } else {
            elToggleManualLabel.classList.remove('hidden');
            elAvisoMenor.classList.add('hidden');
            reqMotivoManual.classList.remove('hidden');
            elCamposManual.classList.toggle('hidden', !chkUsarManual.checked);
        }
    }

    function setPasoModal(paso) {
        pasoActual = paso;
        const esP1 = (paso === 1);
        elPaso1.classList.toggle('hidden', !esP1);
        elPaso2.classList.toggle('hidden', esP1);

        if (elStepper) elStepper.classList.toggle('hidden', soloLecturaModal);
        if (elStepInd1 && elStepInd2) {
            const c1 = elStepInd1.querySelector('span:first-child');
            const c2 = elStepInd2.querySelector('span:first-child');
            elStepInd1.className = esP1 ? 'inline-flex items-center gap-1.5 text-primary' : 'inline-flex items-center gap-1.5 text-muted-custom';
            elStepInd2.className = !esP1 ? 'inline-flex items-center gap-1.5 text-primary' : 'inline-flex items-center gap-1.5 text-muted-custom';
            c1.className = esP1
                ? 'w-5 h-5 rounded-full bg-primary text-white text-[10px] font-black inline-flex items-center justify-center'
                : 'w-5 h-5 rounded-full border border-card bg-card text-muted-custom text-[10px] font-black inline-flex items-center justify-center';
            c2.className = !esP1
                ? 'w-5 h-5 rounded-full bg-primary text-white text-[10px] font-black inline-flex items-center justify-center'
                : 'w-5 h-5 rounded-full border border-card bg-card text-muted-custom text-[10px] font-black inline-flex items-center justify-center';
        }

        if (soloLecturaModal) {
            btnVolverP1.classList.add('hidden');
            btnRevisar.classList.add('hidden');
            btnGuardar.classList.add('hidden');
            btnCancelar.textContent = 'Cerrar';
        } else if (esP1) {
            btnVolverP1.classList.add('hidden');
            btnRevisar.classList.remove('hidden');
            btnGuardar.classList.add('hidden');
            btnCancelar.textContent = 'Cancelar';
        } else {
            btnVolverP1.classList.remove('hidden');
            btnRevisar.classList.add('hidden');
            btnGuardar.classList.remove('hidden');
            btnCancelar.textContent = 'Cancelar';
        }
    }

    function renderPreviewSignos(estadosMap) {
        const items = [
            { label: 'PAS Sistólica', val: `${inputPas.value} mmHg`, key: 'pas' },
            { label: 'PAD Diastólica', val: `${inputPad.value} mmHg`, key: 'pad' },
            { label: 'Pulso / FC', val: `${inputFc.value} lpm`, key: 'fc' },
            { label: 'Respiración / FR', val: `${inputFr.value} rpm`, key: 'fr' },
            { label: 'Temperatura', val: `${inputTemp.value} °C`, key: 'temperatura' },
            { label: 'SpO2 (El Alto)', val: `${inputSpo2.value} %`, key: 'spo2' },
        ];
        elPreviewGrid.innerHTML = items.map(it => {
            const st = (estadosMap && estadosMap[it.key]) || semaforoLocal(it.key, it.val);
            return `
                <div class="p-3 rounded-2xl border border-card bg-main space-y-1">
                    <div class="flex items-center justify-between gap-1.5">
                        <span class="text-[10px] font-bold uppercase text-muted-custom">${it.label}</span>
                        <span class="signo-dot signo-dot-${escapeHtml(st.color || 'vacio')}"></span>
                    </div>
                    <strong class="text-sm text-title-custom triaje-num-tabular block">${escapeHtml(it.val)}</strong>
                    <span class="text-[10px] font-bold signo-txt-${escapeHtml(st.color || 'neutro')} block">${escapeHtml(st.etiqueta || '')}</span>
                </div>
            `;
        }).join('');

        const extras = [];
        if (inputPeso.value || inputTalla.value) {
            extras.push(`<p class="m-0"><strong>Antropometría:</strong> Peso ${inputPeso.value ? escapeHtml(inputPeso.value) + ' kg' : '—'} · Talla ${inputTalla.value ? escapeHtml(inputTalla.value) + ' cm' : '—'} · IMC ${escapeHtml(elImcValor.textContent)}</p>`);
        }
        if (inputObs.value.trim()) {
            extras.push(`<p class="m-0"><strong>Observaciones:</strong> ${escapeHtml(inputObs.value.trim())}</p>`);
        }
        if (extras.length) {
            elPreviewExtra.classList.remove('hidden');
            elPreviewExtra.innerHTML = extras.join('');
        } else {
            elPreviewExtra.classList.add('hidden');
            elPreviewExtra.innerHTML = '';
        }
    }

    function pintarResultadoEvaluacion(d) {
        ultimaEvaluacion = d;
        if (d.imc != null) {
            elImcValor.textContent = Number(d.imc).toFixed(1) + ' kg/m²';
        }
        renderPreviewSignos(d.estado_signos || {});

        if (d.es_menor_edad) {
            esMenorSeleccionado = true;
            aplicarModoManualSegunEdad();
            elResBadge.className = 'px-3 py-1 rounded-full text-[11px] font-black uppercase triaje-prio-manual';
            elResBadge.textContent = itemSeleccionado && itemSeleccionado.tiene_triaje && soloLecturaModal
                ? itemSeleccionado.nivel_prioridad_display
                : 'Manual (< 18 años)';
            elResDetalle.classList.add('hidden');
            elResPuntajeWrap.classList.add('hidden');
            elResPad.classList.add('hidden');
            elResAlertas.classList.add('hidden');
            elResPlaceholder.classList.remove('hidden');
            elResPlaceholder.textContent = soloLecturaModal
                ? (itemSeleccionado && itemSeleccionado.motivo_ajuste_manual ? `Criterio pediátrico: ${itemSeleccionado.motivo_ajuste_manual}` : 'Evaluación pediátrica manual.')
                : 'Paciente menor de 18 años: selecciona manualmente la prioridad antes de confirmar.';
            return;
        }

        elResPlaceholder.classList.add('hidden');
        elResDetalle.classList.remove('hidden');
        elResPuntajeWrap.classList.remove('hidden');
        const prioMostrar = (soloLecturaModal && itemSeleccionado && itemSeleccionado.nivel_prioridad)
            ? itemSeleccionado.nivel_prioridad
            : d.nivel_prioridad;
        elResBadge.className = `px-3 py-1 rounded-full text-[11px] font-black uppercase ${claseBadgePrioridad(prioMostrar)}`;
        elResBadge.textContent = prioMostrar;
        elResZ.textContent = Number(d.puntaje_difuso).toFixed(2);
        elResPad.classList.toggle('hidden', !d.alerta_diastolica);

        const act = d.activaciones || { urgente: 0, preferente: 0, normal: 0 };
        const pu = Math.round(act.urgente * 100);
        const pp = Math.round(act.preferente * 100);
        const pn = Math.round(act.normal * 100);
        elBarUrg.style.width = pu + '%';
        elBarPref.style.width = pp + '%';
        elBarNorm.style.width = pn + '%';
        elBarTxtUrg.textContent = pu + '%';
        elBarTxtPref.textContent = pp + '%';
        elBarTxtNorm.textContent = pn + '%';

        if (d.detalle_alertas && d.detalle_alertas.length > 0) {
            elResAlertas.classList.remove('hidden');
            elResAlertas.innerHTML = d.detalle_alertas.map(a => `<li>${escapeHtml(a)}</li>`).join('');
        } else {
            elResAlertas.classList.add('hidden');
            elResAlertas.innerHTML = '';
        }
    }

    function abrirModal() {
        if (!elModal) return;
        elModal.classList.remove('hidden');
        elModal.classList.add('flex');
        document.body.style.overflow = 'hidden';
        if (!soloLecturaModal) {
            setTimeout(() => { if (inputPas) inputPas.focus(); }, 60);
        }
    }

    function cerrarModal() {
        if (!elModal) return;
        elModal.classList.add('hidden');
        elModal.classList.remove('flex');
        document.body.style.overflow = '';
        codigoSeleccionado = null;
        itemSeleccionado = null;
        esMenorSeleccionado = false;
        ultimaEvaluacion = null;
        elCodigoInput.value = '';
    }

    function signosCompletos() {
        return [inputPas, inputPad, inputFc, inputFr, inputTemp, inputSpo2]
            .every(el => el && el.value.trim() !== '');
    }

    async function solicitarEvaluacionServidor() {
        const res = await fetch(apiEvaluarUrl, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrfToken(),
                'X-Requested-With': 'XMLHttpRequest',
            },
            body: JSON.stringify({
                codigo_cita: codigoSeleccionado,
                presion_sistolica: inputPas.value,
                presion_diastolica: inputPad.value,
                frecuencia_cardiaca: inputFc.value,
                frecuencia_respiratoria: inputFr.value,
                temperatura: inputTemp.value,
                saturacion_oxigeno: inputSpo2.value,
                peso_kg: inputPeso.value,
                talla_cm: inputTalla.value,
            }),
        });
        return res.json();
    }

    async function irAPaso2() {
        if (!signosCompletos()) {
            Swal.fire({
                icon: 'warning',
                title: 'Constantes incompletas',
                text: 'Completa las 6 constantes vitales obligatorias para continuar a la vista previa.',
                confirmButtonColor: 'var(--primary)',
                customClass: { popup: 'rounded-[24px]' },
            });
            return;
        }
        btnRevisar.disabled = true;
        const origHtml = btnRevisar.innerHTML;
        btnRevisar.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i><span>Evaluando...</span>';
        try {
            const json = await solicitarEvaluacionServidor();
            if (!json.ok) {
                Swal.fire({
                    icon: 'warning',
                    title: 'Revisa los valores',
                    text: json.mensaje || 'Alguno de los signos vitales está fuera del rango clínico permitido.',
                    confirmButtonColor: 'var(--primary)',
                    customClass: { popup: 'rounded-[24px]' },
                });
                return;
            }
            pintarResultadoEvaluacion(json.data);
            setPasoModal(2);
        } catch (err) {
            Swal.fire({
                icon: 'error',
                title: 'Error de conexión',
                text: 'No fue posible evaluar los signos vitales.',
                confirmButtonColor: 'var(--primary)',
                customClass: { popup: 'rounded-[24px]' },
            });
        } finally {
            btnRevisar.disabled = false;
            btnRevisar.innerHTML = origHtml;
        }
    }

    function seleccionarItemObjeto(item) {
        if (!item) return;

        itemSeleccionado = item;
        codigoSeleccionado = item.codigo_cita;
        esMenorSeleccionado = Boolean(item.es_menor_edad);
        soloLecturaModal = item.puede_editar === false;
        elCodigoInput.value = item.codigo_cita;
        elSelFicha.textContent = item.ficha_label;
        elSelPaciente.textContent = item.paciente;
        elSelBadgeEdad.classList.toggle('hidden', !esMenorSeleccionado);
        if (elSelBadgeReadonly) {
            elSelBadgeReadonly.classList.toggle('hidden', !soloLecturaModal);
            elSelBadgeReadonly.textContent = `Solo lectura · ${item.estado_display || ''}`;
        }
        const edadTxt = item.edad != null ? `${item.edad} años` : 'Edad no registrada';
        elSelMeta.textContent = `${item.documento} · ${edadTxt} · ${item.genero}`;
        elSelCitaInfo.textContent = `${item.hora_inicio} · ${item.servicio} · ${item.medico} · ${item.consultorio}`;

        inputPas.value = item.presion_sistolica != null ? item.presion_sistolica : '';
        inputPad.value = item.presion_diastolica != null ? item.presion_diastolica : '';
        inputFc.value = item.frecuencia_cardiaca != null ? item.frecuencia_cardiaca : '';
        inputFr.value = item.frecuencia_respiratoria != null ? item.frecuencia_respiratoria : '';
        inputTemp.value = item.temperatura != null ? item.temperatura : '';
        inputSpo2.value = item.saturacion_oxigeno != null ? item.saturacion_oxigeno : '';
        inputPeso.value = item.peso_kg != null ? item.peso_kg : '';
        inputTalla.value = item.talla_cm != null ? item.talla_cm : '';
        inputObs.value = item.observaciones || '';

        if (detailsAntro) {
            if (item.peso_kg != null || item.talla_cm != null) detailsAntro.setAttribute('open', '');
            else detailsAntro.removeAttribute('open');
        }

        chkUsarManual.checked = Boolean(item.prioridad_manual);
        selectManual.value = item.prioridad_manual ? (item.nivel_prioridad || '') : '';
        inputMotivoManual.value = item.motivo_ajuste_manual || '';

        if (elBloqueManual) elBloqueManual.classList.toggle('hidden', soloLecturaModal);
        [inputPas, inputPad, inputFc, inputFr, inputTemp, inputSpo2, inputPeso, inputTalla, inputObs, chkUsarManual, selectManual, inputMotivoManual].forEach(el => {
            if (el) el.disabled = soloLecturaModal;
        });

        actualizarImcLocal();
        pintarTodosSemaforos();
        aplicarModoManualSegunEdad();

        if (soloLecturaModal && item.tiene_triaje) {
            setPasoModal(2);
            abrirModal();
            pintarResultadoEvaluacion({
                es_menor_edad: item.es_menor_edad,
                puntaje_difuso: item.puntaje_difuso,
                nivel_prioridad: item.nivel_prioridad,
                alerta_diastolica: item.alerta_diastolica,
                activaciones: { urgente: 0, preferente: 0, normal: 0 },
                estado_signos: item.estado_signos || {},
                detalle_alertas: [],
            });
            if (signosCompletos()) {
                solicitarEvaluacionServidor().then(j => {
                    if (j && j.ok && j.data) pintarResultadoEvaluacion(j.data);
                }).catch(() => {});
            }
        } else {
            setPasoModal(1);
            abrirModal();
        }
    }

    function seleccionarCita(codigo) {
        const item = buscarItem(codigo);
        if (item) seleccionarItemObjeto(item);
    }

    // ---- FullCalendar estilo Google Calendar ----
    const fcTitleEl = document.getElementById('triaje-fc-title');
    const fcBtnHoy = document.getElementById('btn-triaje-fc-hoy');
    const fcBtnPrev = document.getElementById('btn-triaje-fc-prev');
    const fcBtnNext = document.getElementById('btn-triaje-fc-next');
    const fcBtnDia = document.getElementById('btn-triaje-fc-dia');
    const fcBtnSemana = document.getElementById('btn-triaje-fc-semana');

    function sincronizarBarraCalendario() {
        if (!calendarInstance) return;
        if (fcTitleEl) fcTitleEl.textContent = calendarInstance.view.title || '';
        const esDia = calendarInstance.view.type === 'timeGridDay';
        if (fcBtnDia) fcBtnDia.classList.toggle('triaje-tab-active', esDia);
        if (fcBtnSemana) fcBtnSemana.classList.toggle('triaje-tab-active', !esDia);
    }

    function inicializarCalendario() {
        const calEl = document.getElementById('triaje-fullcalendar');
        if (!calEl || typeof FullCalendar === 'undefined') return;

        calendarInstance = new FullCalendar.Calendar(calEl, {
            locale: 'es',
            initialView: 'timeGridDay',
            headerToolbar: false,
            slotDuration: '00:15:00',
            slotLabelInterval: '01:00:00',
            slotMinTime: '06:00:00',
            slotMaxTime: '23:59:00',
            scrollTime: '07:30:00',
            slotEventOverlap: false,
            allDaySlot: false,
            height: 620,
            nowIndicator: true,
            dayHeaderFormat: { weekday: 'short', day: 'numeric', month: 'numeric' },
            slotLabelFormat: { hour: '2-digit', minute: '2-digit', hour12: false },
            datesSet: sincronizarBarraCalendario,
            events: `${apiCalendarioUrl}`,
            eventContent: function (arg) {
                const item = arg.event.extendedProps.triaje_item || {};
                const cat = arg.event.extendedProps.categoria || 'PENDIENTE';
                const label = item.tiene_triaje
                    ? `${item.nivel_prioridad_display}${item.puntaje_difuso != null ? ' · z* ' + Number(item.puntaje_difuso).toFixed(0) : ''}`
                    : 'Por evaluar';
                const rango = item.hora_fin ? `${item.hora_inicio}–${item.hora_fin}` : (item.hora_inicio || '');

                const el = document.createElement('div');
                el.className = `triaje-fc-card cat-${cat}`;
                el.innerHTML = `
                    <div class="fc-ev-head">
                        <span class="fc-ev-title">${escapeHtml(item.ficha_label || '')} · ${escapeHtml(item.paciente || '')}</span>
                        <span class="fc-ev-time">${escapeHtml(rango)}</span>
                    </div>
                    <div class="fc-ev-meta">
                        <span>${escapeHtml(label)}${item.alerta_diastolica ? ' · PAD' : ''}</span>
                        ${item.consultorio ? `<span>· ${escapeHtml(item.consultorio)}</span>` : ''}
                    </div>
                `;
                return { domNodes: [el] };
            },
            eventClick: function (arg) {
                const item = arg.event.extendedProps.triaje_item;
                if (item) seleccionarItemObjeto(item);
            },
        });
        calendarInstance.render();
        sincronizarBarraCalendario();
    }

    if (fcBtnHoy) fcBtnHoy.addEventListener('click', () => { if (calendarInstance) calendarInstance.today(); });
    if (fcBtnPrev) fcBtnPrev.addEventListener('click', () => { if (calendarInstance) calendarInstance.prev(); });
    if (fcBtnNext) fcBtnNext.addEventListener('click', () => { if (calendarInstance) calendarInstance.next(); });
    if (fcBtnDia) fcBtnDia.addEventListener('click', () => { if (calendarInstance) calendarInstance.changeView('timeGridDay'); });
    if (fcBtnSemana) fcBtnSemana.addEventListener('click', () => { if (calendarInstance) calendarInstance.changeView('timeGridWeek'); });

    function cambiarModoVista(modo) {
        modoVista = modo;
        const esCal = (modo === 'calendario');
        vistaTarjetas.classList.toggle('hidden', esCal);
        vistaCalendario.classList.toggle('hidden', !esCal);
        btnModoTarjetas.classList.toggle('triaje-tab-active', !esCal);
        btnModoCalendario.classList.toggle('triaje-tab-active', esCal);

        if (esCal) {
            const mainSidebar = document.getElementById('sidebar');
            if (mainSidebar && window.innerWidth >= 1024 && !mainSidebar.classList.contains('collapsed')) {
                mainSidebar.classList.add('collapsed');
            }
            if (!calendarInstance) inicializarCalendario();
            else {
                calendarInstance.refetchEvents();
                setTimeout(() => { calendarInstance.updateSize(); sincronizarBarraCalendario(); }, 80);
            }
        }
    }

    async function refrescarCola() {
        try {
            const res = await fetch(apiColaUrl, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                cache: 'no-store',
            });
            const json = await res.json();
            if (json.ok && json.data) {
                estado = json.data;
                actualizarConteos(estado);
                renderListaCola();
                if (calendarInstance && modoVista === 'calendario') {
                    calendarInstance.refetchEvents();
                }
            }
        } catch (err) {
            // Reintentar en siguiente ciclo
        }
    }

    function actualizarIndicadorWs(modo) {
        if (elWsDot) {
            elWsDot.classList.remove('bg-emerald-500', 'bg-amber-500', 'bg-sky-500', 'animate-pulse');
            if (modo === 'conectado') elWsDot.classList.add('bg-emerald-500', 'animate-pulse');
            else if (modo === 'reconectando') elWsDot.classList.add('bg-amber-500', 'animate-pulse');
            else elWsDot.classList.add('bg-sky-500');
        }
        if (elWsLabel) {
            elWsLabel.textContent = modo === 'conectado' ? 'Tiempo real' : (modo === 'reconectando' ? 'Reconectando...' : 'En vivo');
        }
    }

    function programarPolling(ms) {
        if (pollingTimer) clearInterval(pollingTimer);
        pollingTimer = setInterval(() => {
            if (!document.hidden) refrescarCola();
        }, ms);
    }

    function conectarWebSocket() {
        if (cerrandoPagina || typeof WebSocket === 'undefined') {
            actualizarIndicadorWs('respaldo');
            programarPolling(5000);
            return;
        }
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${proto}//${window.location.host}/ws/clinica/sala-espera/${encodeURIComponent(sedeId)}/`;
        try {
            wsSocket = new WebSocket(wsUrl);
        } catch (err) {
            actualizarIndicadorWs('respaldo');
            programarPolling(5000);
            return;
        }

        wsSocket.onopen = () => {
            actualizarIndicadorWs('conectado');
            programarPolling(30000);
            if (wsPingTimer) clearInterval(wsPingTimer);
            wsPingTimer = setInterval(() => {
                if (wsSocket && wsSocket.readyState === WebSocket.OPEN) {
                    try { wsSocket.send(JSON.stringify({ type: 'ping' })); } catch (e) {}
                }
            }, 25000);
        };

        wsSocket.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                if (msg && msg.type === 'sala_espera_update') refrescarCola();
            } catch (e) {}
        };

        wsSocket.onclose = () => {
            if (wsPingTimer) clearInterval(wsPingTimer);
            if (cerrandoPagina) return;
            actualizarIndicadorWs('reconectando');
            programarPolling(5000);
            clearTimeout(wsReconnectTimer);
            wsReconnectTimer = setTimeout(conectarWebSocket, 3500);
        };
    }

    function cambiarTab(tab) {
        tabActiva = tab;
        const esPend = tab === 'pendientes';
        tabPendBtn.classList.toggle('triaje-tab-active', esPend);
        tabRealBtn.classList.toggle('triaje-tab-active', !esPend);
        renderListaCola();
    }

    // Eventos
    tabPendBtn.addEventListener('click', () => cambiarTab('pendientes'));
    tabRealBtn.addEventListener('click', () => cambiarTab('realizados'));
    btnModoTarjetas.addEventListener('click', () => cambiarModoVista('tarjetas'));
    btnModoCalendario.addEventListener('click', () => cambiarModoVista('calendario'));
    elBuscar.addEventListener('input', renderListaCola);
    btnRefrescar.addEventListener('click', refrescarCola);

    elListaCola.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-seleccionar-cita]');
        if (!btn) return;
        seleccionarCita(btn.getAttribute('data-seleccionar-cita'));
    });

    document.querySelectorAll('[data-close-triaje-modal]').forEach(btn => {
        btn.addEventListener('click', cerrarModal);
    });
    if (elModal) {
        elModal.addEventListener('click', (ev) => {
            if (ev.target === elModal) cerrarModal();
        });
    }
    document.addEventListener('keydown', (ev) => {
        if (ev.key === 'Escape' && elModal && !elModal.classList.contains('hidden')) {
            cerrarModal();
        }
    });

    if (btnRevisar) btnRevisar.addEventListener('click', irAPaso2);
    if (btnVolverP1) btnVolverP1.addEventListener('click', () => setPasoModal(1));

    const mapInputs = [
        ['pas', inputPas],
        ['pad', inputPad],
        ['fc', inputFc],
        ['fr', inputFr],
        ['temperatura', inputTemp],
        ['spo2', inputSpo2],
    ];
    mapInputs.forEach(([campo, el]) => {
        if (el) el.addEventListener('input', () => pintarSemaforoCampo(campo, el));
    });
    [inputPeso, inputTalla].forEach(el => {
        if (el) el.addEventListener('input', actualizarImcLocal);
    });

    chkUsarManual.addEventListener('change', () => {
        if (!esMenorSeleccionado) {
            elCamposManual.classList.toggle('hidden', !chkUsarManual.checked);
        }
    });

    elForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (!codigoSeleccionado || soloLecturaModal) return;

        if (pasoActual === 1) {
            irAPaso2();
            return;
        }

        const url = apiRegistrarBase.replace('__CODIGO__', encodeURIComponent(codigoSeleccionado));
        btnGuardar.disabled = true;
        const origHtml = btnGuardar.innerHTML;
        btnGuardar.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i><span>Guardando...</span>';

        try {
            const res = await fetch(url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: JSON.stringify({
                    presion_sistolica: inputPas.value,
                    presion_diastolica: inputPad.value,
                    frecuencia_cardiaca: inputFc.value,
                    frecuencia_respiratoria: inputFr.value,
                    temperatura: inputTemp.value,
                    saturacion_oxigeno: inputSpo2.value,
                    peso_kg: inputPeso.value,
                    talla_cm: inputTalla.value,
                    usar_prioridad_manual: esMenorSeleccionado || chkUsarManual.checked,
                    nivel_prioridad_manual: selectManual.value,
                    motivo_ajuste_manual: inputMotivoManual.value,
                    observaciones: inputObs.value,
                }),
            });
            const json = await res.json();
            if (!json.ok) {
                Swal.fire({
                    icon: 'error',
                    title: 'No se pudo guardar el triaje',
                    text: json.mensaje || 'Revisa los datos ingresados.',
                    confirmButtonColor: 'var(--primary)',
                    customClass: { popup: 'rounded-[24px]' },
                });
                return;
            }

            estado = json.data;
            actualizarConteos(estado);
            cerrarModal();
            renderListaCola();
            if (calendarInstance && modoVista === 'calendario') {
                calendarInstance.refetchEvents();
            }

            Swal.fire({
                icon: 'success',
                title: 'Triaje Registrado',
                text: json.mensaje,
                timer: 2400,
                showConfirmButton: false,
                customClass: { popup: 'rounded-[24px]' },
            });
        } catch (err) {
            Swal.fire({
                icon: 'error',
                title: 'Error de conexión',
                text: 'No fue posible comunicarse con el servidor.',
                confirmButtonColor: 'var(--primary)',
                customClass: { popup: 'rounded-[24px]' },
            });
        } finally {
            btnGuardar.disabled = false;
            btnGuardar.innerHTML = origHtml;
        }
    });

    window.addEventListener('beforeunload', () => {
        cerrandoPagina = true;
        if (wsSocket) try { wsSocket.close(); } catch (e) {}
    });

    function abrirEditarSiCorresponde() {
        if (editarInicialAplicado || !editarCodigoInicial || !estado) return;
        editarInicialAplicado = true;
        const enRealizados = estado.realizados_hoy.some(i => i.codigo_cita === editarCodigoInicial);
        if (enRealizados) cambiarTab('realizados');
        if (buscarItem(editarCodigoInicial)) {
            seleccionarCita(editarCodigoInicial);
        }
    }

    const initScript = document.getElementById('triaje-initial-data');
    if (initScript) {
        try {
            estado = JSON.parse(initScript.textContent);
            actualizarConteos(estado);
            renderListaCola();
            abrirEditarSiCorresponde();
        } catch (err) {
            refrescarCola();
        }
    } else {
        refrescarCola();
    }

    conectarWebSocket();
})();
