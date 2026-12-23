/**
 * ==========================================================================
 * CENTRO MÉDICO THEME ENGINE (M3 DESIGN SYSTEM)
 * Controlador global para modos claro/oscuro, 15 paletas de colores,
 * escalado tipográfico y vistas adaptativas de dispositivo.
 * ==========================================================================
 */

document.addEventListener('DOMContentLoaded', () => {
    // Referencias a Elementos DOM del Panel
    const controlSidebar = document.getElementById('control-sidebar');
    const controlSidebarTrigger = document.getElementById('control-sidebar-trigger');
    const controlSidebarClose = document.getElementById('control-sidebar-close');
    const sidebar = document.getElementById('sidebar');
    const sidebarToggle = document.getElementById('sidebar-toggle');
    const modeButtons = document.querySelectorAll('.mode-select-btn');
    const themeButtons = document.querySelectorAll('.theme-select-btn');

    // Backdrop de Oscurecimiento para Móviles & Tablets
    let backdrop = document.getElementById('mobile-backdrop');
    if (!backdrop) {
        backdrop = document.createElement('div');
        backdrop.id = 'mobile-backdrop';
        backdrop.className = 'mobile-backdrop';
        document.body.appendChild(backdrop);
    }

    const showBackdrop = () => backdrop?.classList.add('active');
    const hideBackdrop = () => backdrop?.classList.remove('active');

    backdrop.addEventListener('click', () => {
        closeControlSidebar();
        if (sidebar) sidebar.classList.remove('mobile-open');
        hideBackdrop();
    });

    // 1. Despliegue del Panel Lateral Flotante de Ajustes Rápidos
    const openControlSidebar = () => {
        controlSidebar?.classList.add('open');
        if (window.innerWidth < 1024) showBackdrop();
    };

    const closeControlSidebar = () => {
        controlSidebar?.classList.remove('open');
        if (window.innerWidth < 1024 && (!sidebar || !sidebar.classList.contains('mobile-open'))) {
            hideBackdrop();
        }
    };

    if (controlSidebarTrigger) {
        controlSidebarTrigger.addEventListener('click', (e) => {
            e.stopPropagation();
            openControlSidebar();
        });
    }

    if (controlSidebarClose) {
        controlSidebarClose.addEventListener('click', closeControlSidebar);
    }

    // Cierre al hacer clic fuera del panel flotante
    document.addEventListener('click', (e) => {
        if (controlSidebar && controlSidebar.classList.contains('open')) {
            if (!controlSidebar.contains(e.target) && (!controlSidebarTrigger || !controlSidebarTrigger.contains(e.target))) {
                closeControlSidebar();
            }
        }
    });

    // 2. Control de Colapso del Menú Lateral Principal
    const savedSidebarCollapsed = localStorage.getItem('cm-sidebar-collapsed') === 'true';
    if (savedSidebarCollapsed && sidebar && window.innerWidth >= 1024) {
        sidebar.classList.add('collapsed');
    }

    if (sidebarToggle && sidebar) {
        let sidebarResizeTimer = null;
        const notifyLayoutResize = () => {
            window.dispatchEvent(new Event('resize'));
        };
        sidebar.addEventListener('transitionend', (ev) => {
            if (ev.target === sidebar && (ev.propertyName === 'margin-inline-start' || ev.propertyName === 'margin-inline-end' || ev.propertyName === 'width')) {
                notifyLayoutResize();
            }
        });

        sidebarToggle.addEventListener('click', (e) => {
            e.stopPropagation();
            if (window.innerWidth >= 1024) {
                sidebar.classList.toggle('collapsed');
                localStorage.setItem('cm-sidebar-collapsed', sidebar.classList.contains('collapsed') ? 'true' : 'false');
                if (sidebarResizeTimer) clearTimeout(sidebarResizeTimer);
                sidebarResizeTimer = setTimeout(notifyLayoutResize, 330);
            } else {
                sidebar.classList.toggle('mobile-open');
                if (sidebar.classList.contains('mobile-open')) {
                    showBackdrop();
                } else {
                    hideBackdrop();
                }
            }
        });
    }

    // Cierre automático del menú en dispositivos móviles
    document.addEventListener('click', (e) => {
        if (document.documentElement.classList.contains('cm-tour-active')) return;
        if (e.target.closest && e.target.closest('.cm-tour-popover, .cm-tour-backdrop')) return;
        if (window.innerWidth < 1024 && sidebar && sidebar.classList.contains('mobile-open')) {
            if (!sidebar.contains(e.target) && !sidebarToggle.contains(e.target)) {
                sidebar.classList.remove('mobile-open');
                hideBackdrop();
            }
        }
    });

    // Resaltado de Enlace Activo en la Navegación
    const currentPath = window.location.pathname;
    const ajustesPaths = ['/ajustes/', '/configuracion/diseno/', '/configuracion/notificaciones/', '/configuracion/mantenimiento/', '/configuracion/acerca/', '/usuarios/perfil/'];
    document.querySelectorAll('.sidebar-link, .sidebar-sublink').forEach(link => {
        const href = link.getAttribute('href');
        if (!href) return;
        const isAjustesLink = link.hasAttribute('data-ajustes-link') && ajustesPaths.some(p => currentPath.startsWith(p));
        if (isAjustesLink || currentPath === href || (href !== '/' && currentPath.startsWith(href))) {
            link.classList.add('active');
            if (link.classList.contains('sidebar-sublink')) {
                const parentCollapse = link.closest('.collapse');
                if (parentCollapse) {
                    parentCollapse.classList.add('show');
                    const parentToggle = parentCollapse.parentElement.querySelector('.sidebar-dropdown-toggle');
                    if (parentToggle) {
                        parentToggle.classList.add('active');
                        parentToggle.setAttribute('aria-expanded', 'true');
                    }
                }
            }
        }
    });

    let themeSwapRaf = null;
    const withInstantThemeSwap = (fn) => {
        const root = document.documentElement;
        if (themeSwapRaf) cancelAnimationFrame(themeSwapRaf);
        root.classList.add('theme-switching');
        try {
            fn();
        } finally {
            void root.offsetHeight;
            themeSwapRaf = requestAnimationFrame(() => {
                root.classList.remove('theme-switching');
                themeSwapRaf = null;
            });
        }
    };

    // 3. Aplicar Modo de Apariencia (Claro / Oscuro / Dispositivo)
    const applyMode = (mode) => withInstantThemeSwap(() => {
        document.cookie = `cm-mode=${mode}; path=/; max-age=31536000; SameSite=Lax`;
        document.cookie = `cm_mode=${mode}; path=/; max-age=31536000; SameSite=Lax`;
        let isDark = false;
        if (mode === 'device') {
            isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
            document.documentElement.setAttribute('data-mode', isDark ? 'dark' : 'light');
        } else {
            isDark = (mode === 'dark');
            document.documentElement.setAttribute('data-mode', mode);
        }
        
        if (isDark) {
            document.documentElement.classList.add('dark');
            const metaScheme = document.querySelector('meta[name="color-scheme"]');
            if (metaScheme) metaScheme.setAttribute('content', 'dark');
        } else {
            document.documentElement.classList.remove('dark');
            const metaScheme = document.querySelector('meta[name="color-scheme"]');
            if (metaScheme) metaScheme.setAttribute('content', 'light');
        }
        
        document.querySelectorAll('.mode-select-btn, .mode-card-btn').forEach(btn => {
            const checkBadge = btn.querySelector('.check-badge') || btn.querySelector('.mode-check-badge');
            if (btn.getAttribute('data-mode') === mode) {
                btn.classList.add('active', 'border-primary', 'ring-2', 'ring-primary/30', 'bg-primary/5');
                btn.classList.remove('border-slate-200', 'dark:border-slate-800', 'border-transparent');
                if (checkBadge) {
                    checkBadge.style.opacity = '1';
                    checkBadge.classList.remove('opacity-0');
                }
            } else {
                btn.classList.remove('active', 'border-primary', 'ring-2', 'ring-primary/30', 'bg-primary/5');
                btn.classList.add('border-slate-200', 'dark:border-slate-800');
                if (checkBadge) {
                    checkBadge.style.opacity = '0';
                    checkBadge.classList.add('opacity-0');
                }
            }
        });
    });

    // Escuchador de cambios en la preferencia del sistema operativo
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    mediaQuery.addEventListener('change', (e) => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        if (savedMode === 'device') {
            withInstantThemeSwap(() => {
                document.documentElement.setAttribute('data-mode', e.matches ? 'dark' : 'light');
                if (e.matches) {
                    document.documentElement.classList.add('dark');
                } else {
                    document.documentElement.classList.remove('dark');
                }
            });
        }
    });

    document.querySelectorAll('.mode-select-btn, .mode-card-btn').forEach(button => {
        button.addEventListener('click', () => {
            const mode = button.getAttribute('data-mode');
            localStorage.setItem('cm-mode', mode);
            applyMode(mode);
        });
    });

    // 4. Mapa de Colores Hexadecimales Institucionales
    const themeColors = {
        'teal': '#0f766e',
        'blue': '#1d4ed8',
        'rose': '#e11d48',
        'purple': '#7c3aed',
        'green': '#16a34a',
        'orange': '#ea580c',
        'yellow': '#b45309',
        'slate': '#475569',
        'indigo': '#4f46e5',
        'red': '#dc2626',
        'cyan': '#0891b2',
        'emerald': '#059669',
        'violet': '#6d28d9',
        'brown': '#78350f',
        'pink': '#db2777'
    };

    // Funciones Auxiliares de Conversión Cromática
    const hexToHsl = (hex) => {
        let r = parseInt(hex.slice(1, 3), 16) / 255;
        let g = parseInt(hex.slice(3, 5), 16) / 255;
        let b = parseInt(hex.slice(5, 7), 16) / 255;
        let max = Math.max(r, g, b), min = Math.min(r, g, b);
        let h, s, l = (max + min) / 2;
        if (max === min) {
            h = s = 0;
        } else {
            let d = max - min;
            s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
            switch (max) {
                case r: h = (g - b) / d + (g < b ? 6 : 0); break;
                case g: h = (b - r) / d + 2; break;
                case b: h = (r - g) / d + 4; break;
            }
            h /= 6;
        }
        return { h: Math.round(h * 360), s: Math.round(s * 100), l: Math.round(l * 100) };
    };

    const hexToRgb = (hex) => ({
        r: parseInt(hex.slice(1, 3), 16),
        g: parseInt(hex.slice(3, 5), 16),
        b: parseInt(hex.slice(5, 7), 16)
    });

    // 5. Aplicar Color de Tema Personalizado Hex con Clamping de Luminancia Seguro
    const applyCustomColor = (hexColor) => {
        document.cookie = `cm-custom-color=${encodeURIComponent(hexColor)}; path=/; max-age=31536000; SameSite=Lax`;
        document.cookie = `cm_custom_color=${encodeURIComponent(hexColor)}; path=/; max-age=31536000; SameSite=Lax`;
        const hsl = hexToHsl(hexColor);
        const safeL = Math.min(Math.max(hsl.l, 22), 62);
        const primary = `hsl(${hsl.h}, ${hsl.s}%, ${safeL}%)`;
        const primaryLight = `hsl(${hsl.h}, ${hsl.s}%, ${Math.min(safeL + 12, 88)}%)`;
        const primaryDark = `hsl(${hsl.h}, ${hsl.s}%, ${Math.max(safeL - 14, 12)}%)`;
        const primaryRgba = `hsla(${hsl.h}, ${hsl.s}%, ${safeL}%, 0.14)`;
        const bgMainLight = `hsl(${hsl.h}, ${Math.min(hsl.s, 15)}%, 98%)`;
        const bgPanelLight = `hsl(${hsl.h}, ${Math.min(hsl.s, 20)}%, 95%)`;
        const bgMainDark = `hsl(${hsl.h}, ${Math.min(hsl.s, 15)}%, 4%)`;
        const bgPanelDark = `hsl(${hsl.h}, ${Math.min(hsl.s, 15)}%, 8%)`;

        let styleEl = document.getElementById('custom-theme-style');
        if (!styleEl) {
            styleEl = document.createElement('style');
            styleEl.id = 'custom-theme-style';
            document.head.appendChild(styleEl);
        }
        styleEl.textContent = `
            :root[data-theme="custom"] {
                --primary: ${primary} !important;
                --primary-light: ${primaryLight} !important;
                --primary-dark: ${primaryDark} !important;
                --primary-rgba: ${primaryRgba} !important;
            }
            :root[data-mode="light"][data-theme="custom"] {
                --bg-main: ${bgMainLight} !important;
                --sidebar-panel-bg: ${bgPanelLight} !important;
            }
            :root[data-mode="dark"][data-theme="custom"] {
                --bg-main: ${bgMainDark} !important;
                --sidebar-panel-bg: ${bgPanelDark} !important;
            }
        `;
        
        ['custom-theme-preview-circle', 'custom-color-preview-circle'].forEach(id => {
            const el = document.getElementById(id);
            if (el) {
                el.style.background = hexColor;
                el.style.backgroundColor = hexColor;
            }
        });
        ['custom-theme-color-picker', 'custom-page-color-picker'].forEach(id => {
            const input = document.getElementById(id);
            if (input && input.value !== hexColor) input.value = hexColor;
        });
    };

    ['custom-theme-color-picker', 'custom-page-color-picker'].forEach(id => {
        const colorInput = document.getElementById(id);
        if (colorInput) {
            colorInput.addEventListener('input', (e) => {
                const hex = e.target.value;
                localStorage.setItem('cm-custom-color', hex);
                localStorage.setItem('cm-theme', 'custom');
                applyCustomColor(hex);
                applyTheme('custom');
                syncLiveSimulator();
            });
        }
    });

    // 6. Aplicar Paleta de Colores de Tema
    const applyTheme = (theme) => withInstantThemeSwap(() => {
        document.documentElement.setAttribute('data-theme', theme);
        document.cookie = `cm-theme=${theme}; path=/; max-age=31536000; SameSite=Lax`;
        document.cookie = `cm_theme=${theme}; path=/; max-age=31536000; SameSite=Lax`;
        
        let activeHex = theme === 'custom' ? (localStorage.getItem('cm-custom-color') || '#0f766e') : (themeColors[theme] || '#0f766e');
        const metaThemeColor = document.querySelector('meta[name="theme-color"]');
        if (metaThemeColor) metaThemeColor.setAttribute('content', activeHex);
        
        document.querySelectorAll('.theme-select-btn, .theme-card-btn').forEach(btn => {
            const checkBadge = btn.querySelector('.check-badge') || btn.querySelector('.check-icon') || btn.querySelector('.theme-icon-check');
            if (btn.getAttribute('data-theme') === theme) {
                btn.classList.add('active', 'border-primary', 'ring-2', 'ring-primary/30', 'bg-primary/5');
                btn.classList.remove('border-slate-200', 'dark:border-slate-800');
                if (checkBadge) {
                    checkBadge.style.opacity = '1';
                    checkBadge.classList.remove('opacity-0');
                }
            } else {
                btn.classList.remove('active', 'border-primary', 'ring-2', 'ring-primary/30', 'bg-primary/5');
                btn.classList.add('border-slate-200', 'dark:border-slate-800');
                if (checkBadge) {
                    checkBadge.style.opacity = '0';
                    checkBadge.classList.add('opacity-0');
                }
            }
        });
        syncLiveSimulator();
    });

    document.querySelectorAll('.theme-select-btn, .theme-card-btn').forEach(button => {
        button.addEventListener('click', () => {
            const theme = button.getAttribute('data-theme');
            if (theme !== 'custom') {
                localStorage.setItem('cm-theme', theme);
                applyTheme(theme);
            }
        });
    });

    // 7. Escalado de Fuente Tipográfica y Presets de Dispositivo
    const fontSizePresetButtons = document.querySelectorAll('.font-size-preset-btn');
    const fontSizeDecreaseBtn = document.getElementById('font-size-decrease-btn');
    const fontSizeIncreaseBtn = document.getElementById('font-size-increase-btn');
    const fontSizeSlider = document.getElementById('font-size-slider');
    const pageFontSlider = document.getElementById('page-font-slider');
    const fontScaleBadge = document.getElementById('font-scale-value-badge');
    const pageFontBadge = document.getElementById('page-font-badge');

    const DEVICE_SCALES = { 'mobile': 87.5, 'tablet': 93.75, 'laptop': 100, 'desktop': 106.25, 'tv': 118.75 };

    const detectDevicePreset = () => {
        const w = window.innerWidth || document.documentElement.clientWidth || 1280;
        const isTouch = (window.matchMedia && window.matchMedia('(pointer: coarse)').matches) || (navigator.maxTouchPoints > 0 && 'ontouchstart' in window);
        if (w < 640) return 'mobile';
        if (w < 1024 || (isTouch && w <= 1366)) return 'tablet';
        if (w < 1440) return 'laptop';
        if (w <= 1920) return 'desktop';
        return 'tv';
    };

    const applyFontScale = (scalePercent, isManual = false) => {
        let num = parseFloat(scalePercent);
        if (isNaN(num)) num = 100;
        if (num < 80) num = 80;
        if (num > 130) num = 130;

        document.documentElement.style.setProperty('--app-font-scale', (num / 100).toFixed(4));
        if (isManual) {
            document.cookie = `cm-font-scale=${num}; path=/; max-age=31536000; SameSite=Lax`;
            localStorage.setItem('cm-font-scale', num.toString());
            localStorage.setItem('cm-device-manual', 'true');
        }

        const label = `${Math.round(num)}%`;
        if (fontScaleBadge) fontScaleBadge.textContent = label;
        if (pageFontBadge) pageFontBadge.textContent = label;
        if (fontSizeSlider) fontSizeSlider.value = Math.round(num);
        if (pageFontSlider) pageFontSlider.value = Math.round(num);

        fontSizePresetButtons.forEach(btn => {
            const btnScale = parseFloat(btn.getAttribute('data-scale'));
            btn.classList.toggle('active', Math.abs(btnScale - num) < 1.5);
        });
        syncLiveSimulator();
    };

    const applyDevicePreset = (preset, isManual = false) => {
        if (DEVICE_SCALES[preset]) {
            if (isManual) {
                localStorage.setItem('cm-device-preset', preset);
                localStorage.setItem('cm-device-manual', 'true');
            }
            document.documentElement.setAttribute('data-device-preset', preset);
            document.querySelectorAll('.device-card-btn').forEach(btn => {
                const isMatch = btn.getAttribute('data-device') === preset;
                btn.classList.toggle('border-primary', isMatch);
                btn.classList.toggle('bg-primary/10', isMatch);
                btn.classList.toggle('active', isMatch);
            });
            applyFontScale(DEVICE_SCALES[preset], isManual);
        }
    };

    const getCurrentScale = () => {
        const cssScale = parseFloat(document.documentElement.style.getPropertyValue('--app-font-scale'));
        if (!isNaN(cssScale) && cssScale > 0) return cssScale * 100;
        return parseFloat(localStorage.getItem('cm-font-scale') || '100');
    };

    if (fontSizeDecreaseBtn) fontSizeDecreaseBtn.addEventListener('click', () => applyFontScale(getCurrentScale() - 5, true));
    if (fontSizeIncreaseBtn) fontSizeIncreaseBtn.addEventListener('click', () => applyFontScale(getCurrentScale() + 5, true));
    if (fontSizeSlider) fontSizeSlider.addEventListener('input', (e) => applyFontScale(e.target.value, true));
    if (pageFontSlider) pageFontSlider.addEventListener('input', (e) => applyFontScale(e.target.value, true));

    // 8. Controles de diseño del panel
    const directionButtons = document.querySelectorAll('.direction-select-btn');
    const sidebarColorButtons = document.querySelectorAll('.sidebar-color-btn');
    const sidebarTypeButtons = document.querySelectorAll('.sidebar-type-btn');
    const sidebarActiveButtons = document.querySelectorAll('.sidebar-active-btn');
    const navbarStyleButtons = document.querySelectorAll('.navbar-style-btn');
    const resetColorsBtn = document.getElementById('reset-colors-btn');

    const normalizeSidebarPosition = (val) => (val === 'rtl' || val === 'right') ? 'right' : 'left';

    const applyDirection = (dir) => {
        const position = normalizeSidebarPosition(dir);
        document.documentElement.setAttribute('dir', 'ltr');
        document.documentElement.setAttribute('data-sidebar-position', position);
        document.cookie = `cm-direction=${position}; path=/; max-age=31536000; SameSite=Lax`;
        localStorage.setItem('cm-direction', position);
        directionButtons.forEach(btn => {
            const btnPos = normalizeSidebarPosition(btn.getAttribute('data-sidebar-position') || btn.getAttribute('data-dir'));
            const active = btnPos === position;
            btn.classList.toggle('active', active);
            btn.classList.toggle('border-primary', active);
            btn.classList.toggle('border-slate-200', !active);
            btn.classList.toggle('dark:border-slate-800', !active);
        });
        syncLiveSimulator();
    };

    const applySidebarColor = (color) => {
        document.documentElement.setAttribute('data-sidebar-color', color);
        document.cookie = `cm-sidebar-color=${color}; path=/; max-age=31536000; SameSite=Lax`;
        localStorage.setItem('cm-sidebar-color', color);
        sidebarColorButtons.forEach(btn => {
            const active = btn.getAttribute('data-sidebar-color') === color;
            btn.classList.toggle('active', active);
            btn.classList.toggle('ring-2', active);
            btn.classList.toggle('ring-primary', active);
        });
        syncLiveSimulator();
    };

    const applySidebarType = (type) => {
        const safeType = (type === 'boxed') ? 'boxed' : 'full';
        document.documentElement.setAttribute('data-sidebar-type', safeType);
        document.cookie = `cm-sidebar-type=${safeType}; path=/; max-age=31536000; SameSite=Lax`;
        document.cookie = `cm_sidebar_type=${safeType}; path=/; max-age=31536000; SameSite=Lax`;
        localStorage.setItem('cm-sidebar-type', safeType);
        sidebarTypeButtons.forEach(btn => {
            const active = btn.getAttribute('data-sidebar-type') === safeType;
            btn.classList.toggle('active', active);
            btn.classList.toggle('ring-2', active);
            btn.classList.toggle('ring-primary', active);
            btn.classList.toggle('bg-primary/10', active);
            btn.classList.toggle('text-primary', active);
            btn.classList.toggle('border-primary', active);
            btn.classList.toggle('border-slate-200', !active);
            btn.classList.toggle('dark:border-slate-800', !active);
        });
        syncLiveSimulator();
    };

    const applySidebarActiveStyle = (style) => {
        document.documentElement.setAttribute('data-sidebar-active-style', style);
        document.cookie = `cm-sidebar-active-style=${style}; path=/; max-age=31536000; SameSite=Lax`;
        localStorage.setItem('cm-sidebar-active-style', style);
        sidebarActiveButtons.forEach(btn => {
            const active = btn.getAttribute('data-sidebar-active-style') === style;
            btn.classList.toggle('active', active);
            btn.classList.toggle('border-primary', active);
            btn.classList.toggle('border-slate-200', !active);
            btn.classList.toggle('dark:border-slate-800', !active);
        });
        syncLiveSimulator();
    };

    const applyNavbarStyle = (style) => {
        document.documentElement.setAttribute('data-navbar-style', style);
        document.cookie = `cm-navbar-style=${style}; path=/; max-age=31536000; SameSite=Lax`;
        localStorage.setItem('cm-navbar-style', style);
        navbarStyleButtons.forEach(btn => {
            const active = btn.getAttribute('data-navbar-style') === style;
            btn.classList.toggle('active', active);
            btn.classList.toggle('border-primary', active);
            btn.classList.toggle('border-slate-200', !active);
            btn.classList.toggle('dark:border-slate-800', !active);
        });
        syncLiveSimulator();
    };

    directionButtons.forEach(btn => btn.addEventListener('click', () => applyDirection(btn.getAttribute('data-sidebar-position') || btn.getAttribute('data-dir'))));
    sidebarColorButtons.forEach(btn => btn.addEventListener('click', () => applySidebarColor(btn.getAttribute('data-sidebar-color'))));
    sidebarTypeButtons.forEach(btn => btn.addEventListener('click', () => applySidebarType(btn.getAttribute('data-sidebar-type'))));
    sidebarActiveButtons.forEach(btn => btn.addEventListener('click', () => applySidebarActiveStyle(btn.getAttribute('data-sidebar-active-style'))));
    navbarStyleButtons.forEach(btn => btn.addEventListener('click', () => applyNavbarStyle(btn.getAttribute('data-navbar-style'))));

    // Sincronizador en tiempo real del Simulador de diseno.html
    function syncLiveSimulator() {
        const modeMap = { 'light': 'Claro', 'dark': 'Noche', 'device': 'Dispositivo' };
        const typeMap = { 'full': 'Normal', 'boxed': 'Boxed' };
        const navMap = { 'sticky': 'Fijo Estándar', 'glass': 'Cristal', 'color': 'Color Tema', 'transparent': 'Transparente' };

        const currentMode = localStorage.getItem('cm-mode') || 'light';
        const currentTheme = localStorage.getItem('cm-theme') || 'teal';
        const currentScale = localStorage.getItem('cm-font-scale') || '100';
        let currentType = localStorage.getItem('cm-sidebar-type') || 'full';
        if (currentType !== 'boxed') currentType = 'full';
        const currentNav = localStorage.getItem('cm-navbar-style') || 'sticky';

        const modeText = document.getElementById('preview-mode-text');
        const themeText = document.getElementById('preview-theme-text');
        const sidebarTypeText = document.getElementById('preview-sidebar-type-text');
        const navbarStyleText = document.getElementById('preview-navbar-style-text');
        const scaleText = document.getElementById('preview-scale-text');

        if (modeText) modeText.textContent = modeMap[currentMode] || currentMode;
        if (themeText) themeText.textContent = currentTheme;
        if (sidebarTypeText) sidebarTypeText.textContent = typeMap[currentType] || 'Normal';
        if (navbarStyleText) navbarStyleText.textContent = navMap[currentNav] || currentNav;
        if (scaleText) scaleText.textContent = `${Math.round(parseFloat(currentScale))}%`;
    }

    // Funciones Globales Unificadas para templates (diseno.html y topbar.html)
    window.openControlSidebar = openControlSidebar;
    window.closeControlSidebar = closeControlSidebar;
    window.setSystemMode = (mode) => { localStorage.setItem('cm-mode', mode); applyMode(mode); syncLiveSimulator(); };
    window.setSystemTheme = (theme) => { localStorage.setItem('cm-theme', theme); applyTheme(theme); };
    window.applyCustomHexColor = (hex) => {
        localStorage.setItem('cm-custom-color', hex);
        localStorage.setItem('cm-theme', 'custom');
        applyCustomColor(hex);
        applyTheme('custom');
    };
    window.onPageFontSliderChange = (val) => applyFontScale(val, true);
    window.stepFontSize = (delta) => applyFontScale(getCurrentScale() + delta, true);
    window.setDevicePreset = (preset) => applyDevicePreset(preset, true);
    window.restablecerTemaPredeterminado = () => {
        localStorage.setItem('cm-mode', 'light');
        localStorage.setItem('cm-theme', 'teal');
        localStorage.removeItem('cm-device-manual');
        localStorage.removeItem('cm-device-preset');
        localStorage.removeItem('cm-font-scale');
        applyMode('light');
        applyTheme('teal');
        applyDirection('left');
        applySidebarColor('default');
        applySidebarType('full');
        applySidebarActiveStyle('pill');
        applyNavbarStyle('sticky');
        applyDevicePreset(detectDevicePreset(), false);
    };

    if (resetColorsBtn) {
        resetColorsBtn.addEventListener('click', () => window.restablecerTemaPredeterminado());
    }

    // 9. Inicialización de Estado del Motor de Temas (Predeterminado: 'teal')
    const init = () => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        const savedTheme = localStorage.getItem('cm-theme') || 'teal';
        const isManualDevice = localStorage.getItem('cm-device-manual') === 'true';
        const savedDir = localStorage.getItem('cm-direction') || 'left';
        const savedSidebarColor = localStorage.getItem('cm-sidebar-color') || 'default';
        let savedSidebarType = localStorage.getItem('cm-sidebar-type') || 'full';
        if (savedSidebarType !== 'boxed') savedSidebarType = 'full';
        const savedSidebarActiveStyle = localStorage.getItem('cm-sidebar-active-style') || 'pill';
        const savedNavbarStyle = localStorage.getItem('cm-navbar-style') || 'sticky';
        
        applyMode(savedMode);
        if (savedTheme === 'custom') {
            applyCustomColor(localStorage.getItem('cm-custom-color') || '#0f766e');
        }
        applyTheme(savedTheme);
        if (isManualDevice) {
            const savedDevice = localStorage.getItem('cm-device-preset') || detectDevicePreset();
            const savedFontScale = localStorage.getItem('cm-font-scale') || String(DEVICE_SCALES[savedDevice] || 100);
            applyDevicePreset(savedDevice, true);
            applyFontScale(savedFontScale, true);
        } else {
            applyDevicePreset(detectDevicePreset(), false);
        }
        applyDirection(savedDir);
        applySidebarColor(savedSidebarColor);
        applySidebarType(savedSidebarType);
        applySidebarActiveStyle(savedSidebarActiveStyle);
        applyNavbarStyle(savedNavbarStyle);
        syncLiveSimulator();
    };

    init();

    let resizeDeviceTimer = null;
    window.addEventListener('resize', () => {
        if (localStorage.getItem('cm-device-manual') === 'true') return;
        if (resizeDeviceTimer) clearTimeout(resizeDeviceTimer);
        resizeDeviceTimer = setTimeout(() => {
            applyDevicePreset(detectDevicePreset(), false);
        }, 150);
    }, { passive: true });

    // 10. Reubicación universal de Ventanas Modales de Bootstrap a <body>
    // Evita que los modales queden atrapados dentro de contenedores con z-index relativo o backdrop bugs
    const relocateModalsToBody = () => {
        document.querySelectorAll('.modal').forEach(modal => {
            if (modal.parentElement && modal.parentElement !== document.body) {
                document.body.appendChild(modal);
            }
        });
    };
    relocateModalsToBody();
    document.addEventListener('show.bs.modal', (e) => {
        if (e.target && e.target.parentElement !== document.body) {
            document.body.appendChild(e.target);
        }
    });
});

// Función Global para Purga Total de Caché del Sistema y del Navegador
window.purgarCacheYSistema = async function() {
    let confirmPurge = true;
    if (typeof Swal !== 'undefined') {
        const result = await Swal.fire({
            title: '¿Purga Total de Caché?',
            text: 'Se limpiarán los archivos temporales del sistema y del navegador sin cerrar su sesión.',
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: '<i class="fa-solid fa-broom mr-1"></i> Sí, Purgar y Refrescar',
            cancelButtonText: 'Cancelar',
            customClass: {
                confirmButton: 'btn btn-warning rounded-xl px-4 py-2 text-xs font-bold mr-2 text-white',
                cancelButton: 'btn btn-secondary rounded-xl px-4 py-2 text-xs font-bold'
            },
            buttonsStyling: false
        });
        confirmPurge = result.isConfirmed;
    } else {
        confirmPurge = confirm('¿Desea purgar la caché del sistema y del navegador?');
    }

    if (!confirmPurge) return;

    if (typeof Swal !== 'undefined') {
        Swal.fire({
            title: 'Purgando Caché...',
            text: 'Limpiando archivos temporales y actualizando la vista...',
            allowOutsideClick: false,
            didOpen: () => { Swal.showLoading(); }
        });
    }

    try {
        // 1. Limpiar procesos en segundo plano
        if ('serviceWorker' in navigator) {
            const registrations = await navigator.serviceWorker.getRegistrations();
            for (let reg of registrations) {
                await reg.unregister();
            }
        }

        // 2. Limpiar archivos temporales en caché
        if ('caches' in window) {
            const cacheNames = await caches.keys();
            await Promise.all(cacheNames.map(name => caches.delete(name)));
        }

        // 3. Limpiar almacenamiento de sesión temporal
        sessionStorage.clear();

        // 4. Notificar al servidor backend para purgar caché de Django
        const csrfCookie = document.cookie.split('; ').find(r => r.startsWith('csrftoken='))?.split('=')[1] || '';
        await fetch('/usuarios/purga-cache/', {
            method: 'POST',
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': csrfCookie
            }
        });

        // 5. Forzar actualización del navegador con marca de tiempo
        const timeStamp = Date.now();
        const currentUrl = new URL(window.location.href);
        currentUrl.searchParams.set('_v', timeStamp);
        window.location.href = currentUrl.toString();

    } catch (err) {
        console.error('Error durante la purga de caché:', err);
        window.location.reload(true);
    }
};
