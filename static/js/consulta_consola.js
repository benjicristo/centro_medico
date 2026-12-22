(function () {
    'use strict';

    const appEl = document.getElementById('consulta-consola-app');
    if (!appEl) return;

    // Auto-colapsar sidebar principal en tablet/desktop (>= 1024px) para máxima amplitud del calendario
    const mainSidebar = document.getElementById('sidebar');
    if (mainSidebar && window.innerWidth >= 1024 && !mainSidebar.classList.contains('collapsed')) {
        mainSidebar.classList.add('collapsed');
    }

    const apiColaBase = appEl.dataset.apiCola || '/consulta/api/cola/';
    const apiCalendarioBase = appEl.dataset.apiCalendario || '/consulta/api/calendario/';
    const sedeId = appEl.dataset.sedeId || 'all';

    const chipBtnAtencion = document.getElementById('chip-btn-en-atencion');
    const chipEspera = document.getElementById('chip-cons-espera');
    const chipUrgentes = document.getElementById('chip-cons-urgentes');
    const chipAtencion = document.getElementById('chip-cons-atencion');
    const chipAtendidas = document.getElementById('chip-cons-atendidas');

    const selectMedico = document.getElementById('consulta-filtro-medico');
    const btnRefrescar = document.getElementById('btn-refrescar-consulta');
    const wsDot = document.getElementById('consulta-ws-dot');
    const wsLabel = document.getElementById('consulta-ws-label');
    const ultimaAct = document.getElementById('consulta-ultima-act');

    const fcTitleEl = document.getElementById('cons-fc-title');
    const fcBtnHoy = document.getElementById('btn-cons-fc-hoy');
    const fcBtnPrev = document.getElementById('btn-cons-fc-prev');
    const fcBtnNext = document.getElementById('btn-cons-fc-next');
    const fcBtnDia = document.getElementById('btn-cons-fc-dia');
    const fcBtnSemana = document.getElementById('btn-cons-fc-semana');
    const fcBtnMes = document.getElementById('btn-cons-fc-mes');
    const fcBtnAnio = document.getElementById('btn-cons-fc-anio');

    const modalPrev = document.getElementById('modal-preview-consulta');
    const modalPrevTitulo = document.getElementById('modal-prev-cons-titulo');
    const modalPrevSub = document.getElementById('modal-prev-cons-subtitulo');
    const modalPrevBody = document.getElementById('modal-prev-cons-body');
    const modalPrevPdf = document.getElementById('modal-prev-cons-pdf');
    const modalPrevAtender = document.getElementById('modal-prev-cons-atender');

    let calendarInstance = null;
    let estado = {
        en_atencion: [],
        en_espera: [],
        atendidas_hoy: [],
        conteos: { en_espera: 0, urgentes: 0, en_atencion: 0, atendidas_hoy: 0 },
    };

    try {
        const initScript = document.getElementById('consulta-initial-data');
        if (initScript && initScript.textContent) estado = JSON.parse(initScript.textContent);
    } catch (err) {
        console.warn('No se pudo parsear estado inicial de consulta:', err);
    }

    function escapeHtml(txt) {
        const div = document.createElement('div');
        div.textContent = txt == null ? '' : String(txt);
        return div.innerHTML;
    }

    function actualizarChips() {
        const conteos = estado.conteos || {};
        if (chipEspera) chipEspera.textContent = conteos.en_espera ?? estado.en_espera.length;
        if (chipUrgentes) chipUrgentes.textContent = conteos.urgentes ?? 0;
        if (chipAtencion) chipAtencion.textContent = conteos.en_atencion ?? estado.en_atencion.length;
        if (chipAtendidas) chipAtendidas.textContent = conteos.atendidas_hoy ?? estado.atendidas_hoy.length;
        if (ultimaAct && estado.hora_servidor) ultimaAct.textContent = estado.hora_servidor;
    }

    function badgePrioridadHtml(item) {
        const prio = item.nivel_prioridad;
        const puntajeTxt = item.puntaje_difuso != null ? ` · <span class="normal-case">z*</span> ${Number(item.puntaje_difuso).toFixed(1)}` : '';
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

    function cardSigno(label, val, st) {
        const color = (st && st.color) || 'vacio';
        return `
            <div class="p-2.5 rounded-xl border border-card bg-main space-y-0.5">
                <div class="flex items-center justify-between gap-1">
                    <span class="text-[10px] font-bold uppercase text-muted-custom">${label}</span>
                    <span class="signo-dot signo-dot-${escapeHtml(color)}"></span>
                </div>
                <strong class="text-xs text-title-custom consulta-num-tabular block">${escapeHtml(val)}</strong>
            </div>
        `;
    }

    function abrirModalPreview(item) {
        if (!modalPrev || !modalPrevBody) return;
        modalPrevTitulo.textContent = `${item.ficha_label} · ${item.paciente}`;
        modalPrevSub.textContent = `${item.fecha_iso || ''} ${item.hora_inicio || ''} · ${item.servicio || ''} · ${item.consultorio || ''}`;

        const st = item.estado_signos || {};
        const partesPa = (item.presion || '/').split('/');
        const avisoBorrador = item.tiene_borrador
            ? `<div class="p-3 rounded-xl consulta-badge-borrador text-xs font-bold flex items-center gap-2"><i class="fa-solid fa-triangle-exclamation"></i> Esta consulta tiene un borrador sin finalizar. Puedes retomarla ahora.</div>`
            : '';
        const triajeHtml = item.tiene_triaje
            ? `<div class="grid grid-cols-2 sm:grid-cols-3 gap-2">
                ${cardSigno('PAS', `${partesPa[0]} mmHg`, st.pas)}
                ${cardSigno('PAD', `${partesPa[1]} mmHg`, st.pad)}
                ${cardSigno('FC', `${item.frecuencia_cardiaca ?? '—'} lpm`, st.fc)}
                ${cardSigno('FR', `${item.frecuencia_respiratoria ?? '—'} rpm`, st.fr)}
                ${cardSigno('Temp.', `${item.temperatura ?? '—'} °C`, st.temperatura)}
                ${cardSigno('SpO2', `${item.spo2 ?? '—'} %`, st.spo2)}
            </div>`
            : `<p class="text-xs text-muted-custom m-0">Sin registro de triaje previo.</p>`;

        modalPrevBody.innerHTML = `
            <div class="space-y-3.5 text-xs">
                ${avisoBorrador}
                <div class="flex flex-wrap items-center gap-2">
                    ${badgePrioridadHtml(item)}
                    ${item.alerta_diastolica ? '<span class="consulta-badge-pad px-2 py-0.5 rounded-full text-[10px] font-black uppercase">Alerta PAD</span>' : ''}
                    <span class="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border border-card bg-main text-subtitle-custom">${escapeHtml(item.estado_display)}</span>
                </div>
                <div class="text-subtitle-custom space-y-0.5">
                    <p class="m-0"><strong class="text-title-custom">Documento:</strong> ${escapeHtml(item.documento)}${item.edad != null ? ' · ' + escapeHtml(item.edad) + ' años' : ''}</p>
                    <p class="m-0"><strong class="text-title-custom">Médico:</strong> ${escapeHtml(item.medico)}</p>
                    ${item.motivo_consulta ? `<p class="m-0"><strong class="text-title-custom">Motivo referido:</strong> ${escapeHtml(item.motivo_consulta)}</p>` : ''}
                </div>
                <div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block mb-1.5">Signos Vitales de Triaje</span>
                    ${triajeHtml}
                </div>
                ${item.diagnostico_resumen ? `<div class="p-3 rounded-xl border border-card bg-main"><span class="text-[10px] font-black uppercase text-muted-custom block">Diagnóstico</span><p class="text-title-custom font-bold m-0 mt-0.5">${escapeHtml(item.diagnostico_resumen)}</p></div>` : ''}
            </div>
        `;

        if (modalPrevPdf) {
            if (item.url_receta_pdf) {
                modalPrevPdf.href = item.url_receta_pdf;
                modalPrevPdf.classList.remove('hidden');
            } else {
                modalPrevPdf.classList.add('hidden');
            }
        }
        if (modalPrevAtender) {
            modalPrevAtender.href = item.url_atender;
            const spanTxt = modalPrevAtender.querySelector('span');
            if (item.estado === 'ATENDIDA') spanTxt.textContent = 'Ver Ficha';
            else if (item.tiene_borrador) spanTxt.textContent = 'Retomar Borrador';
            else if (item.estado === 'EN_ATENCION') spanTxt.textContent = 'Continuar Consulta';
            else spanTxt.textContent = 'Atender Paciente';
        }

        modalPrev.classList.remove('hidden');
        modalPrev.classList.add('flex');
    }

    function cerrarModalPreview() {
        if (!modalPrev) return;
        modalPrev.classList.add('hidden');
        modalPrev.classList.remove('flex');
    }

    function sincronizarBarraCalendario() {
        if (!calendarInstance) return;
        if (fcTitleEl) fcTitleEl.textContent = calendarInstance.view.title || '';
        const t = calendarInstance.view.type;
        if (fcBtnDia) fcBtnDia.classList.toggle('consulta-tab-active', t === 'timeGridDay');
        if (fcBtnSemana) fcBtnSemana.classList.toggle('consulta-tab-active', t === 'timeGridWeek');
        if (fcBtnMes) fcBtnMes.classList.toggle('consulta-tab-active', t === 'dayGridMonth');
        if (fcBtnAnio) fcBtnAnio.classList.toggle('consulta-tab-active', t === 'multiMonthYear');
    }

    function inicializarCalendario() {
        const calEl = document.getElementById('consulta-fullcalendar');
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
            dayMaxEvents: 3,
            height: 620,
            nowIndicator: true,
            dayHeaderFormat: { weekday: 'short', day: 'numeric', month: 'numeric' },
            slotLabelFormat: { hour: '2-digit', minute: '2-digit', hour12: false },
            datesSet: sincronizarBarraCalendario,
            events: function (info, successCallback, failureCallback) {
                const params = new URLSearchParams({
                    start: info.startStr,
                    end: info.endStr,
                });
                if (selectMedico && selectMedico.value) params.set('medico_id', selectMedico.value);
                fetch(`${apiCalendarioBase}?${params.toString()}`, { headers: { 'X-Requested-With': 'XMLHttpRequest' }, cache: 'no-store' })
                    .then(r => r.json())
                    .then(successCallback)
                    .catch(failureCallback);
            },
            eventContent: function (arg) {
                const item = arg.event.extendedProps.consulta_item || {};
                const cat = arg.event.extendedProps.categoria || 'NORMAL';
                const prio = arg.event.extendedProps.prioridad_color || '';
                const prioCls = (cat === 'EN_ATENCION' || cat === 'BORRADOR') && prio ? ` prio-${prio}` : '';
                const vista = arg.view.type;

                if (vista === 'dayGridMonth' || vista === 'multiMonthYear') {
                    const el = document.createElement('div');
                    el.className = `consulta-fc-compact cat-${cat}${prioCls}`;
                    el.innerHTML = `
                        <span class="consulta-fc-compact-dot"></span>
                        <span class="consulta-fc-compact-text">${escapeHtml(item.hora_inicio || '')} ${escapeHtml(item.ficha_label || '')} ${escapeHtml(item.paciente || '')}</span>
                    `;
                    return { domNodes: [el] };
                }

                let sub = '';
                if (cat === 'BORRADOR') sub = 'Borrador sin finalizar · En atención';
                else if (cat === 'EN_ATENCION') sub = 'En consulta actualmente';
                else if (cat === 'ATENDIDA') sub = 'Atendida';
                else if (item.nivel_prioridad_display) sub = `${item.nivel_prioridad_display}${item.puntaje_difuso != null ? ' · z* ' + Number(item.puntaje_difuso).toFixed(0) : ''}`;
                const rango = item.hora_fin ? `${item.hora_inicio}–${item.hora_fin}` : (item.hora_inicio || '');

                const el = document.createElement('div');
                el.className = `consulta-fc-card cat-${cat}${prioCls}`;
                el.innerHTML = `
                    <div class="fc-ev-head">
                        <span class="fc-ev-title">${escapeHtml(item.ficha_label || '')} · ${escapeHtml(item.paciente || '')}</span>
                        <span class="fc-ev-time">${escapeHtml(rango)}</span>
                    </div>
                    <div class="fc-ev-meta">
                        <span>${escapeHtml(sub)}${item.alerta_diastolica ? ' · PAD' : ''}</span>
                        ${item.consultorio ? `<span>· ${escapeHtml(item.consultorio)}</span>` : ''}
                    </div>
                `;
                return { domNodes: [el] };
            },
            eventClick: function (arg) {
                const item = arg.event.extendedProps.consulta_item;
                if (item) abrirModalPreview(item);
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
    if (fcBtnMes) fcBtnMes.addEventListener('click', () => { if (calendarInstance) calendarInstance.changeView('dayGridMonth'); });
    if (fcBtnAnio) fcBtnAnio.addEventListener('click', () => { if (calendarInstance) calendarInstance.changeView('multiMonthYear'); });

    if (chipBtnAtencion) {
        chipBtnAtencion.addEventListener('click', () => {
            if (estado.en_atencion && estado.en_atencion.length > 0) {
                abrirModalPreview(estado.en_atencion[0]);
            }
        });
    }

    async function cargarTodo() {
        const params = new URLSearchParams();
        if (selectMedico && selectMedico.value) params.set('medico_id', selectMedico.value);
        const url = params.toString() ? `${apiColaBase}?${params.toString()}` : apiColaBase;
        try {
            const resp = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' }, cache: 'no-store' });
            if (!resp.ok) return;
            const json = await resp.json();
            if (json && json.ok && json.data) {
                estado = json.data;
                actualizarChips();
            }
        } catch (err) {
            console.warn('Error al actualizar conteos de consulta:', err);
        }
        if (calendarInstance) calendarInstance.refetchEvents();
    }

    function conectarWebSocket() {
        if (!('WebSocket' in window)) return;
        const protocolo = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocolo}//${window.location.host}/ws/clinica/sala-espera/${sedeId}/`;
        let ws;
        try { ws = new WebSocket(wsUrl); } catch (e) { return; }

        ws.addEventListener('open', () => {
            if (wsDot) { wsDot.classList.remove('bg-amber-500', 'bg-rose-500'); wsDot.classList.add('bg-emerald-500'); }
            if (wsLabel) wsLabel.textContent = 'Tiempo real';
        });
        ws.addEventListener('message', cargarTodo);
        ws.addEventListener('close', () => {
            if (wsDot) { wsDot.classList.remove('bg-emerald-500'); wsDot.classList.add('bg-amber-500'); }
            if (wsLabel) wsLabel.textContent = 'Reconectando...';
            setTimeout(conectarWebSocket, 5000);
        });
        ws.addEventListener('error', () => {
            if (wsDot) { wsDot.classList.remove('bg-emerald-500'); wsDot.classList.add('bg-rose-500'); }
            if (wsLabel) wsLabel.textContent = 'Sin tiempo real';
        });
    }

    if (selectMedico) selectMedico.addEventListener('change', cargarTodo);
    if (btnRefrescar) btnRefrescar.addEventListener('click', cargarTodo);

    document.querySelectorAll('[data-close-prev-cons]').forEach(btn => btn.addEventListener('click', cerrarModalPreview));
    if (modalPrev) modalPrev.addEventListener('click', (ev) => { if (ev.target === modalPrev) cerrarModalPreview(); });
    document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape' && modalPrev && !modalPrev.classList.contains('hidden')) cerrarModalPreview(); });

    actualizarChips();
    inicializarCalendario();
    conectarWebSocket();
})();
