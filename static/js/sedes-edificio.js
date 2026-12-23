(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const contenedor = document.getElementById('edificio-editor-root');
        if (!contenedor) return;

        const preseleccionado = contenedor.dataset.preseleccionado === 'true';
        const panelConfigEl = document.getElementById('edificio-panel-config');
        const panelUnNivelEl = document.getElementById('edificio-vista-un-nivel');
        const panelMultipisoEl = document.getElementById('edificio-vista-multipiso');
        const maquetaUnNivelEl = document.getElementById('edificio-maqueta-un-nivel');
        const maquetaMultipisoEl = document.getElementById('edificio-maqueta-multipiso');
        const errorEdificioEl = document.getElementById('error-edificio');

        const nivelActualLabelEl = document.getElementById('edificio-nivel-actual-label');
        const btnBajarEl = document.getElementById('btn-nivel-bajar');
        const btnSubirEl = document.getElementById('btn-nivel-subir');
        const btnIrPbEl = document.getElementById('btn-nivel-ir-pb');
        const salasDecEl = document.getElementById('btn-un-nivel-salas-dec');
        const salasIncEl = document.getElementById('btn-un-nivel-salas-inc');
        const salasInputEl = document.getElementById('input-un-nivel-salas');

        const btnAgregar = document.getElementById('btn-edificio-agregar-piso');
        const btnQuitar = document.getElementById('btn-edificio-quitar-piso');
        const resumenEl = document.getElementById('edificio-resumen');

        const inputJson = document.getElementById('id_pisos_config_json');
        const inputNumPisos = document.getElementById('id_numero_pisos');
        const inputTotalSalas = document.getElementById('id_total_salas');

        const radioNo = document.getElementById('radio-pb-only');
        const radioSi = document.getElementById('radio-con-pisos');
        const labelNo = document.getElementById('label-pb-only');
        const labelSi = document.getElementById('label-con-pisos');

        let pisos = [];
        let ocupacion = {};
        let modo = null; // null (aún no elige en creación) | 'no' (un solo nivel) | 'si' (varios pisos)

        try {
            const rawInit = document.getElementById('pisos-iniciales-data');
            if (rawInit) pisos = JSON.parse(rawInit.textContent) || [];
        } catch (e) {
            pisos = [];
        }
        try {
            const rawOcup = document.getElementById('ocupacion-pisos-data');
            if (rawOcup) ocupacion = JSON.parse(rawOcup.textContent) || {};
        } catch (e) {
            ocupacion = {};
        }

        if (!Array.isArray(pisos) || pisos.length === 0) {
            pisos = [{ numero_piso: 0, nombre: 'Planta Baja', habilitado: true, cantidad_salas: 4 }];
        }

        if (preseleccionado) {
            const habilitadosInit = pisos.filter(p => p.habilitado);
            modo = habilitadosInit.length > 1 ? 'si' : 'no';
        }

        function nombreNivel(num) {
            return num === 0 ? 'Planta Baja' : `Piso ${num}`;
        }

        function nombreCorto(num) {
            return num === 0 ? 'PB' : `Piso ${num}`;
        }

        function ocupadosEn(num) {
            return parseInt(ocupacion[String(num)] || ocupacion[num] || 0, 10) || 0;
        }

        function pisoActivoUnNivel() {
            return pisos.find(p => p.habilitado) || pisos[0];
        }

        function notificarBloqueo(msg) {
            if (typeof window.mostrarToast === 'function') {
                window.mostrarToast('warning', msg, 3200);
            }
        }

        function limpiarErrorModo() {
            if (errorEdificioEl) {
                errorEdificioEl.textContent = '';
                errorEdificioEl.classList.add('hidden');
            }
            labelNo?.classList.remove('error-ring');
            labelSi?.classList.remove('error-ring');
        }

        function sincronizarOcultos() {
            const ordenados = [...pisos].sort((a, b) => a.numero_piso - b.numero_piso);
            const habilitados = ordenados.filter(p => p.habilitado);
            const totalSalas = habilitados.reduce((acc, p) => acc + (parseInt(p.cantidad_salas, 10) || 0), 0);

            if (inputJson) inputJson.value = JSON.stringify(ordenados);
            if (inputNumPisos) inputNumPisos.value = Math.max(habilitados.length, 1);
            if (inputTotalSalas) inputTotalSalas.value = Math.max(totalSalas, 1);

            if (resumenEl) {
                if (habilitados.length === 0) {
                    resumenEl.textContent = 'Sin niveles activos';
                } else if (habilitados.length === 1) {
                    resumenEl.textContent = `${habilitados[0].nombre} · ${totalSalas} ${totalSalas === 1 ? 'sala' : 'salas'}`;
                } else {
                    resumenEl.textContent = `${habilitados.length} pisos activos · ${totalSalas} ${totalSalas === 1 ? 'sala' : 'salas'}`;
                }
            }
        }

        function renderCuartosSvg(cantidad, esPlantaBaja, maxVisible) {
            const lim = maxVisible || 6;
            const visibles = Math.min(cantidad, lim);
            let html = '';
            for (let i = 0; i < visibles; i++) {
                const clsEntrada = (esPlantaBaja && i === 0) ? ' entrada' : '';
                html += `<span class="edificio-cuarto-puerta${clsEntrada}"></span>`;
            }
            if (cantidad > lim) {
                html += `<span class="edificio-cuartos-extra">+${cantidad - lim}</span>`;
            }
            return `<div class="edificio-cuartos-grid" aria-hidden="true">${html}</div>`;
        }

        function construirEnvolturaEdificio(filasHtml, isSingleView) {
            const rowCls = isSingleView ? 'edificio-maqueta-row single-view' : 'edificio-maqueta-row';
            return `
                <div class="edificio-maqueta-shell">
                    <div class="${rowCls}" aria-hidden="true">
                        <span></span>
                        <div class="edificio-roof">
                            <span class="edificio-roof-cross"><i class="fa-solid fa-plus"></i></span>
                            <div class="edificio-roof-slab"></div>
                        </div>
                        ${isSingleView ? '' : '<span></span>'}
                    </div>
                    <div class="${rowCls}">
                        <span></span>
                        <div class="edificio-fachada">
                            ${filasHtml}
                        </div>
                        ${isSingleView ? '' : '<span></span>'}
                    </div>
                    <div class="${rowCls}" aria-hidden="true">
                        <span></span>
                        <div class="edificio-base-wrap">
                            <div class="edificio-ground-line"></div>
                        </div>
                        ${isSingleView ? '' : '<span></span>'}
                    </div>
                </div>
            `;
        }

        function renderVistaUnNivel() {
            if (!maquetaUnNivelEl) return;
            const activo = pisoActivoUnNivel();
            const numActivo = activo ? activo.numero_piso : 0;
            const ocupActivo = ocupadosEn(numActivo);
            const minSalas = Math.max(ocupActivo, 1);
            const cantSalas = Math.max(parseInt(activo && activo.cantidad_salas, 10) || 4, minSalas);
            const bloqueoMover = pisos.find(p => p.habilitado && ocupadosEn(p.numero_piso) > 0);

            // Actualizar panel lateral de controles
            if (nivelActualLabelEl) {
                nivelActualLabelEl.textContent = nombreNivel(numActivo);
            }
            if (btnBajarEl) {
                btnBajarEl.disabled = (numActivo <= 0 || Boolean(bloqueoMover));
            }
            if (btnSubirEl) {
                btnSubirEl.disabled = (numActivo >= 50 || Boolean(bloqueoMover));
            }
            if (btnIrPbEl) {
                btnIrPbEl.classList.toggle('hidden', numActivo === 0);
                btnIrPbEl.disabled = Boolean(bloqueoMover);
            }
            if (salasInputEl) {
                salasInputEl.min = String(minSalas);
                salasInputEl.value = String(cantSalas);
            }
            if (salasDecEl) {
                salasDecEl.disabled = (cantSalas <= minSalas);
            }
            if (salasIncEl) {
                salasIncEl.disabled = (cantSalas >= 200);
            }

            // Construir vista 2D: niveles 0..numActivo + 1 piso fantasma superior (solo visual, no se persiste)
            const topeVisual = Math.min(50, Math.max(numActivo + 1, 1));
            const filas = [];
            for (let n = topeVisual; n >= 0; n--) {
                const esActual = (n === numActivo);
                const esFantasma = (n > numActivo);
                const badgeUso = (esActual && ocupActivo > 0)
                    ? `<span class="text-[9px] font-black text-primary bg-primary-rgba px-1.5 py-0.5 rounded-full border border-primary/20">${ocupActivo} en uso</span>`
                    : '';

                let bloqueHtml = '';
                if (esActual) {
                    bloqueHtml = `
                        <div class="edificio-planta activa">
                            ${renderCuartosSvg(cantSalas, n === 0, 5)}
                            <span class="edificio-badge-aqui">
                                <i class="fa-solid fa-check text-[8px]"></i> Tu sede · ${cantSalas} ${cantSalas === 1 ? 'sala' : 'salas'}
                            </span>
                        </div>
                    `;
                } else {
                    const cls = esFantasma ? 'fantasma' : 'inactiva';
                    const txt = esFantasma ? `↑ Subir a ${nombreCorto(n)}` : `Mover a ${nombreCorto(n)}`;
                    const attr = bloqueoMover ? '' : `data-mover-piso="${n}" role="button" tabindex="0"`;
                    bloqueHtml = `
                        <div class="edificio-planta ${cls}" ${attr} aria-label="${txt}">
                            <span class="text-[10px] font-bold text-muted-custom">${txt}</span>
                        </div>
                    `;
                }

                filas.push(`
                    <div class="edificio-maqueta-row single-view">
                        <div class="edificio-piso-label">
                            <span class="edificio-piso-name ${esActual ? 'text-primary' : 'text-muted-custom'}">${nombreCorto(n)}</span>
                            ${badgeUso}
                        </div>
                        ${bloqueHtml}
                    </div>
                `);
            }

            // Envolver dentro de fachada alineada a 2 columnas sin romper las etiquetas laterales
            maquetaUnNivelEl.innerHTML = `
                <div class="edificio-maqueta-shell">
                    <div class="edificio-maqueta-row single-view" aria-hidden="true">
                        <span></span>
                        <div class="edificio-roof">
                            <span class="edificio-roof-cross"><i class="fa-solid fa-plus"></i></span>
                            <div class="edificio-roof-slab"></div>
                        </div>
                    </div>
                    <div class="edificio-fachada-outer" style="width:100%;max-width:390px;">
                        ${filas.map((filaHtml, idx) => {
                            const rTop = idx === 0 ? 'border-top:0;' : '';
                            return `<div class="relative">${filaHtml}</div>`;
                        }).join('')}
                    </div>
                    <div class="edificio-maqueta-row single-view" aria-hidden="true">
                        <span></span>
                        <div class="edificio-base-wrap">
                            <div class="edificio-ground-line"></div>
                        </div>
                    </div>
                </div>
            `;
        }

        function renderVistaMultipiso() {
            if (!maquetaMultipisoEl) return;
            const desc = [...pisos].sort((a, b) => b.numero_piso - a.numero_piso);

            const filasHtml = desc.map(p => {
                const ocup = ocupadosEn(p.numero_piso);
                const minSalas = Math.max(ocup, 1);
                const activo = Boolean(p.habilitado);
                const cant = Math.max(parseInt(p.cantidad_salas, 10) || 1, minSalas);
                const badgeUso = ocup > 0
                    ? `<span class="text-[9px] font-black text-primary bg-primary-rgba px-1.5 py-0.5 rounded-full border border-primary/20">${ocup} en uso</span>`
                    : '';

                const bloqueHtml = activo
                    ? `
                        <div class="edificio-planta activa">
                            <div class="flex items-center gap-2 min-w-0">
                                <div class="edificio-stepper">
                                    <button type="button"
                                            class="edificio-step-btn"
                                            data-piso-dec="${p.numero_piso}"
                                            ${cant <= minSalas ? 'disabled' : ''}
                                            aria-label="Restar sala en ${p.nombre}">−</button>
                                    <input type="number"
                                           class="edificio-salas-input"
                                           data-piso-salas="${p.numero_piso}"
                                           min="${minSalas}"
                                           max="200"
                                           value="${cant}"
                                           aria-label="Cantidad de salas en ${p.nombre}">
                                    <button type="button"
                                            class="edificio-step-btn"
                                            data-piso-inc="${p.numero_piso}"
                                            ${cant >= 200 ? 'disabled' : ''}
                                            aria-label="Sumar sala en ${p.nombre}">+</button>
                                </div>
                                <span class="text-[11px] font-bold text-title-custom whitespace-nowrap">${cant === 1 ? 'sala' : 'salas'}</span>
                            </div>
                            ${renderCuartosSvg(cant, p.numero_piso === 0, 5)}
                        </div>
                    `
                    : `
                        <div class="edificio-planta inactiva" data-piso-toggle="${p.numero_piso}" role="button" tabindex="0" aria-label="Activar ${p.nombre}">
                            <span class="text-[11px] font-semibold text-muted-custom italic">Sin uso — clic para activar</span>
                        </div>
                    `;

                return `
                    <div class="edificio-maqueta-row">
                        <div class="edificio-piso-label">
                            <span class="edificio-piso-name ${activo ? 'text-title-custom' : 'text-muted-custom'}">${nombreCorto(p.numero_piso)}</span>
                            ${badgeUso}
                        </div>
                        ${bloqueHtml}
                        <div class="flex justify-center">
                            <button type="button"
                                    class="edificio-check-btn ${activo ? 'activo' : ''}"
                                    data-piso-toggle="${p.numero_piso}"
                                    title="${activo ? p.nombre + ' habilitado (clic para cambiar)' : 'Activar ' + p.nombre}"
                                    aria-pressed="${activo ? 'true' : 'false'}">
                                <i class="fa-solid fa-check text-xs"></i>
                            </button>
                        </div>
                    </div>
                `;
            }).join('');

            maquetaMultipisoEl.innerHTML = `
                <div class="edificio-maqueta-shell">
                    <div class="edificio-maqueta-row" aria-hidden="true">
                        <span></span>
                        <div class="edificio-roof">
                            <span class="edificio-roof-cross"><i class="fa-solid fa-plus"></i></span>
                            <div class="edificio-roof-slab"></div>
                        </div>
                        <span></span>
                    </div>
                    <div class="w-full flex flex-col items-center gap-1.5 py-1">
                        ${filasHtml}
                    </div>
                    <div class="edificio-maqueta-row" aria-hidden="true">
                        <span></span>
                        <div class="edificio-base-wrap">
                            <div class="edificio-ground-line"></div>
                        </div>
                        <span></span>
                    </div>
                </div>
            `;

            if (btnQuitar) {
                const maxPiso = Math.max(...pisos.map(p => p.numero_piso));
                btnQuitar.disabled = (pisos.length <= 1 || ocupadosEn(maxPiso) > 0);
            }
        }

        function renderTodo(animarReveal) {
            if (radioSi && radioNo) {
                radioSi.checked = (modo === 'si');
                radioNo.checked = (modo === 'no');
            }
            labelNo?.classList.toggle('activo', modo === 'no');
            labelSi?.classList.toggle('activo', modo === 'si');

            if (!modo) {
                panelConfigEl?.classList.add('hidden');
                sincronizarOcultos();
                return;
            }

            if (panelConfigEl) {
                const estabaOculto = panelConfigEl.classList.contains('hidden');
                panelConfigEl.classList.remove('hidden');
                if (animarReveal || estabaOculto) {
                    panelConfigEl.classList.remove('edificio-reveal-anim');
                    void panelConfigEl.offsetWidth;
                    panelConfigEl.classList.add('edificio-reveal-anim');
                }
            }

            panelUnNivelEl?.classList.toggle('hidden', modo !== 'no');
            panelMultipisoEl?.classList.toggle('hidden', modo !== 'si');

            if (modo === 'no') {
                renderVistaUnNivel();
            } else {
                renderVistaMultipiso();
            }

            sincronizarOcultos();
        }

        function moverUnNivelA(numDestino) {
            const targetNum = Math.max(0, Math.min(50, parseInt(numDestino, 10) || 0));
            const bloqueado = pisos.find(p => p.numero_piso !== targetNum && p.habilitado && ocupadosEn(p.numero_piso) > 0);
            if (bloqueado) {
                notificarBloqueo(`${bloqueado.nombre} tiene consultorios activos y no se puede mover.`);
                return;
            }
            const actual = pisoActivoUnNivel();
            const salas = Math.max(parseInt(actual && actual.cantidad_salas, 10) || 4, ocupadosEn(targetNum), 1);

            const nuevos = [];
            for (let i = 0; i <= targetNum; i++) {
                nuevos.push({
                    numero_piso: i,
                    nombre: nombreNivel(i),
                    habilitado: (i === targetNum),
                    cantidad_salas: (i === targetNum) ? salas : 0,
                });
            }
            pisos = nuevos;
            renderTodo(false);
        }

        function ajustarSalas(num, delta) {
            const target = pisos.find(p => p.numero_piso === num);
            if (!target || !target.habilitado) return;
            const minSalas = Math.max(ocupadosEn(num), 1);
            const actual = Math.max(parseInt(target.cantidad_salas, 10) || minSalas, minSalas);
            const nuevo = Math.min(200, Math.max(minSalas, actual + delta));
            if (nuevo !== target.cantidad_salas) {
                target.cantidad_salas = nuevo;
                renderTodo(false);
            }
        }

        // Selección de modo en Paso 1
        [radioNo, radioSi].forEach(r => {
            r?.addEventListener('change', function () {
                const nuevoModo = this.value === 'si' ? 'si' : 'no';
                limpiarErrorModo();

                if (nuevoModo === 'no') {
                    const pisosConCons = pisos.filter(p => ocupadosEn(p.numero_piso) > 0);
                    if (pisosConCons.length > 1) {
                        notificarBloqueo('Hay consultorios activos en varios pisos; mantenga la opción Varios pisos.');
                        renderTodo(false);
                        return;
                    }
                    modo = 'no';
                    const mantener = pisosConCons[0] || pisos.find(p => p.habilitado) || pisos[0];
                    const salas = Math.max(mantener.cantidad_salas || 4, ocupadosEn(mantener.numero_piso), 1);
                    const nuevos = [];
                    for (let i = 0; i <= mantener.numero_piso; i++) {
                        nuevos.push({
                            numero_piso: i,
                            nombre: nombreNivel(i),
                            habilitado: (i === mantener.numero_piso),
                            cantidad_salas: (i === mantener.numero_piso) ? salas : 0,
                        });
                    }
                    pisos = nuevos;
                } else {
                    modo = 'si';
                    if (pisos.length < 2) {
                        pisos.push({
                            numero_piso: 1,
                            nombre: 'Piso 1',
                            habilitado: true,
                            cantidad_salas: 2,
                        });
                    }
                    pisos.forEach(p => {
                        if (!p.habilitado) {
                            p.habilitado = true;
                            p.cantidad_salas = Math.max(parseInt(p.cantidad_salas, 10) || 2, ocupadosEn(p.numero_piso), 1);
                        }
                    });
                }
                renderTodo(true);
            });
        });

        // Eventos modo Un solo nivel
        btnBajarEl?.addEventListener('click', () => {
            const actual = pisoActivoUnNivel();
            if (actual && actual.numero_piso > 0) moverUnNivelA(actual.numero_piso - 1);
        });
        btnSubirEl?.addEventListener('click', () => {
            const actual = pisoActivoUnNivel();
            if (actual && actual.numero_piso < 50) moverUnNivelA(actual.numero_piso + 1);
        });
        btnIrPbEl?.addEventListener('click', () => moverUnNivelA(0));

        salasDecEl?.addEventListener('click', () => {
            const actual = pisoActivoUnNivel();
            if (actual) ajustarSalas(actual.numero_piso, -1);
        });
        salasIncEl?.addEventListener('click', () => {
            const actual = pisoActivoUnNivel();
            if (actual) ajustarSalas(actual.numero_piso, 1);
        });
        salasInputEl?.addEventListener('change', function () {
            const actual = pisoActivoUnNivel();
            if (!actual) return;
            const minSalas = Math.max(ocupadosEn(actual.numero_piso), 1);
            let val = parseInt(this.value, 10);
            if (isNaN(val) || val < minSalas) val = minSalas;
            if (val > 200) val = 200;
            actual.cantidad_salas = val;
            renderTodo(false);
        });
        maquetaUnNivelEl?.addEventListener('click', (e) => {
            const target = e.target.closest('[data-mover-piso]');
            if (target) moverUnNivelA(target.getAttribute('data-mover-piso'));
        });

        // Eventos modo Varios pisos
        maquetaMultipisoEl?.addEventListener('click', (e) => {
            const btnDec = e.target.closest('[data-piso-dec]');
            if (btnDec) {
                ajustarSalas(parseInt(btnDec.getAttribute('data-piso-dec'), 10), -1);
                return;
            }
            const btnInc = e.target.closest('[data-piso-inc]');
            if (btnInc) {
                ajustarSalas(parseInt(btnInc.getAttribute('data-piso-inc'), 10), 1);
                return;
            }
            const btnToggle = e.target.closest('[data-piso-toggle]');
            if (!btnToggle) return;
            const num = parseInt(btnToggle.getAttribute('data-piso-toggle'), 10);
            const target = pisos.find(p => p.numero_piso === num);
            if (!target) return;

            if (target.habilitado) {
                if (ocupadosEn(num) > 0) {
                    notificarBloqueo(`${target.nombre} tiene consultorios activos y no puede deshabilitarse.`);
                    return;
                }
                const otros = pisos.filter(p => p.habilitado && p.numero_piso !== num);
                if (otros.length === 0) {
                    notificarBloqueo('Debe mantener al menos un nivel habilitado.');
                    return;
                }
                target.habilitado = false;
                target.cantidad_salas = 0;
            } else {
                target.habilitado = true;
                target.cantidad_salas = Math.max(parseInt(target.cantidad_salas, 10) || 2, ocupadosEn(num), 1);
            }
            renderTodo(false);
        });

        maquetaMultipisoEl?.addEventListener('change', (e) => {
            const input = e.target.closest('[data-piso-salas]');
            if (!input) return;
            const num = parseInt(input.getAttribute('data-piso-salas'), 10);
            const target = pisos.find(p => p.numero_piso === num);
            if (!target) return;
            const minSalas = Math.max(ocupadosEn(num), 1);
            let val = parseInt(input.value, 10);
            if (isNaN(val) || val < minSalas) val = minSalas;
            if (val > 200) val = 200;
            target.cantidad_salas = val;
            renderTodo(false);
        });

        btnAgregar?.addEventListener('click', () => {
            const maxPiso = pisos.length ? Math.max(...pisos.map(p => p.numero_piso)) : -1;
            const nuevoNum = maxPiso + 1;
            if (nuevoNum > 50) return;
            pisos.push({
                numero_piso: nuevoNum,
                nombre: nombreNivel(nuevoNum),
                habilitado: true,
                cantidad_salas: 2,
            });
            renderTodo(false);
        });

        btnQuitar?.addEventListener('click', () => {
            if (pisos.length <= 1) return;
            const maxPiso = Math.max(...pisos.map(p => p.numero_piso));
            if (ocupadosEn(maxPiso) > 0) {
                notificarBloqueo(`${nombreNivel(maxPiso)} tiene consultorios activos y no se puede quitar.`);
                return;
            }
            const restantes = pisos.filter(p => p.numero_piso !== maxPiso);
            if (!restantes.some(p => p.habilitado)) {
                restantes[restantes.length - 1].habilitado = true;
                restantes[restantes.length - 1].cantidad_salas = Math.max(restantes[restantes.length - 1].cantidad_salas || 2, 1);
            }
            pisos = restantes;
            renderTodo(false);
        });

        // Validación al enviar formulario si no eligió tipo de establecimiento
        const form = document.getElementById('clinic-form');
        form?.addEventListener('submit', function (e) {
            if (!modo) {
                e.preventDefault();
                e.stopImmediatePropagation();
                if (errorEdificioEl) {
                    errorEdificioEl.textContent = 'Elige primero si tu establecimiento tiene un solo nivel o varios pisos.';
                    errorEdificioEl.classList.remove('hidden');
                }
                labelNo?.classList.add('error-ring');
                labelSi?.classList.add('error-ring');
                contenedor.scrollIntoView({ behavior: 'smooth', block: 'center' });
                return;
            }
            sincronizarOcultos();
        });

        renderTodo(false);
    });
})();
