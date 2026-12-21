(function () {
    'use strict';

    const appEl = document.getElementById('consulta-consola-app');
    if (!appEl) return;

    const apiColaBase = appEl.dataset.apiCola || '/consulta/api/cola/';
    const sedeId = appEl.dataset.sedeId || 'all';

    const kpiEspera = document.getElementById('kpi-cons-espera');
    const kpiUrgentes = document.getElementById('kpi-cons-urgentes');
    const kpiAtencion = document.getElementById('kpi-cons-atencion');
    const kpiAtendidas = document.getElementById('kpi-cons-atendidas');

    const badgeTabCola = document.getElementById('badge-tab-cola');
    const badgeTabAtendidas = document.getElementById('badge-tab-atendidas');
    const tabCola = document.getElementById('tab-cons-cola');
    const tabAtendidas = document.getElementById('tab-cons-atendidas');
    const panelCola = document.getElementById('panel-cons-cola');
    const panelAtendidas = document.getElementById('panel-cons-atendidas');

    const seccionEnAtencion = document.getElementById('seccion-en-atencion');
    const listaEnAtencion = document.getElementById('lista-en-atencion');
    const listaEnEspera = document.getElementById('lista-en-espera');
    const listaAtendidas = document.getElementById('lista-atendidas');

    const inputBuscar = document.getElementById('consulta-buscar');
    const selectMedico = document.getElementById('consulta-filtro-medico');
    const btnRefrescar = document.getElementById('btn-refrescar-consulta');
    const wsDot = document.getElementById('consulta-ws-dot');
    const wsLabel = document.getElementById('consulta-ws-label');
    const ultimaAct = document.getElementById('consulta-ultima-act');

    let estado = {
        en_atencion: [],
        en_espera: [],
        atendidas_hoy: [],
        conteos: { en_espera: 0, urgentes: 0, en_atencion: 0, atendidas_hoy: 0 },
    };

    try {
        const initScript = document.getElementById('consulta-initial-data');
        if (initScript && initScript.textContent) {
            estado = JSON.parse(initScript.textContent);
        }
    } catch (err) {
        console.warn('No se pudo parsear estado inicial de consulta:', err);
    }

    function escapeHtml(txt) {
        const div = document.createElement('div');
        div.textContent = txt == null ? '' : String(txt);
        return div.innerHTML;
    }

    function badgePrioridadHtml(item) {
        const prio = item.nivel_prioridad;
        const puntajeTxt = item.puntaje_difuso != null ? ` · z* ${Number(item.puntaje_difuso).toFixed(1)}` : '';
        if (prio === 'URGENTE') {
            return `<span class="consulta-badge-urgente px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase inline-flex items-center gap-1 whitespace-nowrap"><i class="fa-solid fa-triangle-exclamation"></i> Urgente${puntajeTxt}</span>`;
        }
        if (prio === 'PREFERENTE') {
            return `<span class="consulta-badge-preferente px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase inline-flex items-center gap-1 whitespace-nowrap"><i class="fa-solid fa-bell"></i> Preferente${puntajeTxt}</span>`;
        }
        if (prio === 'NORMAL') {
            return `<span class="consulta-badge-normal px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase inline-flex items-center gap-1 whitespace-nowrap"><i class="fa-solid fa-circle-check"></i> Normal${puntajeTxt}</span>`;
        }
        return `<span class="consulta-badge-sin-triaje px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase inline-flex items-center gap-1 whitespace-nowrap"><i class="fa-solid fa-minus"></i> Sin Triaje</span>`;
    }

    function coincideFiltro(item, q) {
        if (!q) return true;
        const texto = [
            item.paciente,
            item.documento,
            item.codigo_cita,
            item.ficha_label,
            item.servicio,
            item.medico,
            item.consultorio,
        ].join(' ').toLowerCase();
        return texto.includes(q);
    }

    function renderCardCola(item, esEnAtencion) {
        const alertaPad = item.alerta_diastolica
            ? `<span class="consulta-badge-pad px-2 py-0.5 rounded-full text-[10px] font-black inline-flex items-center gap-1"><i class="fa-solid fa-heart-circle-exclamation"></i> PAD</span>`
            : '';
        const borradorBadge = item.tiene_borrador
            ? `<span class="consulta-badge-atencion px-2 py-0.5 rounded-full text-[10px] font-bold inline-flex items-center gap-1"><i class="fa-solid fa-pen-to-square"></i> Borrador</span>`
            : '';
        const vitals = item.tiene_triaje
            ? `<span class="text-[11px] font-semibold text-subtitle-custom consulta-num-tabular">PA ${escapeHtml(item.presion)} · SpO2 ${escapeHtml(item.spo2)}% · ${escapeHtml(item.temperatura)}°C</span>`
            : `<span class="text-[11px] text-muted-custom">Sin constantes de triaje registradas</span>`;
        const btnLabel = esEnAtencion ? 'Continuar Atención' : 'Atender Paciente';
        const btnIcon = esEnAtencion ? 'fa-stethoscope' : 'fa-user-doctor';

        return `
            <div class="consulta-cola-card p-4 sm:p-5 rounded-2xl bg-card border border-card shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div class="flex items-start gap-3.5 min-w-0 flex-1">
                    <div class="w-12 h-12 rounded-2xl bg-primary-rgba text-primary font-black text-base flex items-center justify-center shrink-0 consulta-num-tabular border border-primary/20">
                        ${escapeHtml(item.ficha_label)}
                    </div>
                    <div class="min-w-0 flex-1 space-y-1">
                        <div class="flex flex-wrap items-center gap-2">
                            <span class="text-sm sm:text-base font-black text-title-custom truncate">${escapeHtml(item.paciente)}</span>
                            ${badgePrioridadHtml(item)}
                            ${alertaPad}
                            ${borradorBadge}
                        </div>
                        <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-custom font-medium">
                            <span><i class="fa-regular fa-id-card text-primary mr-1"></i>${escapeHtml(item.documento)}</span>
                            ${item.edad != null ? `<span><i class="fa-solid fa-cake-candles text-primary mr-1"></i>${escapeHtml(item.edad)} años</span>` : ''}
                            <span><i class="fa-solid fa-stethoscope text-primary mr-1"></i>${escapeHtml(item.servicio)}</span>
                            <span><i class="fa-solid fa-door-open text-primary mr-1"></i>${escapeHtml(item.consultorio)}${item.piso ? ' (' + escapeHtml(item.piso) + ')' : ''}</span>
                            <span><i class="fa-regular fa-clock text-primary mr-1"></i>Turno ${escapeHtml(item.hora_inicio)}</span>
                            <span><i class="fa-solid fa-user-md text-primary mr-1"></i>${escapeHtml(item.medico)}</span>
                        </div>
                        <div class="pt-0.5">${vitals}</div>
                    </div>
                </div>
                <div class="flex items-center gap-2 shrink-0 justify-end">
                    <a href="${escapeHtml(item.url_atender)}" class="btn btn-primary px-4 py-2.5 rounded-xl text-xs font-black uppercase tracking-wider inline-flex items-center gap-2 shadow-sm no-underline whitespace-nowrap">
                        <i class="fa-solid ${btnIcon}"></i>
                        <span>${btnLabel}</span>
                    </a>
                </div>
            </div>
        `;
    }

    function renderCardAtendida(item) {
        const pdfBtn = item.url_receta_pdf
            ? `<a href="${escapeHtml(item.url_receta_pdf)}" target="_blank" class="btn btn-sm btn-outline-primary px-3 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 no-underline whitespace-nowrap">
                   <i class="fa-solid fa-file-pdf"></i>
                   <span>Receta PDF</span>
               </a>`
            : '';

        return `
            <div class="consulta-cola-card p-4 rounded-2xl bg-card border border-card shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div class="flex items-start gap-3.5 min-w-0 flex-1">
                    <div class="w-11 h-11 rounded-2xl consulta-badge-normal font-black text-sm flex items-center justify-center shrink-0 consulta-num-tabular">
                        ${escapeHtml(item.ficha_label)}
                    </div>
                    <div class="min-w-0 flex-1 space-y-1">
                        <div class="flex flex-wrap items-center gap-2">
                            <span class="text-sm font-black text-title-custom">${escapeHtml(item.paciente)}</span>
                            <span class="consulta-badge-normal px-2 py-0.5 rounded-full text-[10px] font-black uppercase">Atendida · ${escapeHtml(item.hora_atencion || item.hora_inicio)}</span>
                            ${item.codigo_receta ? `<span class="text-[10px] font-mono text-primary font-bold">${escapeHtml(item.codigo_receta)}</span>` : ''}
                        </div>
                        <p class="text-xs text-subtitle-custom m-0 break-words">
                            <strong>Dx:</strong> ${escapeHtml(item.diagnostico_resumen || 'Sin diagnóstico registrado')}
                        </p>
                        <div class="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[11px] text-muted-custom">
                            <span>${escapeHtml(item.servicio)}</span>
                            <span>${escapeHtml(item.medico)}</span>
                            <span>${escapeHtml(item.codigo_cita)}</span>
                        </div>
                    </div>
                </div>
                <div class="flex flex-wrap items-center gap-2 shrink-0 justify-end">
                    ${pdfBtn}
                    <a href="${escapeHtml(item.url_atender)}" class="btn btn-sm btn-outline-secondary px-3 py-2 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 no-underline whitespace-nowrap">
                        <i class="fa-solid fa-eye"></i>
                        <span>Ver Nota</span>
                    </a>
                </div>
            </div>
        `;
    }

    function render() {
        const q = (inputBuscar ? inputBuscar.value : '').trim().toLowerCase();
        const conteos = estado.conteos || {};

        if (kpiEspera) kpiEspera.textContent = conteos.en_espera ?? estado.en_espera.length;
        if (kpiUrgentes) kpiUrgentes.textContent = conteos.urgentes ?? 0;
        if (kpiAtencion) kpiAtencion.textContent = conteos.en_atencion ?? estado.en_atencion.length;
        if (kpiAtendidas) kpiAtendidas.textContent = conteos.atendidas_hoy ?? estado.atendidas_hoy.length;
        if (badgeTabCola) badgeTabCola.textContent = (estado.en_atencion.length + estado.en_espera.length);
        if (badgeTabAtendidas) badgeTabAtendidas.textContent = estado.atendidas_hoy.length;
        if (ultimaAct && estado.hora_servidor) ultimaAct.textContent = estado.hora_servidor;

        const enAtencionFiltrado = (estado.en_atencion || []).filter((i) => coincideFiltro(i, q));
        const enEsperaFiltrado = (estado.en_espera || []).filter((i) => coincideFiltro(i, q));
        const atendidasFiltrado = (estado.atendidas_hoy || []).filter((i) => coincideFiltro(i, q));

        if (seccionEnAtencion && listaEnAtencion) {
            if (enAtencionFiltrado.length > 0) {
                seccionEnAtencion.classList.remove('hidden');
                listaEnAtencion.innerHTML = enAtencionFiltrado.map((i) => renderCardCola(i, true)).join('');
            } else {
                seccionEnAtencion.classList.add('hidden');
                listaEnAtencion.innerHTML = '';
            }
        }

        if (listaEnEspera) {
            if (enEsperaFiltrado.length > 0) {
                listaEnEspera.innerHTML = enEsperaFiltrado.map((i) => renderCardCola(i, false)).join('');
            } else {
                listaEnEspera.innerHTML = `
                    <div class="p-8 rounded-2xl border border-dashed border-card text-center space-y-2 bg-main/40">
                        <div class="w-12 h-12 mx-auto rounded-2xl bg-primary-rgba text-primary flex items-center justify-center text-xl">
                            <i class="fa-solid fa-stethoscope"></i>
                        </div>
                        <p class="text-sm font-black text-title-custom m-0">No hay pacientes en cola de espera</p>
                        <p class="text-xs text-muted-custom m-0">Cuando Enfermería complete el triaje, los pacientes aparecerán aquí ordenados automáticamente por prioridad.</p>
                    </div>
                `;
            }
        }

        if (listaAtendidas) {
            if (atendidasFiltrado.length > 0) {
                listaAtendidas.innerHTML = atendidasFiltrado.map(renderCardAtendida).join('');
            } else {
                listaAtendidas.innerHTML = `
                    <div class="p-8 rounded-2xl border border-dashed border-card text-center space-y-2 bg-main/40">
                        <div class="w-12 h-12 mx-auto rounded-2xl bg-primary-rgba text-primary flex items-center justify-center text-xl">
                            <i class="fa-solid fa-clipboard-check"></i>
                        </div>
                        <p class="text-sm font-black text-title-custom m-0">Aún no hay consultas finalizadas hoy</p>
                        <p class="text-xs text-muted-custom m-0">Aquí verá el resumen de atenciones cerradas junto con el acceso directo a la receta digital PDF.</p>
                    </div>
                `;
            }
        }
    }

    function cambiarTab(tab) {
        const esCola = tab === 'cola';
        if (panelCola) panelCola.classList.toggle('hidden', !esCola);
        if (panelAtendidas) panelAtendidas.classList.toggle('hidden', esCola);

        if (tabCola) {
            tabCola.classList.toggle('bg-primary', esCola);
            tabCola.classList.toggle('text-white', esCola);
            tabCola.classList.toggle('border-primary', esCola);
            tabCola.classList.toggle('border-card', !esCola);
            tabCola.classList.toggle('text-subtitle-custom', !esCola);
        }
        if (tabAtendidas) {
            tabAtendidas.classList.toggle('bg-primary', !esCola);
            tabAtendidas.classList.toggle('text-white', !esCola);
            tabAtendidas.classList.toggle('border-primary', !esCola);
            tabAtendidas.classList.toggle('border-card', esCola);
            tabAtendidas.classList.toggle('text-subtitle-custom', esCola);
        }
    }

    async function cargarCola() {
        const params = new URLSearchParams();
        if (selectMedico && selectMedico.value) {
            params.set('medico_id', selectMedico.value);
        }
        const url = params.toString() ? `${apiColaBase}?${params.toString()}` : apiColaBase;
        try {
            const resp = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
            if (!resp.ok) return;
            const json = await resp.json();
            if (json && json.ok && json.data) {
                estado = json.data;
                render();
            }
        } catch (err) {
            console.warn('Error al actualizar cola de consulta:', err);
        }
    }

    function conectarWebSocket() {
        if (!('WebSocket' in window)) return;
        const protocolo = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocolo}//${window.location.host}/ws/clinica/sala-espera/${sedeId}/`;
        let ws;
        try {
            ws = new WebSocket(wsUrl);
        } catch (e) {
            return;
        }

        ws.addEventListener('open', () => {
            if (wsDot) {
                wsDot.classList.remove('bg-amber-500', 'bg-rose-500');
                wsDot.classList.add('bg-emerald-500');
            }
            if (wsLabel) wsLabel.textContent = 'En vivo';
        });

        ws.addEventListener('message', () => {
            cargarCola();
        });

        ws.addEventListener('close', () => {
            if (wsDot) {
                wsDot.classList.remove('bg-emerald-500');
                wsDot.classList.add('bg-amber-500');
            }
            if (wsLabel) wsLabel.textContent = 'Reconectando...';
            setTimeout(conectarWebSocket, 5000);
        });

        ws.addEventListener('error', () => {
            if (wsDot) {
                wsDot.classList.remove('bg-emerald-500');
                wsDot.classList.add('bg-rose-500');
            }
            if (wsLabel) wsLabel.textContent = 'Sin tiempo real';
        });
    }

    if (tabCola) tabCola.addEventListener('click', () => cambiarTab('cola'));
    if (tabAtendidas) tabAtendidas.addEventListener('click', () => cambiarTab('atendidas'));
    if (inputBuscar) inputBuscar.addEventListener('input', render);
    if (selectMedico) selectMedico.addEventListener('change', cargarCola);
    if (btnRefrescar) btnRefrescar.addEventListener('click', cargarCola);

    render();
    conectarWebSocket();
})();
