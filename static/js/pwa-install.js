/**
 * Script de Instalación PWA (Estilo Teams / WhatsApp)
 * Gestiona el evento 'beforeinstallprompt' para mostrar el botón de instalación nativo
 * y ocultarlo automáticamente cuando la app ya está instalada o en ejecución standalone.
 */
(function () {
    let deferredPrompt = null;

    function initPWAInstall() {
        const installBtns = document.querySelectorAll('#pwa-install-btn, .pwa-install-trigger');
        const isStandalone = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;

        if (isStandalone) {
            installBtns.forEach(btn => btn.classList.add('hidden'));
            return;
        }

        window.addEventListener('beforeinstallprompt', (e) => {
            // Evitar que el navegador muestre el banner automático intrusivo
            e.preventDefault();
            deferredPrompt = e;

            // Mostrar los botones de instalación en el Navbar o pantalla de Login
            installBtns.forEach(btn => {
                btn.classList.remove('hidden');
            });
        });

        installBtns.forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!deferredPrompt) {
                    if (typeof Swal !== 'undefined') {
                        Swal.fire({
                            icon: 'info',
                            title: 'Aplicación Lista para Instalación',
                            text: 'Para instalar la app, utilice el menú de su navegador (Ej. "Instalar aplicación" o "Añadir a la pantalla de inicio").',
                            confirmButtonText: 'Entendido',
                            customClass: { confirmButton: 'btn btn-primary rounded-xl px-4 py-2' }
                        });
                    }
                    return;
                }

                // Disparar el diálogo de instalación nativo del dispositivo (WhatsApp / Teams style)
                deferredPrompt.prompt();

                const { outcome } = await deferredPrompt.userChoice;
                console.log(`[PWA] Elección de instalación: ${outcome}`);

                if (outcome === 'accepted') {
                    installBtns.forEach(b => b.classList.add('hidden'));
                }
                deferredPrompt = null;
            });
        });

        window.addEventListener('appinstalled', () => {
            console.log('[PWA] Aplicación instalada exitosamente');
            installBtns.forEach(btn => btn.classList.add('hidden'));
            deferredPrompt = null;
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initPWAInstall);
    } else {
        initPWAInstall();
    }
})();
