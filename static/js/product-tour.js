(function () {
    'use strict';

    const cfgEl = document.getElementById('cm-tour-config');
    if (!cfgEl) return;

    let cfg = {};
    try {
        cfg = JSON.parse(cfgEl.textContent || '{}') || {};
    } catch (e) {
        cfg = {};
    }

    const storageKey = `cm-tours-${cfg.user_id || 'anon'}`;

    function getLocalState() {
        try {
            return JSON.parse(localStorage.getItem(storageKey) || '{}') || {};
        } catch (e) {
            return {};
        }
    }

    function setLocalCompleted(tourId) {
        try {
            const st = getLocalState();
            st.completed = st.completed || {};
            st.completed[tourId] = true;
            localStorage.setItem(storageKey, JSON.stringify(st));
        } catch (e) {}
    }

    function isTourCompleted(tourId) {
        const srv = cfg.tours_completados || {};
        const loc = (getLocalState().completed) || {};
        return Boolean(srv[tourId] || loc[tourId]);
    }

    function getCsrfToken() {
        const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        if (m) return decodeURIComponent(m[1]);
        const inp = document.querySelector('[name=csrfmiddlewaretoken]');
        return inp ? inp.value : '';
    }

    async function guardarEstadoServidor(payload) {
        if (!cfg.api_url) return;
        try {
            await fetch(cfg.api_url, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: JSON.stringify(payload),
            });
        } catch (e) {
            // Respaldo local ya guardado si no hay red
        }
    }

    function detectarTourId() {
        const p = window.location.pathname || '/';
        if (p === '/dashboard/' || p === '/dashboard') return 'dashboard';
        if (p.startsWith('/clinica/sedes')) return 'sedes';
        if (p.startsWith('/clinica/consultorios')) return 'consultorios';
        if (p.startsWith('/clinica/agenda/sala-espera')) return 'sala_espera';
        if (p.startsWith('/clinica/agenda')) return 'agenda';
        if (p.startsWith('/triaje')) return 'triaje';
        if (p.startsWith('/consulta')) return 'consulta';
        if (p.startsWith('/medicos/')) return 'plantel';
        if (p.startsWith('/usuarios/gestion') || p.startsWith('/usuarios/pacientes') || p.startsWith('/usuarios/roles')) return 'personal';
        if (p.startsWith('/clinica/reportes/configuracion') || p.startsWith('/clinica/ticket/configuracion') || p.startsWith('/auditoria') || p.startsWith('/respaldos')) return 'configuracion';
        return null;
    }

    const TOURS = {
        dashboard: {
            nombre: 'Panel Principal',
            pasos: [
                {
                    titulo: 'Menú organizado por flujo',
                    texto: 'Tu menú lateral ahora está dividido en 3 bloques claros: Atención Diaria, Gestión Clínica y Estructura y Sistema.',
                    selector: '[data-tour="nav-dashboard"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Atención Diaria',
                    texto: 'Sigue el orden real del paciente: primero Agenda Médica y Sala de Espera, luego Enfermería y Triaje, y finalmente Consulta Externa.',
                    selector: '[data-tour="nav-agenda"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Gestión Clínica',
                    texto: 'Desde aquí administras Personal, Pacientes y el Plantel Médico (en orden: Especialidades → Horarios → Turnos).',
                    selector: '[data-tour="nav-plantel"], [data-tour="nav-personal"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Instalaciones y Sistema',
                    texto: 'Configura tus Sedes y Clínicas, Consultorios, Membretes de Reportes, Fichas Térmicas, Bitácora y Copias de Seguridad.',
                    selector: '[data-tour="nav-instalaciones"], [data-tour="nav-config"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Establecimiento Activo',
                    texto: 'Verifica en qué sede estás trabajando o cambia rápidamente entre tu sede principal y sub-sedes.',
                    selector: '[data-tour="sede-card"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Ayuda interactiva siempre a mano',
                    texto: 'Pulsa este botón (?) en cualquier módulo para ver una guía rápida, o revisa todas las guías en Ajustes → Guía y Tutoriales.',
                    selector: '[data-tour="topbar-help"]',
                },
                {
                    titulo: 'Notificaciones y Apariencia',
                    texto: 'Aquí tienes tus avisos en tiempo real y el selector de paleta de colores y modo claro/oscuro.',
                    selector: '[data-tour="topbar-palette"]',
                },
            ],
        },
        sedes: {
            nombre: 'Sedes y Clínicas',
            pasos: [
                {
                    titulo: 'Gestiona tu red de sedes',
                    texto: 'Aquí registras tu establecimiento principal y todas tus sub-sedes. Usa la vista de organigrama o tarjetas para explorarlas.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
                {
                    titulo: 'Registrar Nueva Sede',
                    texto: 'Al crear una sede primero ubicas el pin en el mapa para autocompletar la dirección y luego eliges si tiene un solo nivel o varios pisos en 2D.',
                    selector: '[data-bs-target="#sedeFormModal"]',
                },
                {
                    titulo: 'Organigrama de Sedes',
                    texto: 'Visualiza qué sede es la Matriz y cuáles son Sub-sedes, y accede a editar, desactivar o restaurar desde la papelera.',
                    selector: '#sedes-tree-view, #sedes-grid-view',
                },
            ],
        },
        consultorios: {
            nombre: 'Consultorios y Salas',
            pasos: [
                {
                    titulo: 'Espacios físicos por piso',
                    texto: 'Aquí organizas los consultorios y salas de cada piso según la estructura 2D definida en Sedes y Clínicas.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
                {
                    titulo: 'Gestión visual del plano',
                    texto: 'Puedes crear consultorios en cada espacio libre, personalizar su tipo de uso y arrastrar bloques entre pisos con capacidad disponible.',
                    selector: '#plano-pisos-container, main .rounded-\\[28px\\], main .bg-card',
                },
                {
                    titulo: '¿Necesitas ayuda luego?',
                    texto: 'Usa el botón (?) en cualquier momento para repetir esta guía o revisar el checklist en Ajustes → Guía y Tutoriales.',
                    selector: '[data-tour="topbar-help"]',
                },
            ],
        },
        personal: {
            nombre: 'Personal y Pacientes',
            pasos: [
                {
                    titulo: 'Gestión de usuarios y pacientes',
                    texto: 'Administra cuentas del personal clínico (médicos, enfermería, recepción), sus roles de acceso y el directorio de pacientes.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
                {
                    titulo: 'Menú de Personal y Pacientes',
                    texto: 'Cambia rápidamente entre Personal de Salud, Pacientes y Roles y Accesos desde este bloque.',
                    selector: '[data-tour="nav-personal"]',
                    enSidebar: true,
                },
            ],
        },
        plantel: {
            nombre: 'Plantel Médico',
            pasos: [
                {
                    titulo: 'Orden recomendado de configuración',
                    texto: 'Para que un médico aparezca al agendar citas sigue siempre este orden: 1) Especialidades → 2) Horarios de Atención → 3) Turnos Médicos.',
                    selector: '[data-tour="nav-plantel"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Configura y asigna',
                    texto: 'Usa las herramientas de esta pantalla para mantener actualizados los servicios, bloques horarios y consultorios asignados.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
            ],
        },
        agenda: {
            nombre: 'Agenda y Emisión de Fichas',
            pasos: [
                {
                    titulo: 'Emisión de fichas médicas',
                    texto: 'Desde aquí agendas citas seleccionando especialidad, médico y horario disponible (solo aparecen médicos con agenda activa).',
                    selector: '.hope-welcome-banner, h1, h2',
                },
                {
                    titulo: 'Siguiente paso: Sala de Espera',
                    texto: 'Una vez emitida la ficha, gestiónala en tiempo real en Sala de Espera de Hoy.',
                    selector: '[data-tour="nav-agenda"]',
                    enSidebar: true,
                },
            ],
        },
        sala_espera: {
            nombre: 'Sala de Espera y Pantalla TV',
            pasos: [
                {
                    titulo: 'Flujo limpio sin datos clínicos',
                    texto: 'Recepción deriva citas a Enfermería; Enfermería evalúa en Triaje; y el Médico llama a Consultorio. La Pantalla TV solo guía turnos sin exponer signos vitales.',
                    selector: '#sala-espera-tablero, .hope-welcome-banner',
                },
                {
                    titulo: 'Modo Pantalla TV',
                    texto: 'Abre el tablero en pantalla completa con sonido de llamado sincronizado por WebSockets en tiempo real.',
                    selector: '#btn-modo-tv',
                },
                {
                    titulo: 'Botón de acción principal',
                    texto: 'Para Recepción envía la siguiente ficha a Enfermería; para Médico o Admin llama a la siguiente ficha ya triada a consultorio.',
                    selector: '#btn-llamar-siguiente',
                },
            ],
        },
        triaje: {
            nombre: 'Enfermería y Triaje Difuso',
            pasos: [
                {
                    titulo: 'Estación de Triaje',
                    texto: 'Aquí llegan los pacientes derivados desde Recepción. Evalúa sus 6 signos vitales para priorizarlos con el motor difuso Mamdani.',
                    selector: '#triaje-app, .hope-welcome-banner',
                },
                {
                    titulo: 'Historial de Triajes',
                    texto: 'Consulta el registro paginado de evaluaciones anteriores desde el submenú Enfermería y Triaje.',
                    selector: '[data-tour="nav-triaje"]',
                    enSidebar: true,
                },
            ],
        },
        consulta: {
            nombre: 'Consulta Externa',
            pasos: [
                {
                    titulo: 'Cola de Atención',
                    texto: 'Visualiza tus pacientes priorizados en calendario por día, semana, mes o año. Los pacientes en atención o borrador se destacan solo con borde.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
                {
                    titulo: 'Historial de Consultas',
                    texto: 'Accede a las atenciones finalizadas, revisa fichas anteriores y descarga la Receta Digital PDF con o sin firma digital.',
                    selector: '[data-tour="nav-consulta"]',
                    enSidebar: true,
                },
            ],
        },
        configuracion: {
            nombre: 'Configuración del Sistema',
            pasos: [
                {
                    titulo: 'Ajustes institucionales',
                    texto: 'Aquí personalizas el membrete de reportes PDF y recetas, la ficha térmica de atención, la bitácora de auditoría y las copias de seguridad.',
                    selector: '[data-tour="nav-config"]',
                    enSidebar: true,
                },
                {
                    titulo: 'Recuerda guardar tus cambios',
                    texto: 'Cada modificación que realices en el membrete o el ticket se refleja automáticamente en las recetas PDF y fichas impresas.',
                    selector: '.hope-welcome-banner, h1, h2',
                },
            ],
        },
    };

    let tourActivo = null;
    let pasosActivos = [];
    let pasoIdx = 0;
    let elBackdrop = null;
    let elSpotlight = null;
    let elPopover = null;
    let sidebarEstabaColapsado = false;
    let sidebarEstabaMobileAbierto = false;
    let sidebarTocado = false;
    let targetActual = null;
    let positionTimer = null;
    let rafHandle = null;

    function esVisible(el) {
        if (!el) return false;
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden' || parseFloat(style.opacity) === 0) return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0;
    }

    function resolverElemento(selector) {
        if (!selector) return null;
        const partes = selector.split(',').map(s => s.trim()).filter(Boolean);
        for (const p of partes) {
            try {
                const found = document.querySelector(p);
                if (found) return found;
            } catch (e) {}
        }
        return null;
    }

    function asegurarSidebar(necesario) {
        const sidebar = document.getElementById('sidebar');
        if (!sidebar) return false;
        const esMobile = window.innerWidth < 1024;
        if (necesario) {
            if (!sidebarTocado) {
                sidebarEstabaColapsado = sidebar.classList.contains('collapsed');
                sidebarEstabaMobileAbierto = sidebar.classList.contains('mobile-open');
                sidebarTocado = true;
            }
            const cambio = esMobile
                ? !sidebar.classList.contains('mobile-open')
                : sidebar.classList.contains('collapsed');
            if (esMobile) {
                sidebar.classList.add('mobile-open');
            } else {
                sidebar.classList.remove('collapsed');
            }
            return cambio;
        } else if (sidebarTocado) {
            const cambio = esMobile
                ? sidebar.classList.contains('mobile-open') !== sidebarEstabaMobileAbierto
                : sidebar.classList.contains('collapsed') !== sidebarEstabaColapsado;
            if (esMobile) {
                sidebar.classList.toggle('mobile-open', sidebarEstabaMobileAbierto);
            } else {
                sidebar.classList.toggle('collapsed', sidebarEstabaColapsado);
            }
            return cambio;
        }
        return false;
    }

    function restaurarSidebar() {
        if (!sidebarTocado) return;
        const sidebar = document.getElementById('sidebar');
        if (sidebar) {
            if (window.innerWidth < 1024) {
                sidebar.classList.toggle('mobile-open', sidebarEstabaMobileAbierto);
            } else {
                sidebar.classList.toggle('collapsed', sidebarEstabaColapsado);
            }
        }
        sidebarTocado = false;
    }

    function obtenerViewport() {
        const vv = window.visualViewport;
        return {
            vw: vv ? vv.width : window.innerWidth,
            vh: vv ? vv.height : window.innerHeight,
        };
    }

    function posicionarElementos(sinAnimacion) {
        if (!elSpotlight || !elPopover) return;
        const pad = window.innerWidth < 768 ? 5 : 8;
        const { vw, vh } = obtenerViewport();
        const esTelefono = window.innerWidth < 768;

        elSpotlight.classList.toggle('cm-tour-no-anim', Boolean(sinAnimacion));
        elPopover.classList.remove('cm-tour-mobile-top', 'cm-tour-mobile-bottom');

        if (!targetActual || !esVisible(targetActual)) {
            elSpotlight.classList.add('cm-tour-centered');
            elSpotlight.style.top = `${vh / 2}px`;
            elSpotlight.style.left = `${vw / 2}px`;
            elSpotlight.style.width = '0px';
            elSpotlight.style.height = '0px';
            if (esTelefono) {
                elPopover.classList.add('cm-tour-mobile-bottom');
                elPopover.style.top = '';
                elPopover.style.left = '';
            } else {
                const popRect = elPopover.getBoundingClientRect();
                elPopover.style.top = `${Math.max(12, (vh - popRect.height) / 2)}px`;
                elPopover.style.left = `${Math.max(12, (vw - popRect.width) / 2)}px`;
            }
            return;
        }

        const r = targetActual.getBoundingClientRect();
        elSpotlight.classList.remove('cm-tour-centered');
        const stTop = Math.max(4, r.top - pad);
        const stLeft = Math.max(4, r.left - pad);
        const stWidth = Math.min(vw - 8, r.width + pad * 2);
        const stHeight = Math.min(vh - 8, r.height + pad * 2);
        elSpotlight.style.top = `${stTop}px`;
        elSpotlight.style.left = `${stLeft}px`;
        elSpotlight.style.width = `${stWidth}px`;
        elSpotlight.style.height = `${stHeight}px`;

        if (esTelefono) {
            const centerY = r.top + r.height / 2;
            elPopover.style.top = '';
            elPopover.style.left = '';
            if (centerY < vh * 0.52) {
                elPopover.classList.add('cm-tour-mobile-bottom');
            } else {
                elPopover.classList.add('cm-tour-mobile-top');
            }
            return;
        }

        const popRect = elPopover.getBoundingClientRect();
        const gap = 14;
        let pTop;
        let pLeft;

        // Intentar a la derecha (ideal para sidebar en desktop)
        if (stLeft + stWidth + gap + popRect.width <= vw - 12 && r.width < vw * 0.45) {
            pLeft = stLeft + stWidth + gap;
            pTop = Math.min(Math.max(12, stTop), Math.max(12, vh - popRect.height - 12));
        } else if (stTop + stHeight + gap + popRect.height <= vh - 12) {
            pTop = stTop + stHeight + gap;
            pLeft = Math.min(Math.max(12, stLeft), Math.max(12, vw - popRect.width - 12));
        } else if (stTop - gap - popRect.height >= 12) {
            pTop = stTop - gap - popRect.height;
            pLeft = Math.min(Math.max(12, stLeft), Math.max(12, vw - popRect.width - 12));
        } else if (stLeft - gap - popRect.width >= 12) {
            pLeft = stLeft - gap - popRect.width;
            pTop = Math.min(Math.max(12, stTop), Math.max(12, vh - popRect.height - 12));
        } else {
            pLeft = Math.max(12, (vw - popRect.width) / 2);
            pTop = Math.max(12, vh - popRect.height - 16);
        }

        elPopover.style.top = `${pTop}px`;
        elPopover.style.left = `${pLeft}px`;
    }

    function onViewportChange() {
        if (!tourActivo) return;
        if (rafHandle) cancelAnimationFrame(rafHandle);
        rafHandle = requestAnimationFrame(() => posicionarElementos(true));
    }

    function renderPaso() {
        const paso = pasosActivos[pasoIdx];
        if (!paso) return cerrarTour(true);

        if (positionTimer) clearTimeout(positionTimer);
        const sidebarCambio = asegurarSidebar(Boolean(paso.enSidebar));

        const total = pasosActivos.length;
        const pct = Math.round(((pasoIdx + 1) / total) * 100);
        const esPrimero = pasoIdx === 0;
        const esUltimo = pasoIdx === total - 1;
        const tourDef = TOURS[tourActivo] || {};

        elPopover.innerHTML = `
            <div class="cm-tour-header">
                <span class="cm-tour-badge">
                    <i class="fa-solid fa-compass"></i>
                    ${tourDef.nombre || 'Guía'} · ${pasoIdx + 1}/${total}
                </span>
                <button type="button" class="cm-tour-close" data-tour-action="skip" title="Cerrar guía (Esc)">
                    <i class="fa-solid fa-xmark"></i>
                </button>
            </div>
            <div class="cm-tour-body">
                <h4 class="cm-tour-title">${paso.titulo}</h4>
                <p class="cm-tour-text">${paso.texto}</p>
            </div>
            <div class="cm-tour-progress-track">
                <div class="cm-tour-progress-fill" style="width: ${pct}%;"></div>
            </div>
            <div class="cm-tour-footer">
                <div class="cm-tour-actions">
                    <button type="button" class="cm-tour-btn-link" data-tour-action="skip">Saltar guía</button>
                    <div class="cm-tour-nav-group">
                        <button type="button" class="cm-tour-btn" data-tour-action="prev" ${esPrimero ? 'disabled' : ''}>Anterior</button>
                        <button type="button" class="cm-tour-btn cm-tour-btn-primary" data-tour-action="next">${esUltimo ? '¡Entendido!' : 'Siguiente'}</button>
                    </div>
                </div>
                <div class="cm-tour-opt-row">
                    <label class="cm-tour-opt-label">
                        <input type="checkbox" id="cm-tour-no-auto" ${cfg.mostrar_guias_auto === false ? 'checked' : ''}>
                        <span>No mostrar guías automáticamente</span>
                    </label>
                </div>
            </div>
        `;

        const espera = sidebarCambio ? 360 : 40;
        positionTimer = setTimeout(() => {
            targetActual = resolverElemento(paso.selector);
            if (targetActual && typeof targetActual.scrollIntoView === 'function') {
                targetActual.scrollIntoView({
                    behavior: window.innerWidth < 768 ? 'auto' : 'smooth',
                    block: 'center',
                    inline: 'nearest',
                });
            }
            posicionarElementos(false);
            if (window.innerWidth >= 768) {
                positionTimer = setTimeout(() => posicionarElementos(true), 240);
            }
        }, espera);
    }

    function onKeyDown(e) {
        if (!tourActivo) return;
        if (e.key === 'Escape') {
            e.preventDefault();
            cerrarTour(true);
        } else if (e.key === 'ArrowRight') {
            e.preventDefault();
            if (pasoIdx < pasosActivos.length - 1) {
                pasoIdx += 1;
                renderPaso();
            } else {
                cerrarTour(true);
            }
        } else if (e.key === 'ArrowLeft') {
            e.preventDefault();
            if (pasoIdx > 0) {
                pasoIdx -= 1;
                renderPaso();
            }
        }
    }

    function cerrarTour(marcarCompletado) {
        const idFinal = tourActivo;
        const noAutoChk = document.getElementById('cm-tour-no-auto');
        const desactivarAuto = noAutoChk ? noAutoChk.checked : false;

        if (positionTimer) clearTimeout(positionTimer);
        if (rafHandle) cancelAnimationFrame(rafHandle);
        if (elBackdrop) elBackdrop.remove();
        if (elSpotlight) elSpotlight.remove();
        if (elPopover) elPopover.remove();
        elBackdrop = null;
        elSpotlight = null;
        elPopover = null;
        targetActual = null;
        tourActivo = null;
        document.documentElement.classList.remove('cm-tour-active');
        document.removeEventListener('keydown', onKeyDown);
        window.removeEventListener('resize', onViewportChange);
        window.removeEventListener('scroll', onViewportChange, true);
        if (window.visualViewport) {
            window.visualViewport.removeEventListener('resize', onViewportChange);
            window.visualViewport.removeEventListener('scroll', onViewportChange);
        }
        restaurarSidebar();

        if (marcarCompletado && idFinal) {
            setLocalCompleted(idFinal);
            cfg.tours_completados = cfg.tours_completados || {};
            cfg.tours_completados[idFinal] = new Date().toISOString();
            const payload = { accion: 'completar', tour_id: idFinal };
            if (desactivarAuto) {
                cfg.mostrar_guias_auto = false;
                payload.mostrar_guias_auto = false;
            }
            guardarEstadoServidor(payload);
        }
    }

    function iniciarTour(tourId) {
        const def = TOURS[tourId];
        if (!def || !Array.isArray(def.pasos) || def.pasos.length === 0) return false;
        if (tourActivo) cerrarTour(false);

        const filtrados = def.pasos.filter(p => {
            if (!p.selector) return true;
            return Boolean(resolverElemento(p.selector));
        });
        if (filtrados.length === 0) return false;

        tourActivo = tourId;
        pasosActivos = filtrados;
        pasoIdx = 0;
        document.documentElement.classList.add('cm-tour-active');

        elBackdrop = document.createElement('div');
        elBackdrop.className = 'cm-tour-backdrop';
        // No cerrar al tocar accidentalmente el fondo en móvil; solo absorber el clic
        elBackdrop.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
        });

        elSpotlight = document.createElement('div');
        elSpotlight.className = 'cm-tour-spotlight cm-tour-centered';

        elPopover = document.createElement('div');
        elPopover.className = 'cm-tour-popover';
        elPopover.setAttribute('role', 'dialog');
        elPopover.setAttribute('aria-modal', 'true');
        elPopover.addEventListener('click', (e) => {
            e.stopPropagation();
            const btn = e.target.closest('[data-tour-action]');
            if (!btn) return;
            const act = btn.getAttribute('data-tour-action');
            if (act === 'skip') {
                cerrarTour(true);
            } else if (act === 'prev' && pasoIdx > 0) {
                pasoIdx -= 1;
                renderPaso();
            } else if (act === 'next') {
                if (pasoIdx < pasosActivos.length - 1) {
                    pasoIdx += 1;
                    renderPaso();
                } else {
                    cerrarTour(true);
                }
            }
        });

        document.body.appendChild(elBackdrop);
        document.body.appendChild(elSpotlight);
        document.body.appendChild(elPopover);

        document.addEventListener('keydown', onKeyDown);
        window.addEventListener('resize', onViewportChange);
        window.addEventListener('scroll', onViewportChange, true);
        if (window.visualViewport) {
            window.visualViewport.addEventListener('resize', onViewportChange);
            window.visualViewport.addEventListener('scroll', onViewportChange);
        }

        renderPaso();
        return true;
    }

    window.CMTour = {
        iniciar: iniciarTour,
        cerrar: cerrarTour,
        detectarTourId: detectarTourId,
    };

    document.addEventListener('DOMContentLoaded', function () {
        const helpBtn = document.getElementById('btn-iniciar-tour-pagina');
        const tourIdActual = detectarTourId();

        if (helpBtn) {
            helpBtn.addEventListener('click', function () {
                const tid = detectarTourId();
                if (tid && iniciarTour(tid)) return;
                window.location.href = cfg.guias_url || '/ajustes/guias/';
            });
        }

        const params = new URLSearchParams(window.location.search);
        const forzado = params.get('tour') === '1';

        if (forzado && tourIdActual) {
            params.delete('tour');
            const qs = params.toString();
            const cleanUrl = window.location.pathname + (qs ? `?${qs}` : '') + window.location.hash;
            window.history.replaceState({}, '', cleanUrl);
            setTimeout(() => iniciarTour(tourIdActual), 450);
            return;
        }

        if (!tourIdActual || cfg.mostrar_guias_auto !== true) return;
        if (isTourCompleted(tourIdActual)) return;

        // No chocar con el modal inicial de configuración en dashboard sin sede
        if (tourIdActual === 'dashboard' && !cfg.tiene_sede) return;

        setTimeout(() => {
            if (document.querySelector('.modal.show')) return;
            iniciarTour(tourIdActual);
        }, 750);
    });
})();
