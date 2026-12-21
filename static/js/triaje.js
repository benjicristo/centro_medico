(function () {
    'use strict';

    const root = document.getElementById('triaje-app');
    if (!root) return;

    const apiColaUrl = root.dataset.apiCola;
    const apiEvaluarUrl = root.dataset.apiEvaluar;
    const apiRegistrarBase = root.dataset.apiRegistrarBase;
    const sedeId = root.dataset.sedeId || 'all';

    let estado = null;
    let tabActiva = 'pendientes';
    let codigoSeleccionado = null;
    let esMenorSeleccionado = false;
    let evalTimer = null;
    let wsSocket = null;
    let wsReconnectTimer = null;
    let wsPingTimer = null;
    let pollingTimer = null;
    let cerrandoPagina = false;

    const elPendientes = document.getElementById('kpi-triaje-pendientes');
    const elUrgentes = document.getElementById('kpi-triaje-urgentes');
    const elPreferentes = document.getElementById('kpi-triaje-preferentes');
    const elNormales = document.getElementById('kpi-triaje-normales');
    const elBadgePend = document.getElementById('badge-tab-pendientes');
    const elBadgeReal = document.getElementById('badge-tab-realizados');
    const elUltimaAct = document.getElementById('triaje-ultima-act');
    const elWsDot = document.getElementById('triaje-ws-dot');
    const elWsLabel = document.getElementById('triaje-ws-label');
    const elListaCola = document.getElementById('triaje-lista-cola');
    const elBuscar = document.getElementById('triaje-buscar');

    const tabPendBtn = document.getElementById('tab-pendientes');
    const tabRealBtn = document.getElementById('tab-realizados');
    const btnRefrescar = document.getElementById('btn-refrescar-triaje');
    const btnLimpiar = document.getElementById('btn-limpiar-seleccion');

    const elSinSeleccion = document.getElementById('triaje-sin-seleccion');
    const elForm = document.getElementById('triaje-form');
    const elCodigoInput = document.getElementById('triaje-codigo-cita');
    const elSelFicha = document.getElementById('sel-ficha');
    const elSelPaciente = document.getElementById('sel-paciente');
    const elSelBadgeEdad = document.getElementById('sel-badge-edad');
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
    const elImcValor = document.getElementById('triaje-imc-valor');
    const inputObs = document.getElementById('input-observaciones');

    const elResBadge = document.getElementById('res-badge-prioridad');
    const elResDetalle = document.getElementById('res-detalle-motor');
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

    const elToggleManualLabel = document.getElementById('toggle-manual-label');
    const chkUsarManual = document.getElementById('chk-usar-manual');
    const elAvisoMenor = document.getElementById('aviso-menor-edad');
    const elCamposManual = document.getElementById('campos-manual');
    const selectManual = document.getElementById('select-prioridad-manual');
    const inputMotivoManual = document.getElementById('input-motivo-manual');
    const reqMotivoManual = document.getElementById('req-motivo-manual');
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

    function actualizarKpis(data) {
        if (elPendientes) elPendientes.textContent = data.conteos.en_triaje;
        if (elUrgentes) elUrgentes.textContent = data.conteos.urgentes;
        if (elPreferentes) elPreferentes.textContent = data.conteos.preferentes;
        if (elNormales) elNormales.textContent = data.conteos.normales;
        if (elBadgePend) elBadgePend.textContent = data.conteos.en_triaje;
        if (elBadgeReal) elBadgeReal.textContent = data.conteos.realizados_hoy;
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
                <div class="p-6 rounded-2xl border border-dashed border-card bg-slate-500/5 text-center space-y-1">
                    <i class="fa-solid ${tabActiva === 'pendientes' ? 'fa-mug-hot' : 'fa-clipboard-list'} text-xl text-muted-custom"></i>
                    <p class="text-xs font-bold text-title-custom m-0">
                        ${tabActiva === 'pendientes' ? 'No hay pacientes esperando triaje' : 'Aún no hay triajes registrados hoy'}
                    </p>
                    <p class="text-[11px] text-muted-custom m-0">
                        ${tabActiva === 'pendientes' ? 'Cuando recepción confirme una llegada aparecerá aquí en tiempo real.' : 'Los triajes guardados en la jornada se mostrarán en esta pestaña.'}
                    </p>
                </div>
            `;
            return;
        }

        elListaCola.innerHTML = filtrados.map(item => {
            const seleccionado = item.codigo_cita === codigoSeleccionado ? 'seleccionado' : '';
            const badgeEdad = item.es_menor_edad
                ? '<span class="px-2 py-0.5 rounded-full text-[9px] font-black uppercase triaje-prio-manual">Menor &lt;18</span>'
                : '';
            const badgePrio = item.tiene_triaje
                ? `<span class="px-2 py-0.5 rounded-full text-[9px] font-black uppercase ${claseBadgePrioridad(item.nivel_prioridad)}">${escapeHtml(item.nivel_prioridad_display)}${item.puntaje_difuso != null ? ' · z* ' + Number(item.puntaje_difuso).toFixed(1) : ''}</span>`
                : `<span class="px-2 py-0.5 rounded-full text-[9px] font-black uppercase bg-primary-rgba text-primary border border-primary/20">En Triaje</span>`;
            const badgePad = item.alerta_diastolica
                ? '<span class="px-1.5 py-0.5 rounded-full text-[9px] font-black uppercase triaje-alerta-pad">PAD</span>'
                : '';
            return `
                <button type="button" data-seleccionar-cita="${escapeHtml(item.codigo_cita)}"
                        class="triaje-cola-item ${seleccionado} w-full text-left p-3 rounded-2xl bg-card border border-card flex items-start gap-3">
                    <div class="w-12 h-11 rounded-xl bg-primary-rgba text-primary border border-primary/20 font-black text-base flex items-center justify-center triaje-num-tabular shrink-0">
                        ${escapeHtml(item.ficha_label)}
                    </div>
                    <div class="min-w-0 flex-1 space-y-1">
                        <div class="flex items-center gap-1.5 flex-wrap">
                            <span class="text-xs font-black text-title-custom truncate">${escapeHtml(item.paciente)}</span>
                            ${badgeEdad}
                        </div>
                        <div class="flex items-center gap-1.5 flex-wrap">
                            ${badgePrio}
                            ${badgePad}
                        </div>
                        <p class="text-[10px] font-semibold text-muted-custom m-0 truncate">
                            <i class="fa-regular fa-id-card mr-1"></i>${escapeHtml(item.documento)} · ${escapeHtml(item.hora_inicio)} · ${escapeHtml(item.servicio)}
                        </p>
                    </div>
                </button>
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

    function resetearPanelResultado() {
        elResBadge.className = 'px-3 py-1 rounded-full text-[11px] font-black uppercase bg-slate-500/10 text-muted-custom border border-card';
        elResBadge.textContent = esMenorSeleccionado ? 'Manual (< 18 años)' : 'Esperando datos';
        elResDetalle.classList.add('hidden');
        elResPad.classList.add('hidden');
        elResAlertas.classList.add('hidden');
        elResAlertas.innerHTML = '';
        elResPlaceholder.classList.remove('hidden');
        elResPlaceholder.textContent = esMenorSeleccionado
            ? 'Paciente menor de 18 años: el motor difuso adulto no aplica. Selecciona la prioridad manualmente.'
            : 'Completa las 6 constantes vitales para calcular automáticamente el nivel de prioridad clínica.';
    }

    function aplicarModoManualSegunEdad() {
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

    function seleccionarCita(codigo) {
        const item = buscarItem(codigo);
        if (!item) return;

        codigoSeleccionado = item.codigo_cita;
        esMenorSeleccionado = Boolean(item.es_menor_edad);
        elCodigoInput.value = item.codigo_cita;
        elSelFicha.textContent = item.ficha_label;
        elSelPaciente.textContent = item.paciente;
        elSelBadgeEdad.classList.toggle('hidden', !esMenorSeleccionado);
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

        chkUsarManual.checked = Boolean(item.prioridad_manual);
        selectManual.value = item.prioridad_manual ? (item.nivel_prioridad || '') : '';
        inputMotivoManual.value = item.motivo_ajuste_manual || '';

        actualizarImcLocal();
        aplicarModoManualSegunEdad();
        resetearPanelResultado();

        elSinSeleccion.classList.add('hidden');
        elForm.classList.remove('hidden');
        renderListaCola();

        if (signosCompletos()) {
            evaluarEnVivo();
        }
    }

    function limpiarSeleccion() {
        codigoSeleccionado = null;
        esMenorSeleccionado = false;
        elCodigoInput.value = '';
        elForm.classList.add('hidden');
        elSinSeleccion.classList.remove('hidden');
        renderListaCola();
    }

    function signosCompletos() {
        return [inputPas, inputPad, inputFc, inputFr, inputTemp, inputSpo2]
            .every(el => el && el.value.trim() !== '');
    }

    async function evaluarEnVivo() {
        if (!codigoSeleccionado || !signosCompletos()) {
            resetearPanelResultado();
            return;
        }
        try {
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
            const json = await res.json();
            if (!json.ok) {
                elResBadge.className = 'px-3 py-1 rounded-full text-[11px] font-black uppercase triaje-alerta-pad';
                elResBadge.textContent = 'Revisar rangos';
                elResDetalle.classList.add('hidden');
                elResAlertas.classList.add('hidden');
                elResPlaceholder.classList.remove('hidden');
                elResPlaceholder.textContent = json.mensaje || 'Valores fuera de rango.';
                return;
            }

            const d = json.data;
            if (d.imc != null) {
                elImcValor.textContent = Number(d.imc).toFixed(1) + ' kg/m²';
            }

            if (d.es_menor_edad) {
                esMenorSeleccionado = true;
                aplicarModoManualSegunEdad();
                resetearPanelResultado();
                return;
            }

            elResPlaceholder.classList.add('hidden');
            elResDetalle.classList.remove('hidden');
            elResBadge.className = `px-3 py-1 rounded-full text-[11px] font-black uppercase ${claseBadgePrioridad(d.nivel_prioridad)}`;
            elResBadge.textContent = d.nivel_prioridad;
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
        } catch (err) {
            // Silencioso durante digitación rápida
        }
    }

    function programarEvaluacion() {
        actualizarImcLocal();
        clearTimeout(evalTimer);
        evalTimer = setTimeout(evaluarEnVivo, 180);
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
                actualizarKpis(estado);
                renderListaCola();
            }
        } catch (err) {
            // Reintentar en siguiente ciclo
        }
    }

    function actualizarIndicadorWs(modo) {
        if (elWsDot) {
            elWsDot.classList.remove('bg-emerald-500', 'bg-amber-500', 'bg-sky-500', 'animate-pulse');
            if (modo === 'conectado') {
                elWsDot.classList.add('bg-emerald-500', 'animate-pulse');
            } else if (modo === 'reconectando') {
                elWsDot.classList.add('bg-amber-500', 'animate-pulse');
            } else {
                elWsDot.classList.add('bg-sky-500');
            }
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
                if (msg && msg.type === 'sala_espera_update') {
                    refrescarCola();
                }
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

    // Eventos
    tabPendBtn.addEventListener('click', () => {
        tabActiva = 'pendientes';
        tabPendBtn.className = 'px-3.5 py-2 rounded-xl text-xs font-bold border bg-primary text-white border-primary flex items-center gap-1.5 cursor-pointer';
        tabRealBtn.className = 'px-3.5 py-2 rounded-xl text-xs font-bold border border-card bg-slate-500/5 text-subtitle-custom flex items-center gap-1.5 cursor-pointer';
        renderListaCola();
    });

    tabRealBtn.addEventListener('click', () => {
        tabActiva = 'realizados';
        tabRealBtn.className = 'px-3.5 py-2 rounded-xl text-xs font-bold border bg-primary text-white border-primary flex items-center gap-1.5 cursor-pointer';
        tabPendBtn.className = 'px-3.5 py-2 rounded-xl text-xs font-bold border border-card bg-slate-500/5 text-subtitle-custom flex items-center gap-1.5 cursor-pointer';
        renderListaCola();
    });

    elBuscar.addEventListener('input', renderListaCola);
    btnRefrescar.addEventListener('click', refrescarCola);
    btnLimpiar.addEventListener('click', limpiarSeleccion);

    elListaCola.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-seleccionar-cita]');
        if (!btn) return;
        seleccionarCita(btn.getAttribute('data-seleccionar-cita'));
    });

    [inputPas, inputPad, inputFc, inputFr, inputTemp, inputSpo2, inputPeso, inputTalla].forEach(el => {
        if (el) el.addEventListener('input', programarEvaluacion);
    });

    chkUsarManual.addEventListener('change', () => {
        if (!esMenorSeleccionado) {
            elCamposManual.classList.toggle('hidden', !chkUsarManual.checked);
        }
    });

    elForm.addEventListener('submit', async (ev) => {
        ev.preventDefault();
        if (!codigoSeleccionado) return;

        if (!signosCompletos()) {
            Swal.fire({
                icon: 'warning',
                title: 'Constantes incompletas',
                text: 'Completa las 6 constantes vitales obligatorias antes de guardar.',
                confirmButtonColor: 'var(--primary)',
                customClass: { popup: 'rounded-[24px]' },
            });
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
            actualizarKpis(estado);
            limpiarSeleccion();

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

    // Inicialización con datos del servidor
    const initScript = document.getElementById('triaje-initial-data');
    if (initScript) {
        try {
            estado = JSON.parse(initScript.textContent);
            actualizarKpis(estado);
            renderListaCola();
        } catch (err) {
            refrescarCola();
        }
    } else {
        refrescarCola();
    }

    conectarWebSocket();
})();
