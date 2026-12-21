(function () {
    'use strict';

    function updateToggleBtnState(isDark) {
        document.querySelectorAll('.theme-icon-el').forEach((icon) => {
            icon.className = isDark
                ? 'theme-icon-el fa-solid fa-sun text-amber-400 text-xs'
                : 'theme-icon-el fa-solid fa-moon text-indigo-500 text-xs';
        });

        document.querySelectorAll('.theme-text-el').forEach((label) => {
            const isCompact = label.classList.contains('sm:inline');
            if (isCompact) {
                label.textContent = isDark ? 'Día' : 'Noche';
            } else {
                label.textContent = isDark ? 'Modo Día' : 'Modo Noche';
            }
        });
    }

    function toggleLoginTheme() {
        const root = document.documentElement;
        root.classList.add('theme-switching');

        const isDark = !root.classList.contains('dark');
        const newMode = isDark ? 'dark' : 'light';

        root.classList.toggle('dark', isDark);
        root.setAttribute('data-mode', newMode);
        localStorage.setItem('cm-mode', newMode);

        document.cookie = `cm-mode=${newMode}; path=/; max-age=31536000; SameSite=Lax`;
        document.cookie = `cm_mode=${newMode}; path=/; max-age=31536000; SameSite=Lax`;

        updateToggleBtnState(isDark);
        void root.offsetHeight;
        requestAnimationFrame(() => root.classList.remove('theme-switching'));
    }

    function initThemeControls() {
        const isDark = document.documentElement.classList.contains('dark');
        updateToggleBtnState(isDark);

        document.querySelectorAll('.theme-toggle-trigger').forEach((btn) => {
            btn.addEventListener('click', toggleLoginTheme);
        });
    }

    function initPasswordControls() {
        const passInput = document.getElementById('id_password');
        const toggleBtn = document.getElementById('toggle-password-btn');
        const eyeIcon = document.getElementById('eye-icon');
        const capsWarning = document.getElementById('caps-warning');

        if (!passInput) return;

        if (toggleBtn && eyeIcon) {
            toggleBtn.addEventListener('click', () => {
                const isHidden = passInput.type === 'password';
                passInput.type = isHidden ? 'text' : 'password';
                eyeIcon.classList.toggle('fa-eye', !isHidden);
                eyeIcon.classList.toggle('fa-eye-slash', isHidden);
                toggleBtn.setAttribute('aria-pressed', String(isHidden));
                toggleBtn.setAttribute('aria-label', isHidden ? 'Ocultar contraseña' : 'Mostrar contraseña');
            });
        }

        if (capsWarning) {
            const checkCaps = (event) => {
                if (typeof event.getModifierState === 'function') {
                    const capsOn = event.getModifierState('CapsLock');
                    capsWarning.classList.toggle('hidden', !capsOn);
                }
            };
            passInput.addEventListener('keyup', checkCaps);
            passInput.addEventListener('keydown', checkCaps);
            passInput.addEventListener('blur', () => capsWarning.classList.add('hidden'));
        }
    }

    function initQuickRoleSelector() {
        const roleSelect = document.getElementById('quick-role-select');
        const emailInput = document.getElementById('id_username');
        const passInput = document.getElementById('id_password');

        if (!roleSelect || !emailInput || !passInput) return;

        roleSelect.addEventListener('change', function () {
            const opt = this.options[this.selectedIndex];
            const email = opt && opt.value ? opt.value.trim() : '';
            if (!email) return;

            emailInput.value = email;
            passInput.value = opt.getAttribute('data-pass') || '';

            clearFieldError(emailInput, 'error-username');
            clearFieldError(passInput, 'error-password');
        });
    }

    function showFieldError(input, errorId, message) {
        const errorEl = document.getElementById(errorId);
        input.classList.add('is-invalid');
        input.setAttribute('aria-invalid', 'true');
        if (errorEl) {
            errorEl.textContent = message;
            errorEl.classList.remove('hidden');
        }
    }

    function clearFieldError(input, errorId) {
        const errorEl = document.getElementById(errorId);
        input.classList.remove('is-invalid');
        input.removeAttribute('aria-invalid');
        if (errorEl) {
            errorEl.textContent = '';
            errorEl.classList.add('hidden');
        }
    }

    function initFormValidation() {
        const form = document.getElementById('login-form');
        const emailInput = document.getElementById('id_username');
        const passInput = document.getElementById('id_password');
        const submitBtn = document.getElementById('login-submit-btn');
        const submitIcon = document.getElementById('submit-icon');
        const submitText = document.getElementById('submit-text');

        if (!form || !emailInput || !passInput) return;

        emailInput.addEventListener('input', () => clearFieldError(emailInput, 'error-username'));
        passInput.addEventListener('input', () => clearFieldError(passInput, 'error-password'));

        form.addEventListener('submit', (event) => {
            let firstInvalid = null;
            const emailVal = emailInput.value.trim();
            const passVal = passInput.value;

            if (!emailVal) {
                showFieldError(emailInput, 'error-username', 'Ingresa tu correo electrónico.');
                firstInvalid = firstInvalid || emailInput;
            } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(emailVal)) {
                showFieldError(emailInput, 'error-username', 'Ingresa un correo electrónico válido.');
                firstInvalid = firstInvalid || emailInput;
            }

            if (!passVal) {
                showFieldError(passInput, 'error-password', 'Ingresa tu contraseña.');
                firstInvalid = firstInvalid || passInput;
            }

            if (firstInvalid) {
                event.preventDefault();
                firstInvalid.focus();
                return;
            }

            if (submitBtn) {
                submitBtn.disabled = true;
            }
            if (submitIcon) {
                submitIcon.className = 'fa-solid fa-circle-notch fa-spin text-sm';
            }
            if (submitText) {
                submitText.textContent = 'Verificando...';
            }
        });
    }

    function initPWA() {
        if ('serviceWorker' in navigator) {
            window.addEventListener('load', () => {
                navigator.serviceWorker.register('/sw.js')
                    .catch((err) => console.warn('PWA SW no registrado:', err));
            });
        }

        let deferredPrompt = null;
        const pwaInstallBtns = document.querySelectorAll('.pwa-install-trigger');

        window.addEventListener('beforeinstallprompt', (event) => {
            event.preventDefault();
            deferredPrompt = event;
            pwaInstallBtns.forEach((btn) => btn.classList.remove('hidden'));
        });

        pwaInstallBtns.forEach((btn) => {
            btn.addEventListener('click', () => {
                if (!deferredPrompt) return;
                deferredPrompt.prompt();
                deferredPrompt.userChoice.then((choice) => {
                    if (choice.outcome === 'accepted') {
                        pwaInstallBtns.forEach((b) => b.classList.add('hidden'));
                    }
                    deferredPrompt = null;
                });
            });
        });
    }

    document.addEventListener('DOMContentLoaded', () => {
        initThemeControls();
        initPasswordControls();
        initQuickRoleSelector();
        initFormValidation();
        initPWA();
    });
})();
