(function () {
    'use strict';

    const modal = document.getElementById('modal-detalle-triaje');
    const titulo = document.getElementById('modal-triaje-titulo');
    const subtitulo = document.getElementById('modal-triaje-subtitulo');
    const body = document.getElementById('modal-triaje-body');
    const btnEditar = document.getElementById('modal-triaje-editar');
    const selectPerPage = document.getElementById('select-per-page-triaje');

    let registros = [];
    try {
        const el = document.getElementById('triaje-historial-data');
        if (el && el.textContent) registros = JSON.parse(el.textContent);
    } catch (e) {
        registros = [];
    }

    if (selectPerPage) {
        selectPerPage.addEventListener('change', () => {
            const url = new URL(window.location.href);
            url.searchParams.set('per_page', selectPerPage.value);
            url.searchParams.set('page', '1');
            window.location.href = url.toString();
        });
    }

    function escapeHtml(txt) {
        const div = document.createElement('div');
        div.textContent = txt == null ? '' : String(txt);
        return div.innerHTML;
    }

    function badgePrioridad(r) {
        const cls = r.nivel_prioridad === 'URGENTE'
            ? 'triaje-prio-urgente'
            : (r.nivel_prioridad === 'PREFERENTE' ? 'triaje-prio-preferente' : 'triaje-prio-normal');
        const z = r.puntaje_difuso != null ? ` · <span class="normal-case">z*</span> ${Number(r.puntaje_difuso).toFixed(2)}` : '';
        return `<span class="${cls} px-3 py-1 rounded-full text-[11px] font-black uppercase">${escapeHtml(r.nivel_prioridad_display)}${z}</span>`;
    }

    function cardSigno(label, valor, st) {
        const color = (st && st.color) || 'vacio';
        const etq = (st && st.etiqueta) || '';
        return `
            <div class="p-3 rounded-2xl border border-card bg-main space-y-1">
                <div class="flex items-center justify-between gap-1.5">
                    <span class="text-[10px] font-bold uppercase text-muted-custom">${label}</span>
                    <span class="signo-dot signo-dot-${escapeHtml(color)}"></span>
                </div>
                <strong class="text-sm text-title-custom triaje-num-tabular block">${escapeHtml(valor)}</strong>
                ${etq ? `<span class="text-[10px] font-bold signo-txt-${escapeHtml(color)} block">${escapeHtml(etq)}</span>` : ''}
            </div>
        `;
    }

    function abrirModal(r) {
        if (!modal || !body) return;
        titulo.textContent = `${r.ficha_label} · ${r.paciente}`;
        subtitulo.textContent = `${r.fecha} ${r.hora} · ${r.codigo_cita} · ${r.estado_cita}`;

        const st = r.estado_signos || {};
        const partesPa = (r.presion || '/').split('/');
        const padBadge = r.alerta_diastolica
            ? '<span class="triaje-alerta-pad px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase">Alerta PAD</span>'
            : '';
        const manualBadge = r.prioridad_manual
            ? '<span class="triaje-prio-manual px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase">Ajuste Manual</span>'
            : '';
        const sugeridoTxt = (r.nivel_sugerido_motor && r.nivel_sugerido_motor !== r.nivel_prioridad)
            ? `<p class="text-[11px] text-muted-custom m-0">Sugerencia original del motor: <strong class="text-title-custom">${escapeHtml(r.nivel_sugerido_motor)}</strong></p>`
            : '';

        body.innerHTML = `
            <div class="space-y-4 text-xs">
                <!-- Bloque destacado de resultado Mamdani / Final -->
                <div class="p-4 rounded-2xl border border-card bg-main space-y-2">
                    <div class="flex flex-wrap items-center justify-between gap-2">
                        <span class="text-[11px] font-black uppercase tracking-wider text-title-custom flex items-center gap-1.5">
                            <i class="fa-solid fa-brain text-primary"></i> Resultado de Priorización
                        </span>
                        <div class="flex flex-wrap items-center gap-1.5">
                            ${padBadge}
                            ${manualBadge}
                            ${badgePrioridad(r)}
                        </div>
                    </div>
                    ${sugeridoTxt}
                    ${r.motivo_ajuste_manual ? `<p class="text-[11px] text-subtitle-custom m-0"><strong>Justificación manual:</strong> ${escapeHtml(r.motivo_ajuste_manual)}</p>` : ''}
                </div>

                <!-- 6 constantes con semáforo individual -->
                <div class="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                    ${cardSigno('PAS Sistólica', `${partesPa[0]} mmHg`, st.pas)}
                    ${cardSigno('PAD Diastólica', `${partesPa[1]} mmHg`, st.pad)}
                    ${cardSigno('Pulso / FC', `${r.frecuencia_cardiaca} lpm`, st.fc)}
                    ${cardSigno('Respiración / FR', `${r.frecuencia_respiratoria} rpm`, st.fr)}
                    ${cardSigno('Temperatura', `${r.temperatura} °C`, st.temperatura)}
                    ${cardSigno('SpO2 (El Alto)', `${r.saturacion_oxigeno} %`, st.spo2)}
                </div>

                <!-- Antropometría e información de trazabilidad -->
                <div class="grid grid-cols-3 gap-2.5">
                    <div class="p-2.5 rounded-xl border border-card bg-main text-center">
                        <span class="text-[10px] font-bold uppercase text-muted-custom block">Peso</span>
                        <strong class="text-xs text-title-custom triaje-num-tabular">${r.peso_kg != null ? escapeHtml(r.peso_kg) + ' kg' : '—'}</strong>
                    </div>
                    <div class="p-2.5 rounded-xl border border-card bg-main text-center">
                        <span class="text-[10px] font-bold uppercase text-muted-custom block">Talla</span>
                        <strong class="text-xs text-title-custom triaje-num-tabular">${r.talla_cm != null ? escapeHtml(r.talla_cm) + ' cm' : '—'}</strong>
                    </div>
                    <div class="p-2.5 rounded-xl border border-card bg-main text-center">
                        <span class="text-[10px] font-bold uppercase text-muted-custom block">IMC</span>
                        <strong class="text-xs text-title-custom triaje-num-tabular">${r.imc != null ? escapeHtml(r.imc) + ' kg/m²' : '—'}</strong>
                    </div>
                </div>

                <div class="p-3.5 rounded-2xl border border-card bg-main space-y-1 text-subtitle-custom">
                    <p class="m-0"><strong>Evaluado por:</strong> ${escapeHtml(r.enfermero)}</p>
                    <p class="m-0"><strong>Paciente:</strong> ${escapeHtml(r.documento)}${r.edad != null ? ' · ' + escapeHtml(r.edad) + ' años' : ''}</p>
                    <p class="m-0"><strong>Destino:</strong> ${escapeHtml(r.servicio)} · ${escapeHtml(r.medico)} · ${escapeHtml(r.consultorio)}</p>
                    ${r.observaciones ? `<p class="m-0 pt-1 border-t border-card"><strong>Observaciones:</strong> ${escapeHtml(r.observaciones)}</p>` : ''}
                </div>
            </div>
        `;

        if (btnEditar) {
            if (r.puede_editar) {
                btnEditar.href = `/triaje/?editar=${encodeURIComponent(r.codigo_cita)}`;
                btnEditar.classList.remove('hidden');
            } else {
                btnEditar.classList.add('hidden');
            }
        }

        modal.classList.remove('hidden');
        modal.classList.add('flex');
    }

    function cerrarModal() {
        if (!modal) return;
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }

    document.querySelectorAll('.btn-ver-triaje').forEach(btn => {
        btn.addEventListener('click', () => {
            const id = parseInt(btn.dataset.id, 10);
            const item = registros.find(r => r.id === id);
            if (item) abrirModal(item);
        });
    });

    document.querySelectorAll('[data-close-det-triaje]').forEach(btn => {
        btn.addEventListener('click', cerrarModal);
    });
    if (modal) {
        modal.addEventListener('click', (ev) => {
            if (ev.target === modal) cerrarModal();
        });
    }
    document.addEventListener('keydown', (ev) => {
        if (ev.key === 'Escape' && modal && !modal.classList.contains('hidden')) cerrarModal();
    });
})();
