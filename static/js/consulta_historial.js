(function () {
    'use strict';

    const modal = document.getElementById('modal-detalle-consulta');
    const titulo = document.getElementById('modal-cons-titulo');
    const subtitulo = document.getElementById('modal-cons-subtitulo');
    const body = document.getElementById('modal-cons-body');
    const btnPdf = document.getElementById('modal-cons-pdf');
    const btnAbrir = document.getElementById('modal-cons-abrir');
    const selectPerPage = document.getElementById('select-per-page-consulta');

    let consultas = [];
    try {
        const el = document.getElementById('consulta-historial-data');
        if (el && el.textContent) consultas = JSON.parse(el.textContent);
    } catch (e) {
        consultas = [];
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

    function renderBloqueTriaje(t) {
        if (!t) return '';
        const st = t.estado_signos || {};
        const pa = (t.presion || '/').split('/');
        const prioCls = t.nivel_prioridad === 'URGENTE'
            ? 'consulta-badge-urgente'
            : (t.nivel_prioridad === 'PREFERENTE' ? 'consulta-badge-preferente' : 'consulta-badge-normal');
        const dot = (k) => `<span class="signo-dot signo-dot-${escapeHtml((st[k] && st[k].color) || 'vacio')}"></span>`;
        return `
            <div class="p-3.5 rounded-2xl border border-card bg-main space-y-2">
                <div class="flex flex-wrap items-center justify-between gap-2">
                    <span class="text-[10px] font-black uppercase text-muted-custom"><i class="fa-solid fa-heart-pulse text-primary mr-1"></i>Triaje Registrado</span>
                    <span class="${prioCls} px-2 py-0.5 rounded-full text-[10px] font-black uppercase">${escapeHtml(t.nivel_prioridad_display)}${t.puntaje_difuso != null ? ' · <span class="normal-case">z*</span> ' + Number(t.puntaje_difuso).toFixed(1) : ''}</span>
                </div>
                <div class="grid grid-cols-3 gap-2 text-[11px] text-subtitle-custom consulta-num-tabular">
                    <div class="flex items-center gap-1.5">${dot('pas')}<span class="text-subtitle-custom">PA <strong class="text-title-custom">${escapeHtml(pa[0])}/${escapeHtml(pa[1])}</strong></span></div>
                    <div class="flex items-center gap-1.5">${dot('fc')}<span class="text-subtitle-custom">FC <strong class="text-title-custom">${escapeHtml(t.frecuencia_cardiaca)}</strong></span></div>
                    <div class="flex items-center gap-1.5">${dot('fr')}<span class="text-subtitle-custom">FR <strong class="text-title-custom">${escapeHtml(t.frecuencia_respiratoria)}</strong></span></div>
                    <div class="flex items-center gap-1.5">${dot('temperatura')}<span class="text-subtitle-custom">T° <strong class="text-title-custom">${escapeHtml(t.temperatura)}°C</strong></span></div>
                    <div class="flex items-center gap-1.5">${dot('spo2')}<span class="text-subtitle-custom">SpO2 <strong class="text-title-custom">${escapeHtml(t.saturacion_oxigeno)}%</strong></span></div>
                    <div><span class="text-subtitle-custom">IMC <strong class="text-title-custom">${t.imc != null ? escapeHtml(t.imc) : '—'}</strong></span></div>
                </div>
            </div>
        `;
    }

    function abrirModal(c) {
        if (!modal || !body) return;
        titulo.textContent = `${c.ficha_label} · ${c.paciente}`;
        subtitulo.textContent = `${c.fecha} ${c.hora} · ${c.servicio} · ${c.codigo_cita}`;

        const medsHtml = (c.medicamentos && c.medicamentos.length)
            ? `<ul class="space-y-1.5 pl-0 list-none m-0">${c.medicamentos.map(m => `
                <li class="p-2.5 rounded-xl border border-card bg-main text-xs">
                    <strong class="text-title-custom">${escapeHtml(m.medicamento)}</strong>
                    ${m.concentracion ? `<span class="text-muted-custom">(${escapeHtml(m.concentracion)})</span>` : ''}
                    <div class="text-subtitle-custom mt-0.5">${escapeHtml(m.dosis)} · ${escapeHtml(m.frecuencia)}${m.duracion ? ' · ' + escapeHtml(m.duracion) : ''} (Cant: ${escapeHtml(m.cantidad)})</div>
                </li>
            `).join('')}</ul>`
            : `<p class="text-xs text-muted-custom m-0">Sin medicamentos prescritos.</p>`;

        const badgeEstado = c.es_borrador
            ? '<span class="consulta-badge-borrador px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase">Borrador</span>'
            : '<span class="consulta-badge-normal px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase">Finalizada</span>';

        body.innerHTML = `
            <div class="space-y-3 text-xs">
                <div class="flex flex-wrap items-center gap-2 text-muted-custom">
                    ${badgeEstado}
                    <span><i class="fa-solid fa-user-md text-primary mr-1"></i>${escapeHtml(c.medico)}</span>
                    <span><i class="fa-regular fa-id-card text-primary mr-1"></i>${escapeHtml(c.documento)}</span>
                    ${c.eva ? `<span class="font-bold text-primary">EVA ${escapeHtml(c.eva)}/10</span>` : ''}
                </div>
                ${renderBloqueTriaje(c.triaje)}
                <div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Motivo de Consulta</span>
                    <p class="text-title-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(c.motivo || '—')}</p>
                </div>
                ${c.anamnesis ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Anamnesis</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(c.anamnesis)}</p>
                </div>` : ''}
                ${c.examen_fisico ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Examen Físico</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(c.examen_fisico)}</p>
                </div>` : ''}
                <div class="p-3 rounded-xl border border-card bg-main">
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Diagnóstico</span>
                    <p class="text-title-custom font-bold m-0 mt-0.5 whitespace-pre-line">${escapeHtml(c.diagnostico || '—')}</p>
                </div>
                ${c.indicaciones ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Indicaciones</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(c.indicaciones)}</p>
                </div>` : ''}
                <div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block mb-1.5">Prescripción</span>
                    ${medsHtml}
                </div>
            </div>
        `;

        if (btnPdf) {
            if (c.url_receta_pdf) {
                btnPdf.href = c.url_receta_pdf;
                btnPdf.classList.remove('hidden');
            } else {
                btnPdf.classList.add('hidden');
            }
        }
        if (btnAbrir) {
            btnAbrir.href = c.url_atender;
            btnAbrir.querySelector('span').textContent = c.es_borrador ? 'Continuar Atención' : 'Abrir Ficha';
            btnAbrir.classList.remove('hidden');
        }

        modal.classList.remove('hidden');
        modal.classList.add('flex');
    }

    function cerrarModal() {
        if (!modal) return;
        modal.classList.add('hidden');
        modal.classList.remove('flex');
    }

    document.querySelectorAll('.btn-ver-consulta').forEach(btn => {
        btn.addEventListener('click', () => {
            const id = parseInt(btn.dataset.id, 10);
            const item = consultas.find(c => c.id === id);
            if (item) abrirModal(item);
        });
    });

    document.querySelectorAll('[data-close-det-cons]').forEach(btn => {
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
