(function () {
    'use strict';

    const root = document.getElementById('sala-espera-tablero');
    if (!root) return;

    const apiDatosUrl = root.dataset.apiDatosUrl;
    const apiEstadoBase = root.dataset.apiEstadoBase;
    const sedeId = root.dataset.sedeId || 'all';
    const userRole = root.dataset.userRole || '';
    const esAdmin = root.dataset.esAdmin === 'true';
    const esRecepcion = userRole === 'RECEPCIONISTA';
    const puedeAtender = esAdmin || userRole === 'MEDICO';
    const puedeGestionar = root.dataset.puedeGestionar === 'true';

    let estadoActual = null;
    let ultimoCodigoEnAtencion = null;
    let sonidoActivo = localStorage.getItem('cm-sala-sonido') !== 'off';
    let modoTvActivo = false;
    let refrescoTimer = null;
    let enCursoRefresco = false;
    let pendienteRefresco = false;

    // Estado de conexión WebSocket en tiempo real
    let wsSocket = null;
    let wsConectado = false;
    let wsIntentos = 0;
    let wsHabiaConectado = false;
    let wsReconnectTimer = null;
    let wsPingTimer = null;
    let wsDebounceTimer = null;
    let cerrandoPagina = false;

    const elClock = document.getElementById('sala-reloj-vivo');
    const elClockTv = document.getElementById('sala-reloj-tv');
    const elUltimaAct = document.getElementById('sala-ultima-actualizacion');
    const elWsDot = document.getElementById('sala-ws-dot');
    const elWsLabel = document.getElementById('sala-ws-label');
    const elContEnAtencion = document.getElementById('kpi-en-atencion');
    const elContPorPasar = document.getElementById('kpi-por-pasar');
    const elContYaPasaron = document.getElementById('kpi-ya-pasaron');
    const elBadgePorPasar = document.getElementById('badge-por-pasar');
    const elBadgeYaPasaron = document.getElementById('badge-ya-pasaron');

    const elPanelPrincipal = document.getElementById('sala-panel-atencion');
    const elListaPorPasar = document.getElementById('sala-lista-por-pasar');
    const elListaYaPasaron = document.getElementById('sala-lista-ya-pasaron');

    const btnTv = document.getElementById('btn-modo-tv');
    const btnSalirTv = document.getElementById('btn-salir-tv');
    const btnSonido = document.getElementById('btn-toggle-sonido');
    const btnRefrescar = document.getElementById('btn-refrescar-sala');
    const btnLlamarSiguiente = document.getElementById('btn-llamar-siguiente');
    const filtroMedico = document.getElementById('filtro-sala-medico');
    const filtroConsultorio = document.getElementById('filtro-sala-consultorio');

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

    function reproducirTimbre() {
        if (!sonidoActivo) return;
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (!AudioCtx) return;
            const ctx = new AudioCtx();
            const notas = [
                { freq: 659.25, start: 0, dur: 0.22 },
                { freq: 523.25, start: 0.22, dur: 0.36 },
            ];
            notas.forEach(({ freq, start, dur }) => {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'sine';
                osc.frequency.value = freq;
                gain.gain.setValueAtTime(0.001, ctx.currentTime + start);
                gain.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + start + 0.03);
                gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + start + dur);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(ctx.currentTime + start);
                osc.stop(ctx.currentTime + start + dur + 0.02);
            });
        } catch (err) {
            // El navegador puede requerir interacción previa para reproducir audio
        }
    }

    function actualizarBotonSonido() {
        if (!btnSonido) return;
        btnSonido.innerHTML = sonidoActivo
            ? '<i class="fa-solid fa-volume-high"></i><span>Sonido Activo</span>'
            : '<i class="fa-solid fa-volume-xmark"></i><span>Silenciado</span>';
    }

    function actualizarReloj() {
        const ahora = new Date();
        const hora = ahora.toLocaleTimeString('es-BO', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
            hour12: false,
        });
        if (elClock) elClock.textContent = hora;
        if (elClockTv) elClockTv.textContent = hora;
    }

    function obtenerLimiteTv() {
        const h = window.innerHeight || 900;
        if (h < 740) return 3;
        if (h < 960) return 4;
        return 5;
    }

    function obtenerSiguienteParaRol(lista) {
        if (!lista || lista.length === 0) return null;
        if (esRecepcion) {
            return lista.find(i => i.estado === 'PROGRAMADA') || null;
        }
        if (puedeAtender) {
            return lista.find(i => i.estado === 'EN_ESPERA') || null;
        }
        return null;
    }

    function renderEnAtencion(lista, animarLlamado) {
        if (!elPanelPrincipal) return;
        if (!lista || lista.length === 0) {
            elPanelPrincipal.innerHTML = `
                <div class="flex-1 p-8 sm:p-10 rounded-[24px] bg-slate-500/5 border border-dashed border-card text-center flex flex-col items-center justify-center min-h-[260px] space-y-3">
                    <div class="w-16 h-16 rounded-2xl bg-primary-rgba text-primary flex items-center justify-center text-3xl border border-primary/20">
                        <i class="fa-solid fa-tv"></i>
                    </div>
                    <h3 class="text-lg sm:text-xl font-black text-title-custom m-0">En espera del próximo llamado</h3>
                    <p class="text-xs sm:text-sm text-muted-custom font-medium m-0 max-w-sm">
                        Cuando recepción o un médico llame a la siguiente ficha, el número y el consultorio aparecerán aquí en pantalla.
                    </p>
                </div>
            `;
            return;
        }

        const principal = lista[0];
        const otros = modoTvActivo ? lista.slice(1, 3) : lista.slice(1);
        const flashClass = animarLlamado ? 'sala-llamado-flash' : '';

        const btnAbrirFichaPrincipal = (puedeAtender && principal.url_atender) ? `
                <a href="${escapeHtml(principal.url_atender)}"
                   class="btn bg-white text-primary hover:bg-white/90 font-black px-4 py-2 rounded-xl text-xs uppercase tracking-wider flex items-center gap-1.5 border-0 shadow-sm no-underline">
                    <i class="fa-solid fa-stethoscope"></i>
                    <span>Abrir Ficha</span>
                </a>` : '';

        const accionesPrincipal = puedeGestionar ? `
            <div class="sala-solo-gestion flex flex-wrap items-center justify-center gap-2 pt-4 mt-4 border-t border-white/20 w-full">
                ${btnAbrirFichaPrincipal}
                <button type="button" data-accion-estado="EN_ESPERA" data-codigo="${escapeHtml(principal.codigo_cita)}"
                        class="btn bg-white/15 hover:bg-white/25 text-white font-bold px-3.5 py-2 rounded-xl text-xs uppercase tracking-wider flex items-center gap-1.5 border border-white/25 cursor-pointer">
                    <i class="fa-solid fa-rotate-left"></i>
                    <span>Devolver a Sala</span>
                </button>
                <button type="button" data-accion-estado="NO_ASISTIO" data-codigo="${escapeHtml(principal.codigo_cita)}"
                        class="btn bg-rose-500/80 hover:bg-rose-600 text-white font-bold px-3.5 py-2 rounded-xl text-xs uppercase tracking-wider flex items-center gap-1.5 border-0 cursor-pointer" title="No respondió al llamado">
                    <i class="fa-solid fa-user-xmark"></i>
                    <span>No respondió</span>
                </button>
            </div>
        ` : '';

        let otrosHtml = '';
        if (otros.length > 0) {
            const tarjetas = otros.map(item => `
                <div class="p-3 rounded-2xl bg-card border border-card flex items-center justify-between gap-3">
                    <div class="flex items-center gap-3 min-w-0">
                        <span class="px-3 py-1 rounded-xl bg-primary text-white font-black text-base sala-num-tabular shrink-0">${escapeHtml(item.ficha_label)}</span>
                        <div class="min-w-0">
                            <p class="text-xs font-black text-title-custom uppercase truncate m-0">${escapeHtml(item.consultorio)} ${item.piso ? '· ' + escapeHtml(item.piso) : ''}</p>
                            <p class="text-[11px] text-subtitle-custom font-semibold truncate m-0">${escapeHtml(item.paciente)} · ${escapeHtml(item.servicio)}</p>
                        </div>
                    </div>
                    ${(puedeAtender && item.url_atender) ? `
                    <a href="${escapeHtml(item.url_atender)}"
                       class="sala-solo-gestion btn btn-sm btn-primary rounded-xl px-3 py-1.5 text-[11px] font-black uppercase shrink-0 no-underline">
                        <i class="fa-solid fa-stethoscope mr-1"></i> Abrir Ficha
                    </a>` : ''}
                </div>
            `).join('');
            otrosHtml = `
                <div class="mt-3 space-y-2 shrink-0">
                    <span class="text-[10px] font-black uppercase tracking-wider text-muted-custom block">También en atención ahora</span>
                    <div class="grid grid-cols-1 gap-2">${tarjetas}</div>
                </div>
            `;
        }

        elPanelPrincipal.innerHTML = `
            <div class="sala-ficha-hero ${flashClass} flex-1 rounded-[24px] p-6 sm:p-8 text-white text-center flex flex-col items-center justify-center min-h-[260px]">
                <span class="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-white/15 border border-white/25 text-[11px] font-black uppercase tracking-widest mb-3">
                    <span class="w-2 h-2 rounded-full bg-emerald-300 animate-ping"></span>
                    <span>Turno en Atención</span>
                </span>

                <div class="sala-ficha-numero font-black tracking-tight my-1">${escapeHtml(principal.ficha_label)}</div>

                <div class="mt-3 px-4 py-2 rounded-2xl bg-black/20 border border-white/15 inline-flex items-center gap-2 max-w-full">
                    <i class="fa-solid fa-door-open text-sm shrink-0"></i>
                    <span class="sala-tv-consultorio text-sm sm:text-lg font-black uppercase tracking-wide truncate">
                        ${escapeHtml(principal.consultorio)}${principal.piso ? ' · ' + escapeHtml(principal.piso) : ''}
                    </span>
                </div>

                <div class="mt-4 space-y-1 max-w-full px-2">
                    <p class="sala-tv-paciente text-sm sm:text-base font-extrabold uppercase tracking-wide m-0 truncate">${escapeHtml(principal.paciente)}</p>
                    <p class="sala-tv-servicio text-xs sm:text-sm text-white/85 font-semibold m-0 truncate">
                        ${escapeHtml(principal.servicio)} · ${escapeHtml(principal.medico)}
                    </p>
                </div>

                ${accionesPrincipal}
            </div>
            ${otrosHtml}
        `;
    }

    function renderPorPasar(lista) {
        if (!elListaPorPasar) return;
        if (!lista || lista.length === 0) {
            elListaPorPasar.innerHTML = `
                <div class="h-full min-h-[120px] p-5 rounded-2xl bg-slate-500/5 border border-dashed border-card text-center flex flex-col items-center justify-center space-y-1">
                    <i class="fa-solid fa-hourglass-half text-xl text-muted-custom"></i>
                    <p class="text-xs font-bold text-title-custom m-0">No hay fichas pendientes por pasar</p>
                    <p class="text-[11px] text-muted-custom m-0">Las citas del día aparecerán aquí en orden de atención.</p>
                </div>
            `;
            return;
        }

        const idxSiguienteMedico = lista.findIndex(i => i.estado === 'EN_ESPERA');

        if (modoTvActivo) {
            const visibles = lista.slice(0, obtenerLimiteTv());
            elListaPorPasar.innerHTML = visibles.map((item, idx) => {
                const enSala = item.estado === 'EN_ESPERA';
                const enTriaje = item.estado === 'EN_ESPERA_TRIAJE';
                const esSiguiente = idx === idxSiguienteMedico;
                const destino = enSala
                    ? `${item.consultorio}${item.piso ? ' · ' + item.piso : ''}`
                    : (enTriaje ? 'Enfermería' : `Recepción · ${item.hora_inicio}`);
                const estadoPill = esSiguiente
                    ? '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black bg-primary text-white uppercase shrink-0">Siguiente</span>'
                    : (enSala
                        ? '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black sala-stage-espera uppercase shrink-0">Esperando Médico</span>'
                        : (enTriaje
                            ? '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black sala-stage-enfermeria uppercase shrink-0">En Enfermería</span>'
                            : '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black sala-stage-citado uppercase shrink-0">Citado</span>'));
                return `
                    <div class="sala-tv-item-anim p-3 rounded-2xl bg-card border ${esSiguiente ? 'border-primary/40 shadow-xs' : 'border-card'} flex items-center justify-between gap-3">
                        <div class="flex items-center gap-3.5 min-w-0">
                            <div class="w-16 h-12 rounded-xl ${esSiguiente ? 'bg-primary text-white' : 'bg-primary-rgba text-primary border border-primary/20'} font-black text-xl flex items-center justify-center sala-num-tabular shrink-0">
                                ${escapeHtml(item.ficha_label)}
                            </div>
                            <div class="min-w-0">
                                <p class="text-sm font-black text-title-custom uppercase truncate m-0">${escapeHtml(destino)}</p>
                                <p class="text-xs font-semibold text-subtitle-custom truncate m-0">${escapeHtml(item.paciente)}</p>
                            </div>
                        </div>
                        ${estadoPill}
                    </div>
                `;
            }).join('');
            return;
        }

        const MAX_NORMAL = 150;
        const visibles = lista.slice(0, MAX_NORMAL);
        const filasHtml = visibles.map((item, idx) => {
            const enSala = item.estado === 'EN_ESPERA';
            const enTriaje = item.estado === 'EN_ESPERA_TRIAJE';
            const esSiguiente = idx === idxSiguienteMedico;
            const badgeEstado = enSala
                ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black sala-stage-espera uppercase">Esperando Médico</span>'
                : (enTriaje
                    ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black sala-stage-enfermeria uppercase">En Enfermería</span>'
                    : '<span class="px-2 py-0.5 rounded-full text-[10px] font-black sala-stage-citado uppercase">Citado</span>');
            const siguienteTag = esSiguiente
                ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black bg-primary-rgba text-primary border border-primary/25 uppercase">Siguiente</span>'
                : '';

            let acciones = '';
            if (puedeGestionar) {
                if (enSala && puedeAtender) {
                    acciones = `
                        <div class="sala-solo-gestion flex flex-wrap items-center gap-1.5 shrink-0">
                            <button type="button" data-accion-estado="EN_ATENCION" data-codigo="${escapeHtml(item.codigo_cita)}"
                                    class="btn btn-sm btn-primary rounded-xl px-3 py-1.5 text-[10px] font-black uppercase cursor-pointer" title="Llamar ficha a consultorio">
                                <i class="fa-solid fa-bullhorn mr-1"></i> Llamar a Consultorio
                            </button>
                            <button type="button" data-accion-estado="NO_ASISTIO" data-codigo="${escapeHtml(item.codigo_cita)}"
                                    class="btn btn-sm btn-outline-danger rounded-xl px-2 py-1.5 text-[10px] font-bold cursor-pointer" title="Marcar inasistencia">
                                <i class="fa-solid fa-user-xmark"></i>
                            </button>
                        </div>
                    `;
                } else if (enSala && esRecepcion) {
                    acciones = `
                        <div class="sala-solo-gestion flex flex-wrap items-center gap-1.5 shrink-0">
                            <button type="button" data-accion-estado="NO_ASISTIO" data-codigo="${escapeHtml(item.codigo_cita)}"
                                    class="btn btn-sm btn-outline-danger rounded-xl px-2 py-1.5 text-[10px] font-bold cursor-pointer" title="Marcar inasistencia">
                                <i class="fa-solid fa-user-xmark"></i>
                            </button>
                        </div>
                    `;
                } else if (!enSala && !enTriaje && (esAdmin || esRecepcion)) {
                    acciones = `
                        <div class="sala-solo-gestion flex flex-wrap items-center gap-1.5 shrink-0">
                            <button type="button" data-accion-estado="EN_ESPERA_TRIAJE" data-codigo="${escapeHtml(item.codigo_cita)}"
                                    class="btn btn-sm sala-btn-outline-theme rounded-xl px-3 py-1.5 text-[10px] font-black uppercase cursor-pointer" title="Confirmar llegada y enviar a Enfermería">
                                <i class="fa-solid fa-user-nurse mr-1"></i> A Enfermería
                            </button>
                            <button type="button" data-accion-estado="NO_ASISTIO" data-codigo="${escapeHtml(item.codigo_cita)}"
                                    class="btn btn-sm btn-outline-danger rounded-xl px-2 py-1.5 text-[10px] font-bold cursor-pointer" title="Marcar inasistencia">
                                <i class="fa-solid fa-user-xmark"></i>
                            </button>
                        </div>
                    `;
                }
            }

            return `
                <div class="sala-fila-turno p-3 rounded-2xl bg-card border border-card flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
                    <div class="flex items-center gap-3 min-w-0">
                        <div class="w-14 h-11 rounded-xl ${esSiguiente ? 'bg-primary text-white' : 'bg-primary-rgba text-primary border border-primary/20'} font-black text-base flex items-center justify-center sala-num-tabular shrink-0">
                            ${escapeHtml(item.ficha_label)}
                        </div>
                        <div class="min-w-0 space-y-0.5">
                            <div class="flex items-center gap-1.5 flex-wrap">
                                <span class="text-xs font-black text-title-custom uppercase truncate">${escapeHtml(item.consultorio)}</span>
                                ${siguienteTag}
                                ${badgeEstado}
                            </div>
                            <p class="text-[11px] font-bold text-subtitle-custom truncate m-0">${escapeHtml(item.paciente)}</p>
                            <p class="text-[10px] font-semibold text-muted-custom truncate m-0">
                                <i class="fa-regular fa-clock text-primary mr-1"></i>${escapeHtml(item.hora_inicio)} · ${escapeHtml(item.servicio)} · ${escapeHtml(item.medico)}
                            </p>
                        </div>
                    </div>
                    ${acciones}
                </div>
            `;
        }).join('');

        const avisoRestantes = lista.length > MAX_NORMAL
            ? `<p class="text-[11px] font-semibold text-muted-custom text-center py-2 m-0">Mostrando las primeras ${MAX_NORMAL} de ${lista.length} fichas pendientes.</p>`
            : '';

        elListaPorPasar.innerHTML = filasHtml + avisoRestantes;
    }

    function renderYaPasaron(lista) {
        if (!elListaYaPasaron) return;
        if (!lista || lista.length === 0) {
            elListaYaPasaron.innerHTML = `
                <div class="h-full min-h-[120px] p-5 rounded-2xl bg-slate-500/5 border border-dashed border-card text-center flex flex-col items-center justify-center space-y-1">
                    <p class="text-xs font-bold text-title-custom m-0">Aún no hay fichas finalizadas hoy</p>
                    <p class="text-[11px] text-muted-custom m-0">Aquí aparecerán las fichas que ya pasaron por consulta.</p>
                </div>
            `;
            return;
        }

        if (modoTvActivo) {
            const visibles = lista.slice(0, obtenerLimiteTv());
            elListaYaPasaron.innerHTML = visibles.map(item => {
                const atendida = item.estado === 'ATENDIDA';
                const badge = atendida
                    ? '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black sala-stage-atendida uppercase shrink-0">Atendida</span>'
                    : '<span class="px-2.5 py-0.5 rounded-full text-[11px] font-black sala-stage-noasistio uppercase shrink-0">No Asistió</span>';
                return `
                    <div class="sala-tv-item-anim p-2.5 px-3 rounded-2xl bg-slate-500/5 border border-card flex items-center justify-between gap-3">
                        <div class="flex items-center gap-3 min-w-0">
                            <span class="w-14 h-10 rounded-xl bg-card border border-card text-subtitle-custom font-black text-base flex items-center justify-center sala-num-tabular shrink-0">
                                ${escapeHtml(item.ficha_label)}
                            </span>
                            <div class="min-w-0">
                                <p class="text-sm font-black text-title-custom uppercase truncate m-0">${escapeHtml(item.consultorio)}</p>
                                <p class="text-xs text-muted-custom font-semibold truncate m-0">${escapeHtml(item.paciente)}</p>
                            </div>
                        </div>
                        <div class="flex items-center gap-2 shrink-0">
                            ${badge}
                            <span class="text-xs font-bold text-muted-custom sala-num-tabular">${escapeHtml(item.hora_actualizacion)}</span>
                        </div>
                    </div>
                `;
            }).join('');
            return;
        }

        const MAX_NORMAL = 150;
        const visibles = lista.slice(0, MAX_NORMAL);
        const filasHtml = visibles.map(item => {
            const atendida = item.estado === 'ATENDIDA';
            const badge = atendida
                ? '<span class="px-2 py-0.5 rounded-full text-[10px] font-black sala-stage-atendida uppercase">Atendida</span>'
                : '<span class="px-2 py-0.5 rounded-full text-[10px] font-black sala-stage-noasistio uppercase">No Asistió</span>';
            return `
                <div class="p-3 rounded-2xl bg-slate-500/5 border border-card flex items-center justify-between gap-3">
                    <div class="flex items-center gap-3 min-w-0">
                        <span class="w-12 h-10 rounded-xl bg-card border border-card text-subtitle-custom font-black text-sm flex items-center justify-center sala-num-tabular shrink-0">
                            ${escapeHtml(item.ficha_label)}
                        </span>
                        <div class="min-w-0">
                            <div class="flex items-center gap-1.5 flex-wrap">
                                <span class="text-xs font-black text-title-custom uppercase truncate">${escapeHtml(item.consultorio)}</span>
                                ${badge}
                            </div>
                            <p class="text-[11px] text-muted-custom font-semibold truncate m-0">
                                ${escapeHtml(item.paciente)} · ${escapeHtml(item.servicio)}
                            </p>
                        </div>
                    </div>
                    <span class="text-[11px] font-bold text-muted-custom sala-num-tabular shrink-0">${escapeHtml(item.hora_actualizacion)}</span>
                </div>
            `;
        }).join('');

        const avisoRestantes = lista.length > MAX_NORMAL
            ? `<p class="text-[11px] font-semibold text-muted-custom text-center py-2 m-0">Mostrando las últimas ${MAX_NORMAL} de ${lista.length} fichas finalizadas hoy.</p>`
            : '';

        elListaYaPasaron.innerHTML = filasHtml + avisoRestantes;
    }

    function aplicarDatos(data, desdeRefresco) {
        estadoActual = data;
        const nuevoPrincipal = data.en_atencion && data.en_atencion.length > 0 ? data.en_atencion[0].codigo_cita : null;
        const cambioTurno = Boolean(desdeRefresco && nuevoPrincipal && nuevoPrincipal !== ultimoCodigoEnAtencion);
        ultimoCodigoEnAtencion = nuevoPrincipal;

        if (elContEnAtencion) elContEnAtencion.textContent = data.conteos.en_atencion;
        if (elContPorPasar) elContPorPasar.textContent = data.conteos.por_pasar;
        if (elContYaPasaron) elContYaPasaron.textContent = data.conteos.ya_pasaron;
        if (elBadgePorPasar) elBadgePorPasar.textContent = data.conteos.por_pasar;
        if (elBadgeYaPasaron) elBadgeYaPasaron.textContent = data.conteos.ya_pasaron;
        if (elUltimaAct) elUltimaAct.textContent = data.hora_servidor || '';

        if (btnLlamarSiguiente) {
            btnLlamarSiguiente.disabled = !obtenerSiguienteParaRol(data.por_pasar);
        }

        renderEnAtencion(data.en_atencion, cambioTurno);
        renderPorPasar(data.por_pasar);
        renderYaPasaron(data.ya_pasaron);

        if (cambioTurno) {
            reproducirTimbre();
        }
    }

    function construirQueryFiltros() {
        const params = new URLSearchParams();
        if (filtroMedico && filtroMedico.value) params.set('medico_id', filtroMedico.value);
        if (filtroConsultorio && filtroConsultorio.value) params.set('consultorio_id', filtroConsultorio.value);
        const q = params.toString();
        return q ? `?${q}` : '';
    }

    async function refrescarDatos(desdeRefresco = true) {
        if (!apiDatosUrl) return;
        if (enCursoRefresco) {
            pendienteRefresco = true;
            return;
        }
        enCursoRefresco = true;
        try {
            const res = await fetch(apiDatosUrl + construirQueryFiltros(), {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
                cache: 'no-store',
            });
            const json = await res.json();
            if (json.ok && json.data) {
                aplicarDatos(json.data, desdeRefresco);
            }
        } catch (err) {
            // Reintentar en el siguiente ciclo silenciosamente
        } finally {
            enCursoRefresco = false;
            if (pendienteRefresco) {
                pendienteRefresco = false;
                refrescarDatos(true);
            }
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
            if (modo === 'conectado') {
                elWsLabel.textContent = 'Tiempo real';
            } else if (modo === 'reconectando') {
                elWsLabel.textContent = 'Reconectando...';
            } else {
                elWsLabel.textContent = 'En vivo';
            }
        }
    }

    function programarPollingRespaldo(intervaloMs) {
        if (refrescoTimer) clearInterval(refrescoTimer);
        refrescoTimer = setInterval(function () {
            if (!document.hidden) {
                refrescarDatos(true);
            }
        }, intervaloMs);
    }

    function conectarWebSocket() {
        if (cerrandoPagina || typeof WebSocket === 'undefined') {
            actualizarIndicadorWs('respaldo');
            programarPollingRespaldo(5000);
            return;
        }

        if (wsSocket && (wsSocket.readyState === WebSocket.OPEN || wsSocket.readyState === WebSocket.CONNECTING)) {
            return;
        }

        const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${wsProtocol}//${window.location.host}/ws/clinica/sala-espera/${encodeURIComponent(sedeId)}/`;

        try {
            wsSocket = new WebSocket(wsUrl);
        } catch (err) {
            actualizarIndicadorWs('respaldo');
            programarPollingRespaldo(5000);
            return;
        }

        wsSocket.onopen = function () {
            const fueReconexion = wsHabiaConectado;
            wsConectado = true;
            wsHabiaConectado = true;
            wsIntentos = 0;
            actualizarIndicadorWs('conectado');
            // Polling lento de respaldo (30s) cuando WebSocket está activo
            programarPollingRespaldo(30000);

            if (wsPingTimer) clearInterval(wsPingTimer);
            wsPingTimer = setInterval(function () {
                if (wsSocket && wsSocket.readyState === WebSocket.OPEN) {
                    try {
                        wsSocket.send(JSON.stringify({ type: 'ping' }));
                    } catch (err) {}
                }
            }, 25000);

            if (fueReconexion) {
                refrescarDatos(true);
            }
        };

        wsSocket.onmessage = function (event) {
            try {
                const msg = JSON.parse(event.data);
                if (msg && msg.type === 'sala_espera_update') {
                    clearTimeout(wsDebounceTimer);
                    wsDebounceTimer = setTimeout(function () {
                        refrescarDatos(true);
                    }, 60);
                }
            } catch (err) {
                // Ignorar mensajes malformados
            }
        };

        wsSocket.onerror = function () {
            // onclose gestionará la reconexión y el polling de respaldo
        };

        wsSocket.onclose = function (event) {
            wsConectado = false;
            if (wsPingTimer) {
                clearInterval(wsPingTimer);
                wsPingTimer = null;
            }
            if (cerrandoPagina) return;

            // Si fue rechazado por permisos/autenticación, no insistir en bucle
            if (event && (event.code === 4401 || event.code === 4403)) {
                actualizarIndicadorWs('respaldo');
                programarPollingRespaldo(10000);
                return;
            }

            actualizarIndicadorWs('reconectando');
            // Mientras reconecta, activar respaldo cada 5s para no perder cambios
            programarPollingRespaldo(5000);

            const esperaMs = Math.min(1000 * Math.pow(2, wsIntentos), 10000);
            wsIntentos += 1;
            clearTimeout(wsReconnectTimer);
            wsReconnectTimer = setTimeout(conectarWebSocket, esperaMs);
        };
    }

    async function cambiarEstadoFicha(codigoCita, nuevoEstado) {
        if (nuevoEstado === 'NO_ASISTIO' && typeof Swal !== 'undefined') {
            const conf = await Swal.fire({
                icon: 'warning',
                title: '¿Marcar inasistencia?',
                text: 'La ficha pasará al listado de fichas que ya pasaron como No Asistió.',
                showCancelButton: true,
                confirmButtonText: 'Sí, marcar',
                cancelButtonText: 'Cancelar',
                confirmButtonColor: 'var(--primary)',
                customClass: { popup: 'rounded-[24px]' },
            });
            if (!conf.isConfirmed) return;
        }

        const url = apiEstadoBase.replace('__CODIGO__', encodeURIComponent(codigoCita)) + construirQueryFiltros();
        try {
            const res = await fetch(url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: JSON.stringify({ estado: nuevoEstado }),
            });
            const json = await res.json();
            if (json.ok && json.data) {
                aplicarDatos(json.data, true);
                if (typeof window.mostrarToast === 'function') {
                    window.mostrarToast('success', json.mensaje || 'Turno actualizado', 2600);
                }
            } else if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'error',
                    title: 'No se pudo actualizar',
                    text: json.mensaje || 'Verifica el estado actual de la ficha.',
                    confirmButtonColor: 'var(--primary)',
                    customClass: { popup: 'rounded-[24px]' },
                });
            }
        } catch (err) {
            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'error',
                    title: 'Error de conexión',
                    text: 'No se pudo comunicar con el sistema. Intenta nuevamente.',
                    confirmButtonColor: 'var(--primary)',
                    customClass: { popup: 'rounded-[24px]' },
                });
            }
        }
    }

    function reRenderizarEstadoActual() {
        if (!estadoActual) return;
        renderEnAtencion(estadoActual.en_atencion, false);
        renderPorPasar(estadoActual.por_pasar);
        renderYaPasaron(estadoActual.ya_pasaron);
    }

    function activarModoTv(activar) {
        modoTvActivo = activar;
        document.documentElement.classList.toggle('sala-tv-mode-html', activar);
        root.classList.toggle('sala-tv-activo', activar);
        reRenderizarEstadoActual();
        if (activar) {
            if (root.requestFullscreen) {
                root.requestFullscreen().catch(() => {});
            }
        } else if (document.fullscreenElement && document.exitFullscreen) {
            document.exitFullscreen().catch(() => {});
        }
    }

    // Delegación de eventos en botones de estado
    root.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-accion-estado]');
        if (!btn) return;
        const codigo = btn.getAttribute('data-codigo');
        const nuevoEstado = btn.getAttribute('data-accion-estado');
        if (codigo && nuevoEstado) {
            cambiarEstadoFicha(codigo, nuevoEstado);
        }
    });

    if (btnLlamarSiguiente) {
        btnLlamarSiguiente.addEventListener('click', function () {
            if (!estadoActual || !estadoActual.por_pasar) return;
            const candidato = obtenerSiguienteParaRol(estadoActual.por_pasar);
            if (!candidato) return;
            const destinoEstado = esRecepcion ? 'EN_ESPERA_TRIAJE' : 'EN_ATENCION';
            cambiarEstadoFicha(candidato.codigo_cita, destinoEstado);
        });
    }

    if (btnSonido) {
        actualizarBotonSonido();
        btnSonido.addEventListener('click', function () {
            sonidoActivo = !sonidoActivo;
            localStorage.setItem('cm-sala-sonido', sonidoActivo ? 'on' : 'off');
            actualizarBotonSonido();
            if (sonidoActivo) reproducirTimbre();
        });
    }

    if (btnTv) {
        btnTv.addEventListener('click', function () {
            activarModoTv(!modoTvActivo);
        });
    }
    if (btnSalirTv) {
        btnSalirTv.addEventListener('click', function () {
            activarModoTv(false);
        });
    }
    document.addEventListener('fullscreenchange', function () {
        if (!document.fullscreenElement && modoTvActivo) {
            modoTvActivo = false;
            document.documentElement.classList.remove('sala-tv-mode-html');
            root.classList.remove('sala-tv-activo');
            reRenderizarEstadoActual();
        }
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape' && modoTvActivo) {
            activarModoTv(false);
        }
    });
    let resizeTvTimer = null;
    window.addEventListener('resize', function () {
        if (!modoTvActivo) return;
        clearTimeout(resizeTvTimer);
        resizeTvTimer = setTimeout(reRenderizarEstadoActual, 150);
    });

    if (btnRefrescar) {
        btnRefrescar.addEventListener('click', () => refrescarDatos(true));
    }
    if (filtroMedico) {
        filtroMedico.addEventListener('change', () => refrescarDatos(false));
    }
    if (filtroConsultorio) {
        filtroConsultorio.addEventListener('change', () => refrescarDatos(false));
    }

    // Carga inicial desde datos renderizados por el servidor
    const initialScript = document.getElementById('sala-espera-initial-data');
    if (initialScript) {
        try {
            const initialData = JSON.parse(initialScript.textContent);
            aplicarDatos(initialData, false);
        } catch (err) {
            refrescarDatos(false);
        }
    }

    actualizarReloj();
    setInterval(actualizarReloj, 1000);

    // Iniciar conexión WebSocket en tiempo real (con polling de respaldo automático)
    conectarWebSocket();

    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) {
            if (!wsConectado) {
                conectarWebSocket();
            }
            refrescarDatos(true);
        }
    });

    window.addEventListener('online', function () {
        if (!wsConectado) {
            conectarWebSocket();
        }
        refrescarDatos(true);
    });

    window.addEventListener('beforeunload', function () {
        cerrandoPagina = true;
        if (refrescoTimer) clearInterval(refrescoTimer);
        if (wsPingTimer) clearInterval(wsPingTimer);
        if (wsReconnectTimer) clearTimeout(wsReconnectTimer);
        if (wsDebounceTimer) clearTimeout(wsDebounceTimer);
        if (wsSocket && wsSocket.readyState === WebSocket.OPEN) {
            wsSocket.close();
        }
    });
})();
