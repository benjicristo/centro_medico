(function () {
    'use strict';

    const appEl = document.getElementById('consulta-atencion-app');
    if (!appEl) return;

    // Auto-colapsar el sidebar principal en tablet/desktop (>= 1024px), igual que Horarios de Atención
    const mainSidebar = document.getElementById('sidebar');
    if (mainSidebar && window.innerWidth >= 1024 && !mainSidebar.classList.contains('collapsed')) {
        mainSidebar.classList.add('collapsed');
    }

    const apiGuardar = appEl.dataset.apiGuardar || '';
    const soloLectura = appEl.dataset.soloLectura === '1';
    const medicoTieneFirma = appEl.dataset.medicoTieneFirma === '1';

    const csrfInput = appEl.querySelector('[name=csrfmiddlewaretoken]');
    const csrfToken = csrfInput ? csrfInput.value : '';

    const textareaAnamnesis = document.getElementById('campo-anamnesis');
    const evaRange = document.getElementById('eva-range');
    const evaHidden = document.getElementById('campo-eva');
    const evaBadge = document.getElementById('eva-valor-badge');
    const evaClearBtn = document.getElementById('btn-eva-limpiar');
    const evaButtons = document.querySelectorAll('.eva-btn');

    const recetaContainer = document.getElementById('receta-medicamentos-lista');
    const recetaVacio = document.getElementById('receta-vacio-msg');
    const btnAgregarMed = document.getElementById('btn-agregar-medicamento');

    const btnBorrador = document.getElementById('btn-guardar-borrador');
    const btnFinalizar = document.getElementById('btn-finalizar-consulta');
    const contPdfBtn = document.getElementById('contenedor-btn-pdf');

    let medicamentos = [];
    let historial = [];

    try {
        const medsEl = document.getElementById('receta-initial-data');
        if (medsEl && medsEl.textContent) medicamentos = JSON.parse(medsEl.textContent);
    } catch (e) {
        medicamentos = [];
    }

    try {
        const histEl = document.getElementById('historial-initial-data');
        if (histEl && histEl.textContent) historial = JSON.parse(histEl.textContent);
    } catch (e) {
        historial = [];
    }

    function escapeHtml(txt) {
        const div = document.createElement('div');
        div.textContent = txt == null ? '' : String(txt);
        return div.innerHTML;
    }

    function toast(icono, titulo, mensaje) {
        if (typeof Swal !== 'undefined') {
            Swal.fire({
                icon: icono,
                title: titulo,
                text: mensaje,
                confirmButtonColor: getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || '#0f766e',
            });
        } else {
            alert(titulo + ': ' + mensaje);
        }
    }

    // ---- Chips de síntomas rápidos ----
    document.querySelectorAll('.sintoma-chip').forEach((chip) => {
        chip.addEventListener('click', () => {
            if (soloLectura || !textareaAnamnesis) return;
            const sintoma = chip.dataset.sintoma || '';
            if (!sintoma) return;
            const actual = textareaAnamnesis.value.trim();
            if (!actual) {
                textareaAnamnesis.value = `Paciente refiere ${sintoma.toLowerCase()}.`;
            } else if (!actual.toLowerCase().includes(sintoma.toLowerCase())) {
                const sep = actual.endsWith('.') ? ' ' : ', ';
                textareaAnamnesis.value = `${actual}${sep}${sintoma.toLowerCase()}`;
            }
            textareaAnamnesis.focus();
        });
    });

    // ---- Escala EVA 1-10 ----
    function actualizarVistaEva(valor) {
        const num = valor !== '' && valor != null ? parseInt(valor, 10) : null;
        if (evaHidden) evaHidden.value = num ? String(num) : '';
        if (evaRange && num) evaRange.value = String(num);

        if (evaBadge) {
            if (!num) {
                evaBadge.textContent = 'Sin evaluar';
                evaBadge.className = 'consulta-badge-sin-triaje px-2.5 py-0.5 rounded-full text-[11px] font-bold consulta-num-tabular';
            } else if (num <= 3) {
                evaBadge.textContent = `EVA ${num}/10 · Leve`;
                evaBadge.className = 'consulta-badge-normal px-2.5 py-0.5 rounded-full text-[11px] font-black consulta-num-tabular';
            } else if (num <= 6) {
                evaBadge.textContent = `EVA ${num}/10 · Moderado`;
                evaBadge.className = 'consulta-badge-preferente px-2.5 py-0.5 rounded-full text-[11px] font-black consulta-num-tabular';
            } else {
                evaBadge.textContent = `EVA ${num}/10 · Severo`;
                evaBadge.className = 'consulta-badge-urgente px-2.5 py-0.5 rounded-full text-[11px] font-black consulta-num-tabular';
            }
        }

        evaButtons.forEach((btn) => {
            btn.classList.remove('activo-bajo', 'activo-medio', 'activo-alto');
            const v = parseInt(btn.dataset.eva, 10);
            if (num && v === num) {
                if (v <= 3) btn.classList.add('activo-bajo');
                else if (v <= 6) btn.classList.add('activo-medio');
                else btn.classList.add('activo-alto');
            }
        });
    }

    evaButtons.forEach((btn) => {
        btn.addEventListener('click', () => {
            if (soloLectura) return;
            actualizarVistaEva(btn.dataset.eva);
        });
    });

    if (evaRange) {
        evaRange.addEventListener('input', () => {
            if (soloLectura) return;
            actualizarVistaEva(evaRange.value);
        });
    }

    if (evaClearBtn) {
        evaClearBtn.addEventListener('click', () => {
            if (soloLectura) return;
            actualizarVistaEva('');
        });
    }

    if (evaHidden && evaHidden.value) {
        actualizarVistaEva(evaHidden.value);
    }

    // ---- Prescripción dinámica ----
    function leerFilasDesdeDom() {
        if (!recetaContainer) return [];
        const rows = recetaContainer.querySelectorAll('.receta-row-card');
        const lista = [];
        rows.forEach((row) => {
            lista.push({
                medicamento: row.querySelector('[data-field="medicamento"]').value.trim(),
                concentracion: row.querySelector('[data-field="concentracion"]').value.trim(),
                dosis: row.querySelector('[data-field="dosis"]').value.trim(),
                frecuencia: row.querySelector('[data-field="frecuencia"]').value.trim(),
                duracion: row.querySelector('[data-field="duracion"]').value.trim(),
                cantidad: row.querySelector('[data-field="cantidad"]').value.trim() || '1',
            });
        });
        return lista;
    }

    function renderMedicamentos() {
        if (!recetaContainer) return;
        if (recetaVacio) recetaVacio.classList.toggle('hidden', medicamentos.length > 0);
        const disAttr = soloLectura ? 'disabled' : '';

        recetaContainer.innerHTML = medicamentos.map((m, idx) => `
            <div class="receta-row-card p-3.5 space-y-2.5" data-idx="${idx}">
                <div class="flex items-center justify-between gap-2">
                    <span class="text-[11px] font-black uppercase tracking-wider text-primary">Medicamento #${idx + 1}</span>
                    ${soloLectura ? '' : `
                    <button type="button" class="btn-quitar-med text-rose-500 hover:text-rose-600 text-xs font-bold inline-flex items-center gap-1 cursor-pointer border-0 bg-transparent" data-idx="${idx}">
                        <i class="fa-solid fa-trash-can"></i>
                        <span>Quitar</span>
                    </button>`}
                </div>
                <div class="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
                    <div class="sm:col-span-5">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Medicamento *</label>
                        <input type="text" data-field="medicamento" ${disAttr} value="${escapeHtml(m.medicamento)}" placeholder="Ej. Paracetamol" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-medium">
                    </div>
                    <div class="sm:col-span-4">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Concentración / Pres.</label>
                        <input type="text" data-field="concentracion" ${disAttr} value="${escapeHtml(m.concentracion)}" placeholder="Ej. 500 mg comprimidos" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-medium">
                    </div>
                    <div class="sm:col-span-3">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Cantidad *</label>
                        <input type="number" min="1" max="999" data-field="cantidad" ${disAttr} value="${escapeHtml(m.cantidad || 1)}" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-bold consulta-num-tabular">
                    </div>
                    <div class="sm:col-span-4">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Dosis *</label>
                        <input type="text" data-field="dosis" ${disAttr} value="${escapeHtml(m.dosis)}" placeholder="Ej. 1 tableta" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-medium">
                    </div>
                    <div class="sm:col-span-4">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Frecuencia *</label>
                        <input type="text" data-field="frecuencia" ${disAttr} value="${escapeHtml(m.frecuencia)}" placeholder="Ej. Cada 8 horas" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-medium">
                    </div>
                    <div class="sm:col-span-4">
                        <label class="text-[10px] font-bold uppercase text-muted-custom block mb-1">Duración</label>
                        <input type="text" data-field="duracion" ${disAttr} value="${escapeHtml(m.duracion)}" placeholder="Ej. Por 5 días" class="consulta-campo-input w-full px-3 py-2 rounded-xl text-xs font-medium">
                    </div>
                </div>
            </div>
        `).join('');

        recetaContainer.querySelectorAll('.btn-quitar-med').forEach((btn) => {
            btn.addEventListener('click', () => {
                medicamentos = leerFilasDesdeDom();
                const i = parseInt(btn.dataset.idx, 10);
                medicamentos.splice(i, 1);
                renderMedicamentos();
            });
        });
    }

    if (btnAgregarMed) {
        btnAgregarMed.addEventListener('click', () => {
            if (soloLectura) return;
            medicamentos = leerFilasDesdeDom();
            medicamentos.push({
                medicamento: '',
                concentracion: '',
                dosis: '',
                frecuencia: '',
                duracion: '',
                cantidad: 1,
            });
            renderMedicamentos();
            const inputs = recetaContainer.querySelectorAll('[data-field="medicamento"]');
            if (inputs.length) inputs[inputs.length - 1].focus();
        });
    }

    renderMedicamentos();

    function buildRecetaPdfUrl(baseUrl) {
        if (!baseUrl) return '';
        const chk = document.getElementById('chk-receta-firma');
        if (!chk) return baseUrl;
        const sep = baseUrl.includes('?') ? '&' : '?';
        return `${baseUrl}${sep}firma=${chk.checked ? '1' : '0'}`;
    }

    function vincularCheckboxFirmaPdf() {
        const chk = document.getElementById('chk-receta-firma');
        const btnPdf = document.getElementById('btn-descargar-receta-pdf');
        if (!chk || !btnPdf) return;
        const sync = () => {
            const base = btnPdf.dataset.baseUrl || btnPdf.getAttribute('href').split('?')[0];
            btnPdf.href = buildRecetaPdfUrl(base);
        };
        chk.addEventListener('change', sync);
        sync();
    }

    function renderContenedorPdf(baseUrl) {
        if (!contPdfBtn || !baseUrl) return;
        const firmaControl = medicoTieneFirma
            ? `<label class="inline-flex items-center gap-2 px-3 py-2 rounded-xl border border-card bg-main/60 text-xs font-bold text-subtitle-custom cursor-pointer select-none">
                   <input type="checkbox" id="chk-receta-firma" checked class="w-4 h-4 rounded shrink-0 accent-primary cursor-pointer" style="position:static;margin:0;">
                   <span>Incluir firma digital</span>
               </label>`
            : `<span class="px-3 py-2 rounded-xl border border-card bg-main/60 text-[11px] font-semibold text-muted-custom inline-flex items-center gap-1.5">
                   <i class="fa-solid fa-pen-nib text-primary"></i> Firma manual al imprimir
               </span>`;
        contPdfBtn.innerHTML = `
            ${firmaControl}
            <a id="btn-descargar-receta-pdf" href="${escapeHtml(baseUrl)}" data-base-url="${escapeHtml(baseUrl)}" target="_blank" class="btn consulta-btn-pdf px-4 py-2.5 rounded-xl text-xs font-black uppercase tracking-wider inline-flex items-center gap-2 no-underline">
                <i class="fa-solid fa-file-pdf"></i>
                <span>Receta PDF</span>
            </a>
        `;
        vincularCheckboxFirmaPdf();
    }

    vincularCheckboxFirmaPdf();

    // ---- Guardar Borrador / Finalizar Atención ----
    async function enviarConsulta(esBorrador) {
        if (!apiGuardar) return;

        const payload = {
            es_borrador: esBorrador,
            motivo_consulta: (document.getElementById('campo-motivo') || {}).value || '',
            anamnesis: (document.getElementById('campo-anamnesis') || {}).value || '',
            escala_dolor_eva: (document.getElementById('campo-eva') || {}).value || '',
            examen_fisico: (document.getElementById('campo-examen') || {}).value || '',
            diagnostico: (document.getElementById('campo-diagnostico') || {}).value || '',
            indicaciones: (document.getElementById('campo-indicaciones') || {}).value || '',
            observaciones: (document.getElementById('campo-observaciones') || {}).value || '',
            indicaciones_receta: (document.getElementById('campo-indicaciones-receta') || {}).value || '',
            medicamentos: leerFilasDesdeDom(),
        };

        if (!esBorrador) {
            if (!payload.motivo_consulta.trim()) {
                toast('warning', 'Campo requerido', 'Debe registrar el motivo de consulta antes de finalizar.');
                return;
            }
            if (!payload.diagnostico.trim()) {
                toast('warning', 'Campo requerido', 'Debe registrar el diagnóstico clínico antes de finalizar.');
                return;
            }
            if (typeof Swal !== 'undefined') {
                const conf = await Swal.fire({
                    icon: 'question',
                    title: '¿Finalizar consulta médica?',
                    text: 'La cita pasará a estado Atendida y se notificará al paciente con su receta digital si corresponde.',
                    showCancelButton: true,
                    confirmButtonText: 'Sí, finalizar atención',
                    cancelButtonText: 'Seguir editando',
                    confirmButtonColor: getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || '#0f766e',
                });
                if (!conf.isConfirmed) return;
            }
        }

        const btnActivo = esBorrador ? btnBorrador : btnFinalizar;
        const txtOriginal = btnActivo ? btnActivo.innerHTML : '';
        if (btnBorrador) btnBorrador.disabled = true;
        if (btnFinalizar) btnFinalizar.disabled = true;
        if (btnActivo) btnActivo.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> <span>Guardando...</span>';

        try {
            const resp = await fetch(apiGuardar, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: JSON.stringify(payload),
            });
            const json = await resp.json();
            if (!resp.ok || !json.ok) {
                toast('error', 'No se pudo guardar', (json && json.mensaje) || 'Revise los campos ingresados.');
                return;
            }

            const data = json.data || {};
            if (contPdfBtn && data.url_receta_pdf) {
                renderContenedorPdf(data.url_receta_pdf);
            }

            if (esBorrador) {
                toast('success', 'Borrador guardado', json.mensaje);
            } else if (typeof Swal !== 'undefined') {
                const res = await Swal.fire({
                    icon: 'success',
                    title: 'Consulta finalizada',
                    text: json.mensaje,
                    showCancelButton: Boolean(data.url_receta_pdf),
                    confirmButtonText: 'Volver a la Consola',
                    cancelButtonText: 'Abrir Receta PDF',
                    confirmButtonColor: getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || '#0f766e',
                });
                if (res.dismiss === Swal.DismissReason.cancel && data.url_receta_pdf) {
                    window.open(buildRecetaPdfUrl(data.url_receta_pdf), '_blank');
                }
                window.location.href = data.url_consola || '/consulta/';
            } else {
                alert(json.mensaje);
                window.location.href = data.url_consola || '/consulta/';
            }
        } catch (err) {
            toast('error', 'Error de conexión', 'No fue posible comunicarse con el servidor.');
        } finally {
            if (btnBorrador) btnBorrador.disabled = false;
            if (btnFinalizar) btnFinalizar.disabled = false;
            if (btnActivo) btnActivo.innerHTML = txtOriginal;
        }
    }

    if (btnBorrador) btnBorrador.addEventListener('click', () => enviarConsulta(true));
    if (btnFinalizar) btnFinalizar.addEventListener('click', () => enviarConsulta(false));

    // ---- Modal de detalle del historial cronológico ----
    const modalHist = document.getElementById('modal-detalle-historial');
    const modalHistBody = document.getElementById('modal-detalle-historial-body');
    const modalHistTitulo = document.getElementById('modal-detalle-historial-titulo');
    const modalHistPdf = document.getElementById('modal-detalle-historial-pdf');
    const modalHistAbrir = document.getElementById('modal-detalle-historial-abrir');

    function renderBloqueTriajeHist(t) {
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

    function abrirModalHistorial(item) {
        if (!modalHist || !modalHistBody) return;
        if (modalHistTitulo) {
            const fichaTxt = item.ficha_label ? ` · ${item.ficha_label}` : '';
            const fechaTxt = item.fecha_humana || item.fecha || '';
            modalHistTitulo.textContent = `${item.servicio}${fichaTxt} · ${fechaTxt}`;
        }
        const medsHtml = (item.medicamentos && item.medicamentos.length)
            ? `<ul class="space-y-1.5 pl-0 list-none m-0">${item.medicamentos.map((m) =>
                `<li class="p-2.5 rounded-xl border border-card bg-main text-xs">
                    <strong class="text-title-custom">${escapeHtml(m.medicamento)}</strong>
                    ${m.concentracion ? `<span class="text-muted-custom">(${escapeHtml(m.concentracion)})</span>` : ''}
                    <div class="text-subtitle-custom mt-0.5">${escapeHtml(m.dosis)} · ${escapeHtml(m.frecuencia)}${m.duracion ? ' · ' + escapeHtml(m.duracion) : ''} (Cant: ${escapeHtml(m.cantidad)})</div>
                </li>`
              ).join('')}</ul>`
            : `<p class="text-xs text-muted-custom m-0">Sin medicamentos prescritos.</p>`;

        modalHistBody.innerHTML = `
            <div class="space-y-3 text-xs">
                <div class="flex flex-wrap gap-2 text-muted-custom">
                    <span><i class="fa-solid fa-user-md text-primary mr-1"></i>${escapeHtml(item.medico)}</span>
                    <span><i class="fa-solid fa-hashtag text-primary mr-1"></i>${escapeHtml(item.codigo_cita)}</span>
                    ${item.eva ? `<span class="font-bold text-primary">EVA ${escapeHtml(item.eva)}/10</span>` : ''}
                </div>
                ${renderBloqueTriajeHist(item.triaje)}
                <div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Motivo</span>
                    <p class="text-title-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(item.motivo || '—')}</p>
                </div>
                ${item.anamnesis ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Anamnesis</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(item.anamnesis)}</p>
                </div>` : ''}
                ${item.examen_fisico ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Examen Físico</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(item.examen_fisico)}</p>
                </div>` : ''}
                <div class="p-3 rounded-xl border border-card bg-main">
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Diagnóstico</span>
                    <p class="text-title-custom font-bold m-0 mt-0.5 whitespace-pre-line">${escapeHtml(item.diagnostico || '—')}</p>
                </div>
                ${item.indicaciones ? `<div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block">Indicaciones</span>
                    <p class="text-subtitle-custom m-0 mt-0.5 whitespace-pre-line">${escapeHtml(item.indicaciones)}</p>
                </div>` : ''}
                <div>
                    <span class="text-[10px] font-black uppercase text-muted-custom block mb-1.5">Prescripción</span>
                    ${medsHtml}
                </div>
            </div>
        `;
        if (modalHistPdf) {
            if (item.url_receta_pdf) {
                modalHistPdf.href = item.url_receta_pdf;
                modalHistPdf.classList.remove('hidden');
            } else {
                modalHistPdf.classList.add('hidden');
            }
        }
        if (modalHistAbrir) {
            if (item.url_atender && !item.es_actual) {
                modalHistAbrir.href = item.url_atender;
                modalHistAbrir.classList.remove('hidden');
            } else {
                modalHistAbrir.classList.add('hidden');
            }
        }
        modalHist.classList.remove('hidden');
        modalHist.classList.add('flex');
    }

    function cerrarModalHistorial() {
        if (!modalHist) return;
        modalHist.classList.add('hidden');
        modalHist.classList.remove('flex');
    }

    document.querySelectorAll('.btn-ver-historial-item').forEach((btn) => {
        btn.addEventListener('click', () => {
            const id = parseInt(btn.dataset.id, 10);
            const item = historial.find((h) => h.id === id);
            if (item) abrirModalHistorial(item);
        });
    });

    document.querySelectorAll('[data-close-hist-modal]').forEach((btn) => {
        btn.addEventListener('click', cerrarModalHistorial);
    });
    if (modalHist) {
        modalHist.addEventListener('click', (e) => {
            if (e.target === modalHist) cerrarModalHistorial();
        });
    }
})();
