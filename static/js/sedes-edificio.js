(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const contenedor = document.getElementById('edificio-editor-root');
        if (!contenedor) return;

        const torreEl = document.getElementById('edificio-torre');
        const subtituloModoEl = document.getElementById('edificio-subtitulo-modo');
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
        let modo = 'no'; // 'si' (multipiso) | 'no' (un solo nivel / mall / planta baja)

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
                    resumenEl.textContent = 'Seleccione al menos un nivel habilitado.';
                } else if (habilitados.length === 1) {
                    resumenEl.textContent = `1 nivel habilitado (${habilitados[0].nombre}) · ${totalSalas} sala(s) totales`;
                } else {
                    const nombres = habilitados.map(p => p.nombre).join(', ');
                    resumenEl.textContent = `${habilitados.length} niveles habilitados (${nombres}) · ${totalSalas} salas totales`;
                }
            }
        }

        function actualizarRadiosUI() {
            if (radioSi && radioNo) {
                radioSi.checked = (modo === 'si');
                radioNo.checked = (modo === 'no');
            }
            if (labelSi && labelNo) {
                if (modo === 'si') {
                    labelSi.classList.add('border-primary', 'bg-primary-rgba');
                    labelSi.classList.remove('border-card', 'bg-card');
                    labelNo.classList.remove('border-primary', 'bg-primary-rgba');
                    labelNo.classList.add('border-card', 'bg-card');
                } else {
                    labelNo.classList.add('border-primary', 'bg-primary-rgba');
                    labelNo.classList.remove('border-card', 'bg-card');
                    labelSi.classList.remove('border-primary', 'bg-primary-rgba');
                    labelSi.classList.add('border-card', 'bg-card');
                }
            }
            if (subtituloModoEl) {
                subtituloModoEl.textContent = modo === 'si'
                    ? 'Activa los pisos del establecimiento e indica cuántas salas o habitaciones tiene cada nivel.'
                    : '¿En qué piso o planta baja se encuentra? Usa (+) si está en un nivel superior y marca el círculo verde en tu piso.';
            }
        }

        function renderTorre() {
            if (!torreEl) return;
            actualizarRadiosUI();

            // Render de arriba hacia abajo (Piso más alto arriba, Planta Baja abajo)
            const desc = [...pisos].sort((a, b) => b.numero_piso - a.numero_piso);
            torreEl.innerHTML = desc.map(p => {
                const ocup = ocupadosEn(p.numero_piso);
                const minSalas = Math.max(ocup, 1);
                const activo = Boolean(p.habilitado);
                const bloqueContenido = activo
                    ? `
                        <div class="flex items-center gap-2 flex-wrap">
                            <input type="number"
                                   class="edificio-salas-input"
                                   data-piso-salas="${p.numero_piso}"
                                   min="${minSalas}"
                                   max="200"
                                   value="${Math.max(parseInt(p.cantidad_salas, 10) || 1, minSalas)}"
                                   aria-label="Cantidad de salas en ${p.nombre}">
                            <span class="text-xs font-bold text-title-custom">habitaciones / salas</span>
                        </div>
                        ${ocup > 0 ? `<span class="text-[10px] font-black text-primary bg-card px-2 py-0.5 rounded-full border border-primary/20 shrink-0">${ocup} en uso</span>` : ''}
                    `
                    : `<span class="text-[11px] font-semibold text-muted-custom italic">Nivel no utilizado por el establecimiento</span>`;

                return `
                    <div class="edificio-piso-fila">
                        <span class="edificio-piso-etiqueta ${activo ? 'text-title-custom' : 'text-muted-custom'}">${p.nombre}</span>
                        <div class="edificio-bloque ${activo ? 'activo' : 'inactivo'}">
                            ${bloqueContenido}
                        </div>
                        <div class="flex justify-center">
                            <button type="button"
                                    class="edificio-check-btn ${activo ? 'activo' : ''}"
                                    data-piso-toggle="${p.numero_piso}"
                                    title="${activo ? 'Nivel habilitado (clic para cambiar)' : 'Habilitar ' + p.nombre}">
                                <i class="fa-solid fa-check text-xs"></i>
                            </button>
                        </div>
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

        torreEl?.addEventListener('click', function (e) {
            const btn = e.target.closest('[data-piso-toggle]');
            if (!btn) return;
            const num = parseInt(btn.getAttribute('data-piso-toggle'), 10);
            const target = pisos.find(p => p.numero_piso === num);
            if (!target) return;

            if (modo === 'no') {
                // Un solo nivel activo (ej. local en un mall en Piso 1)
                if (target.habilitado) return;
                // Verificar que ningún otro piso con consultorios activos quede deshabilitado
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
                // Modo multipiso: toggle individual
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

        torreEl?.addEventListener('input', function (e) {
            const input = e.target.closest('[data-piso-salas]');
            if (!input) return;
            const num = parseInt(input.getAttribute('data-piso-salas'), 10);
            const target = pisos.find(p => p.numero_piso === num);
            if (!target) return;
            let val = parseInt(input.value, 10);
            if (isNaN(val) || val < 1) val = 1;
            if (val > 200) val = 200;
            target.cantidad_salas = val;
            sincronizarOcultos();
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
                    // Verificar que no haya múltiples pisos con consultorios activos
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
