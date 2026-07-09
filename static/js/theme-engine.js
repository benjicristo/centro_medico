/**
 * Centro Médico Theme Engine (Chrome Style)
 * Handles Light/Dark/Device modes, 7 Color Themes, Fullscreen, and Sidebar interactions.
 */

document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const controlSidebar = document.getElementById('control-sidebar');
    const controlSidebarTrigger = document.getElementById('control-sidebar-trigger');
    const floatingThemeTrigger = document.getElementById('floating-theme-trigger');
    const controlSidebarClose = document.getElementById('control-sidebar-close');
    
    const sidebar = document.getElementById('sidebar');
    const sidebarToggle = document.getElementById('sidebar-toggle');
    
    const modeButtons = document.querySelectorAll('.mode-select-btn');
    const themeButtons = document.querySelectorAll('.theme-select-btn');

    // 1. Control Sidebar Interactions (Right slide-in panel)
    const openControlSidebar = () => {
        controlSidebar.classList.add('open');
    };

    const closeControlSidebar = () => {
        controlSidebar.classList.remove('open');
    };

    if (controlSidebarTrigger) {
        controlSidebarTrigger.addEventListener('click', (e) => {
            e.stopPropagation();
            openControlSidebar();
        });
    }

    if (floatingThemeTrigger) {
        floatingThemeTrigger.addEventListener('click', (e) => {
            e.stopPropagation();
            openControlSidebar();
        });
    }

    if (controlSidebarClose) {
        controlSidebarClose.addEventListener('click', closeControlSidebar);
    }

    // Close right panel when clicking outside
    document.addEventListener('click', (e) => {
        if (controlSidebar && controlSidebar.classList.contains('open')) {
            if (!controlSidebar.contains(e.target) && 
                (!controlSidebarTrigger || !controlSidebarTrigger.contains(e.target)) &&
                (!floatingThemeTrigger || !floatingThemeTrigger.contains(e.target))) {
                closeControlSidebar();
            }
        }
    });

    // 2. Coordinated Sidebar Toggle (Desktop Collapse & Mobile Drawer)
    // Load saved desktop collapse state
    const savedSidebarCollapsed = localStorage.getItem('cm-sidebar-collapsed') === 'true';
    if (savedSidebarCollapsed && sidebar && window.innerWidth >= 1024) {
        sidebar.classList.add('collapsed');
    }

    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', (e) => {
            e.stopPropagation();
            if (window.innerWidth >= 1024) {
                // Desktop Collapse (slide out of view completely)
                sidebar.classList.toggle('collapsed');
                const isCollapsed = sidebar.classList.contains('collapsed');
                localStorage.setItem('cm-sidebar-collapsed', isCollapsed ? 'true' : 'false');
            } else {
                // Mobile Slide-in Drawer
                sidebar.classList.toggle('mobile-open');
            }
        });
    }

    // Close Mobile Drawer when clicking outside the sidebar
    document.addEventListener('click', (e) => {
        if (window.innerWidth < 1024 && sidebar && sidebar.classList.contains('mobile-open')) {
            if (!sidebar.contains(e.target) && !sidebarToggle.contains(e.target)) {
                sidebar.classList.remove('mobile-open');
            }
        }
    });

    // Close Mobile Drawer when clicking a navigation link (excluding dropdown toggles)
    const navLinks = document.querySelectorAll('.sidebar-link:not(.sidebar-dropdown-toggle), .sidebar-sublink');
    navLinks.forEach(link => {
        link.addEventListener('click', () => {
            if (window.innerWidth < 1024 && sidebar && sidebar.classList.contains('mobile-open')) {
                sidebar.classList.remove('mobile-open');
            }
        });
    });

    // 2.6 Active Link Highlight based on current path
    const currentPath = window.location.pathname;
    const allLinks = document.querySelectorAll('.sidebar-link, .sidebar-sublink');
    allLinks.forEach(link => {
        const href = link.getAttribute('href');
        if (href && (currentPath === href || (href !== '/' && currentPath.startsWith(href)))) {
            link.classList.add('active');
            
            // If it is a sublink, expand parent collapse and highlight parent toggle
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

    // 3. Fullscreen Action (Removed - PWA implementation chosen)

    // 4. Color Mode Controller (Light / Dark / Device)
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
        
        // Highlight active button
        modeButtons.forEach(btn => {
            if (btn.getAttribute('data-mode') === mode) {
                btn.classList.add('active');
            } else {
                btn.classList.remove('active');
            }
        });
    };

    // System theme preference listener
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const handleDeviceThemeChange = (e) => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        if (savedMode === 'device') {
            document.documentElement.setAttribute('data-mode', e.matches ? 'dark' : 'light');
            if (e.matches) {
                document.documentElement.classList.add('dark');
                const metaScheme = document.querySelector('meta[name="color-scheme"]');
                if (metaScheme) metaScheme.setAttribute('content', 'dark');
            } else {
                document.documentElement.classList.remove('dark');
                const metaScheme = document.querySelector('meta[name="color-scheme"]');
                if (metaScheme) metaScheme.setAttribute('content', 'light');
            }
        }
    };
    mediaQuery.addEventListener('change', handleDeviceThemeChange);

    modeButtons.forEach(button => {
        button.addEventListener('click', () => {
            const mode = button.getAttribute('data-mode');
            localStorage.setItem('cm-mode', mode);
            applyMode(mode);
        });
    });

    // Map de colores hex para sincronización de PWA
    const themeColors = {
        'teal': '#0f766e',
        'blue': '#1d4ed8',
        'rose': '#e11d48',
        'purple': '#7c3aed',
        'green': '#16a34a',
        'orange': '#ea580c',
        'yellow': '#ca8a04'
    };

    // 5. Color Theme Controller (Teal, Blue, Rose, Purple, Green, Orange, Yellow)
    const applyTheme = (theme) => {
        document.documentElement.setAttribute('data-theme', theme);
        
        // Guardar en cookie para sincronización en servidor (PWA manifest.json)
        document.cookie = `cm-theme=${theme}; path=/; max-age=31536000; SameSite=Lax`;
        
        // Sincronizar el color de la barra del navegador (PWA meta tag)
        const activeHex = themeColors[theme] || '#0f766e';
        const metaThemeColor = document.querySelector('meta[name="theme-color"]');
        if (metaThemeColor) {
            metaThemeColor.setAttribute('content', activeHex);
        }
        
        // Highlight active button and display check icon
        themeButtons.forEach(btn => {
            const checkIcon = btn.querySelector('.check-icon');
            if (btn.getAttribute('data-theme') === theme) {
                btn.classList.add('active');
                if (checkIcon) checkIcon.style.opacity = '1';
            } else {
                btn.classList.remove('active');
                if (checkIcon) checkIcon.style.opacity = '0';
            }
        });

        // Also dynamically color the floating pencil button base
        const floatingBtn = document.getElementById('floating-theme-trigger');
        if (floatingBtn) {
            // Apply standard primary variables instead of overriding static Tailwind if possible,
            // but the CSS variables handle this automatically.
        }
    };

    themeButtons.forEach(button => {
        button.addEventListener('click', () => {
            const theme = button.getAttribute('data-theme');
            localStorage.setItem('cm-theme', theme);
            applyTheme(theme);
        });
    });

    // 6. Initialization
    const init = () => {
        const savedMode = localStorage.getItem('cm-mode') || 'light';
        const savedTheme = localStorage.getItem('cm-theme') || 'teal';
        
        applyMode(savedMode);
        applyTheme(savedTheme);
    };

    init();
});
