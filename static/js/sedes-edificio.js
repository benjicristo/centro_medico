(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const contenedor = document.getElementById('edificio-editor-root');
        if (!contenedor) return;

        const torreEl = document.getElementById('edificio-torre');
        const resumenEl = document.getElementById('edificio-resumen');
        const btnAgregar = document.getElementById('btn-edificio-agregar-piso');
        const btnQuitar = document.getElementById('btn-edificio-quitar-piso');
        const inputJson = document.getElementById('id_pisos_config_json');
        const inputNumPisos = document.getElementById('id_numero_pisos');
        const inputTotalSalas = document.getElementById('id_total_salas');
        const radioNo = document.getElementById('radio-pb-only');
        const radioSi = document.getElementById('radio-con-pisos');
        const labelNo = document.getElementById('label-pb-only');
        const labelSi = document.getElementById('label-con-pisos');

        let pisos = [];
        let ocupacion = {};
        let modo = 'no'; // 'si' (multipiso) | 'no' (un solo nivel)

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

        const habilitadosInit = pisos.filter(p => p.habilitado);
        modo = habilitadosInit.length > 1 ? 'si' : 'no';

        function nombreNivel(num) {
            return num === 0 ? 'Planta Baja' : `Piso ${num}`;
        }

        function codigoNivel(num) {
            return num === 0 ? 'PB' : `P${num}`;
        }

        function ocupadosEn(num) {
            return parseInt(ocupacion[String(num)] || ocupacion[num] || 0, 10) || 0;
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
                    resumenEl.textContent = `1 nivel · ${totalSalas} ${totalSalas === 1 ? 'sala' : 'salas'}`;
                } else {
                    resumenEl.textContent = `${habilitados.length} pisos · ${totalSalas} ${totalSalas === 1 ? 'sala' : 'salas'}`;
                }
            }
        }

        function actualizarRadiosUI() {
            if (radioSi && radioNo) {
                radioSi.checked = (modo === 'si');
                radioNo.checked = (modo === 'no');
            }
            if (labelSi && labelNo) {
                labelSi.classList.toggle('activo', modo === 'si');
                labelNo.classList.toggle('activo', modo === 'no');
            }
        }

        function renderCuadrosSalas(cantidad) {
            const maxVisible = 8;
            const visibles = Math.min(cantidad, maxVisible);
            let html = '';
            for (let i = 0; i < visibles; i++) {
                html += '<span class="edificio-sala-cuadro"></span>';
            }
            if (cantidad > maxVisible) {
                html += `<span class="edificio-sala-extra">+${cantidad - maxVisible}</span>`;
            }
            return `<div class="edificio-salas-bloques" aria-hidden="true">${html}</div>`;
        }

        function renderTorre() {
            if (!torreEl) return;
            actualizarRadiosUI();

            // De arriba hacia abajo (piso más alto arriba, Planta Baja abajo)
            const desc = [...pisos].sort((a, b) => b.numero_piso - a.numero_piso);
            torreEl.innerHTML = desc.map(p => {
                const ocup = ocupadosEn(p.numero_piso);
                const minSalas = Math.max(ocup, 1);
                const activo = Boolean(p.habilitado);
                const cant = Math.max(parseInt(p.cantidad_salas, 10) || 1, minSalas);
                const badgeUso = ocup > 0
                    ? `<span class="text-[10px] font-black text-primary bg-primary-rgba px-2 py-0.5 rounded-full border border-primary/20 shrink-0">${ocup} en uso</span>`
                    : '';

                const izquierda = `
                    <button type="button"
                            class="edificio-nivel-btn"
                            data-piso-toggle="${p.numero_piso}"
                            title="${activo ? 'Desactivar ' + p.nombre : 'Activar ' + p.nombre}">
                        <span class="edificio-nivel-badge">${codigoNivel(p.numero_piso)}</span>
                        <span class="flex flex-col min-w-0">
                            <span class="text-xs font-black ${activo ? 'text-title-custom' : 'text-muted-custom'} leading-tight">${p.nombre}</span>
                            ${activo
                                ? `<span class="text-[10px] font-semibold text-muted-custom leading-tight">${cant === 1 ? '1 sala / cuarto' : cant + ' salas / cuartos'}</span>`
                                : `<span class="text-[10px] font-semibold text-muted-custom leading-tight">Inactivo</span>`}
                        </span>
                        ${badgeUso}
                    </button>
                `;

                const derecha = activo
                    ? `
                        <div class="flex items-center gap-3 ml-auto">
                            ${renderCuadrosSalas(cant)}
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
                        </div>
                    `
                    : `
                        <button type="button" class="edificio-activar-cta ml-auto" data-piso-toggle="${p.numero_piso}">
                            Tocar para activar
                        </button>
                    `;

                return `
                    <div class="edificio-piso-fila ${activo ? 'activo' : 'inactivo'}">
                        ${izquierda}
                        ${derecha}
                    </div>
                `;
            }).join('');

            if (btnQuitar) {
                const maxPiso = Math.max(...pisos.map(p => p.numero_piso));
                btnQuitar.disabled = (pisos.length <= 1 || ocupadosEn(maxPiso) > 0);
            }

            sincronizarOcultos();
        }

        function notificarBloqueo(msg) {
            if (typeof window.mostrarToast === 'function') {
                window.mostrarToast('warning', msg, 3200);
            }
        }

        function ajustarSalas(num, delta) {
            const target = pisos.find(p => p.numero_piso === num);
            if (!target || !target.habilitado) return;
            const minSalas = Math.max(ocupadosEn(num), 1);
            const actual = Math.max(parseInt(target.cantidad_salas, 10) || minSalas, minSalas);
            const nuevo = Math.min(200, Math.max(minSalas, actual + delta));
            if (nuevo !== target.cantidad_salas) {
                target.cantidad_salas = nuevo;
                renderTorre();
            }
        }

        torreEl?.addEventListener('click', function (e) {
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

            const btn = e.target.closest('[data-piso-toggle]');
            if (!btn) return;
            const num = parseInt(btn.getAttribute('data-piso-toggle'), 10);
            const target = pisos.find(p => p.numero_piso === num);
            if (!target) return;

            if (modo === 'no') {
                if (target.habilitado) return;
                const bloqueado = pisos.find(p => p.numero_piso !== num && p.habilitado && ocupadosEn(p.numero_piso) > 0);
                if (bloqueado) {
                    notificarBloqueo(`${bloqueado.nombre} tiene consultorios activos y no puede deshabilitarse.`);
                    return;
                }
                const salasPrevias = (pisos.find(p => p.habilitado)?.cantidad_salas) || 4;
                pisos.forEach(p => {
                    p.habilitado = (p.numero_piso === num);
                    p.cantidad_salas = p.habilitado ? Math.max(parseInt(salasPrevias, 10) || 4, ocupadosEn(num), 1) : 0;
                });
            } else {
                if (target.habilitado) {
                    if (ocupadosEn(num) > 0) {
                        notificarBloqueo(`${target.nombre} tiene consultorios activos y no puede deshabilitarse.`);
                        return;
                    }
                    const otrosActivos = pisos.filter(p => p.habilitado && p.numero_piso !== num);
                    if (otrosActivos.length === 0) {
                        notificarBloqueo('Debe mantener al menos un nivel habilitado.');
                        return;
                    }
                    target.habilitado = false;
                    target.cantidad_salas = 0;
                } else {
                    target.habilitado = true;
                    target.cantidad_salas = Math.max(parseInt(target.cantidad_salas, 10) || 2, ocupadosEn(num), 1);
                }
            }
            renderTorre();
        });

        torreEl?.addEventListener('change', function (e) {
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
            renderTorre();
        });

        btnAgregar?.addEventListener('click', function () {
            const maxPiso = pisos.length ? Math.max(...pisos.map(p => p.numero_piso)) : -1;
            const nuevoNum = maxPiso + 1;
            if (nuevoNum > 50) return;
            pisos.push({
                numero_piso: nuevoNum,
                nombre: nombreNivel(nuevoNum),
                habilitado: modo === 'si',
                cantidad_salas: modo === 'si' ? 2 : 0,
            });
            renderTorre();
        });

        btnQuitar?.addEventListener('click', function () {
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
            renderTorre();
        });

        [radioNo, radioSi].forEach(r => {
            r?.addEventListener('change', function () {
                const nuevoModo = this.value === 'si' ? 'si' : 'no';
                if (nuevoModo === 'no') {
                    const pisosConCons = pisos.filter(p => ocupadosEn(p.numero_piso) > 0);
                    if (pisosConCons.length > 1) {
                        notificarBloqueo('Hay consultorios activos en varios pisos; mantenga el modo multipiso.');
                        actualizarRadiosUI();
                        return;
                    }
                    modo = 'no';
                    const mantener = pisosConCons[0] || pisos.find(p => p.habilitado) || pisos[0];
                    const salas = Math.max(mantener.cantidad_salas || 4, ocupadosEn(mantener.numero_piso), 1);
                    pisos.forEach(p => {
                        p.habilitado = (p.numero_piso === mantener.numero_piso);
                        p.cantidad_salas = p.habilitado ? salas : 0;
                    });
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
                renderTorre();
            });
        });

        const form = document.getElementById('clinic-form');
        form?.addEventListener('submit', function () {
            sincronizarOcultos();
        });

        renderTorre();
    });
})();
