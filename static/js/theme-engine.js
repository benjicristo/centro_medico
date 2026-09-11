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

    // 1. Despliegue del Panel Lateral Flotante de Ajustes Rápidos
    const openControlSidebar = () => controlSidebar?.classList.add('open');
    const closeControlSidebar = () => controlSidebar?.classList.remove('open');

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
        sidebarToggle.addEventListener('click', (e) => {
            e.stopPropagation();
            if (window.innerWidth >= 1024) {
                sidebar.classList.toggle('collapsed');
                localStorage.setItem('cm-sidebar-collapsed', sidebar.classList.contains('collapsed') ? 'true' : 'false');
            } else {
                sidebar.classList.toggle('mobile-open');
            }
        });
    }

    // Cierre automático del menú en dispositivos móviles
    document.addEventListener('click', (e) => {
        if (window.innerWidth < 1024 && sidebar && sidebar.classList.contains('mobile-open')) {
            if (!sidebar.contains(e.target) && !sidebarToggle.contains(e.target)) {
                sidebar.classList.remove('mobile-open');
            }
        }
    });

    // Resaltado de Enlace Activo en la Navegación
    const currentPath = window.location.pathname;
    document.querySelectorAll('.sidebar-link, .sidebar-sublink').forEach(link => {
        const href = link.getAttribute('href');
        if (href && (currentPath === href || (href !== '/' && currentPath.startsWith(href)))) {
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

    // 3. Aplicar Modo de Apariencia (Claro / Oscuro / Dispositivo)
    const applyMode = (mode) => {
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
        
        modeButtons.forEach(btn => {
            if (btn.getAttribute('data-mode') === mode) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    };

    // Escuchador de cambios en la preferencia del sistema operativo
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    mediaQuery.addEventListener('change', (e) => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        if (savedMode === 'device') {
            document.documentElement.setAttribute('data-mode', e.matches ? 'dark' : 'light');
            if (e.matches) {
                document.documentElement.classList.add('dark');
            } else {
                document.documentElement.classList.remove('dark');
            }
        }
    });

    modeButtons.forEach(button => {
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
        'yellow': '#ca8a04',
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

    // 5. Aplicar Color de Tema Personalizado Hex
    const applyCustomColor = (hexColor) => {
        const hsl = hexToHsl(hexColor);
        const rgb = hexToRgb(hexColor);
        const primary = hexColor;
        const primaryLight = `hsl(${hsl.h}, ${hsl.s}%, ${Math.min(hsl.l + 12, 90)}%)`;
        const primaryDark = `hsl(${hsl.h}, ${hsl.s}%, ${Math.max(hsl.l - 15, 10)}%)`;
        const primaryRgba = `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, 0.15)`;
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
        styleEl.innerHTML = `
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
        
        const previewCircle = document.getElementById('custom-theme-preview-circle');
        if (previewCircle) previewCircle.style.backgroundColor = hexColor;
    };

    let colorInput = document.getElementById('custom-theme-color-picker');
    if (colorInput) {
        colorInput.addEventListener('input', (e) => {
            const hex = e.target.value;
            applyCustomColor(hex);
            localStorage.setItem('cm-custom-color', hex);
            localStorage.setItem('cm-theme', 'custom');
            applyTheme('custom');
        });
    }

    // 6. Aplicar Paleta de Colores de Tema
    const applyTheme = (theme) => {
        document.documentElement.setAttribute('data-theme', theme);
        document.cookie = `cm-theme=${theme}; path=/; max-age=31536000; SameSite=Lax`;
        
        let activeHex = theme === 'custom' ? (localStorage.getItem('cm-custom-color') || '#2e7d32') : (themeColors[theme] || '#0f766e');
        const metaThemeColor = document.querySelector('meta[name="theme-color"]');
        if (metaThemeColor) metaThemeColor.setAttribute('content', activeHex);
        
        themeButtons.forEach(btn => {
            const checkBadge = btn.querySelector('.check-badge') || btn.querySelector('.check-icon');
            if (btn.getAttribute('data-theme') === theme) {
                btn.classList.add('active');
                if (checkBadge) checkBadge.style.opacity = '1';
            } else {
                btn.classList.remove('active');
                if (checkBadge) checkBadge.style.opacity = '0';
            }
        });
    };

    themeButtons.forEach(button => {
        button.addEventListener('click', () => {
            const theme = button.getAttribute('data-theme');
            if (theme !== 'custom') {
                localStorage.setItem('cm-theme', theme);
                applyTheme(theme);
            }
        });
    });

    // 7. Escalado de Fuente Tipográfica
    const fontSizePresetButtons = document.querySelectorAll('.font-size-preset-btn');
    const fontSizeDecreaseBtn = document.getElementById('font-size-decrease-btn');
    const fontSizeIncreaseBtn = document.getElementById('font-size-increase-btn');
    const fontSizeSlider = document.getElementById('font-size-slider');
    const fontScaleBadge = document.getElementById('font-scale-value-badge');

    const applyFontScale = (scalePercent) => {
        let num = parseFloat(scalePercent);
        if (isNaN(num)) num = 100;
        if (num < 80) num = 80;
        if (num > 130) num = 130;

        document.documentElement.style.setProperty('--app-font-scale', (num / 100).toFixed(4));
        localStorage.setItem('cm-font-scale', num.toString());

        if (fontScaleBadge) fontScaleBadge.textContent = `${Math.round(num)}%`;
        if (fontSizeSlider) fontSizeSlider.value = Math.round(num);

        fontSizePresetButtons.forEach(btn => {
            const btnScale = parseFloat(btn.getAttribute('data-scale'));
            if (Math.abs(btnScale - num) < 1.5) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    };

    fontSizePresetButtons.forEach(btn => {
        btn.addEventListener('click', () => applyFontScale(btn.getAttribute('data-scale')));
    });

    if (fontSizeDecreaseBtn) {
        fontSizeDecreaseBtn.addEventListener('click', () => {
            const current = parseFloat(localStorage.getItem('cm-font-scale') || '100');
            applyFontScale(current - 5);
        });
    }

    if (fontSizeIncreaseBtn) {
        fontSizeIncreaseBtn.addEventListener('click', () => {
            const current = parseFloat(localStorage.getItem('cm-font-scale') || '100');
            applyFontScale(current + 5);
        });
    }

    if (fontSizeSlider) {
        fontSizeSlider.addEventListener('input', (e) => applyFontScale(e.target.value));
    }

    // 8. Inicialización de Estado del Motor de Temas
    const init = () => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        const savedTheme = localStorage.getItem('cm-theme') || 'teal';
        const savedFontScale = localStorage.getItem('cm-font-scale') || '100';
        
        applyMode(savedMode);
        if (savedTheme === 'custom') {
            applyCustomColor(localStorage.getItem('cm-custom-color') || '#2e7d32');
        }
        applyTheme(savedTheme);
        applyFontScale(savedFontScale);
    };

    init();
});

// Función Global para Purga Total de Caché del Sistema y del Navegador
window.purgarCacheYSistema = async function() {
    let confirmPurge = true;
    if (typeof Swal !== 'undefined') {
        const result = await Swal.fire({
            title: '¿Purga Total de Caché?',
            text: 'Se limpiará la caché del servidor, Service Workers y archivos temporales del navegador sin cerrar su sesión.',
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
            text: 'Limpiando Service Workers, Cache Storage y temporales del servidor.',
            allowOutsideClick: false,
            didOpen: () => { Swal.showLoading(); }
        });
    }

    try {
        // 1. Desregistrar Service Workers
        if ('serviceWorker' in navigator) {
            const registrations = await navigator.serviceWorker.getRegistrations();
            for (let reg of registrations) {
                await reg.unregister();
            }
        }

        // 2. Limpiar Cache Storage API
        if ('caches' in window) {
            const cacheNames = await caches.keys();
            await Promise.all(cacheNames.map(name => caches.delete(name)));
        }

        // 3. Limpiar almacenamiento de sesión temporal
        sessionStorage.clear();

        // 4. Notificar al servidor backend para purgar caché de Django
        await fetch('/usuarios/purga-cache/', {
            method: 'GET',
            headers: { 'X-Requested-With': 'XMLHttpRequest' }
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
