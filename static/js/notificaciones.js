(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const container = document.getElementById('notificaciones-contenedor');
        if (!container) return;

        const endpoint = container.dataset.endpoint;
        const csrfToken = document.querySelector('#form-preferencias-notif [name=csrfmiddlewaretoken]')?.value || '';

        const modalEl = document.getElementById('modalDetalleNotificacion');
        const modalIconWrap = document.getElementById('notif-modal-icon-wrap');
        const modalIcon = document.getElementById('notif-modal-icon');
        const modalTipo = document.getElementById('notif-modal-tipo');
        const modalFecha = document.getElementById('notif-modal-fecha');
        const modalTitulo = document.getElementById('notif-modal-titulo');
        const modalMensaje = document.getElementById('notif-modal-mensaje');
        const modalAccion = document.getElementById('notif-modal-accion');

        const bsModal = (modalEl && typeof bootstrap !== 'undefined')
            ? bootstrap.Modal.getOrCreateInstance(modalEl)
            : null;

        async function postJson(body) {
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                    'X-Requested-With': 'XMLHttpRequest',
                },
                body: JSON.stringify(body),
            });
            return await res.json();
        }

        function actualizarContadores(unreadCount) {
            const badge = document.getElementById('inbox-unread-badge');
            if (badge) badge.textContent = `${unreadCount} sin leer`;

            const filterUnread = document.getElementById('filter-unread-label');
            if (filterUnread) filterUnread.textContent = `Sin leer (${unreadCount})`;

            const sideBadge = document.getElementById('sidebar-notif-badge');
            if (sideBadge) {
                if (unreadCount > 0) sideBadge.textContent = unreadCount;
                else sideBadge.remove();
            }

            const topBadge = document.getElementById('topbar-notif-badge');
            if (topBadge) {
                if (unreadCount > 0) topBadge.textContent = unreadCount;
                else topBadge.remove();
            }
        }

        function aplicarEstiloLeida(row) {
            if (!row) return;
            row.dataset.leida = 'true';
            row.classList.remove('bg-primary-rgba', 'border-primary/30', 'bg-rose-500/10', 'border-rose-500/30', 'shadow-xs');
            row.classList.add('bg-slate-500/5', 'border-card', 'opacity-85');
            row.querySelector('.notif-new-pill')?.remove();
            row.querySelector('.btn-mark-read')?.remove();
        }

        async function marcarComoLeida(row) {
            if (!row || row.dataset.leida === 'true') return;
            const id = row.dataset.notifId;
            if (!id) return;
            try {
                const data = await postJson({ accion: 'marcar_leida', notificacion_id: id });
                if (data.ok) {
                    aplicarEstiloLeida(row);
                    if (data.data && typeof data.data.unread_count === 'number') {
                        actualizarContadores(data.data.unread_count);
                    }
                }
            } catch (err) {
                // Error de red silencioso al abrir modal
            }
        }

        function configurarEstiloModal(tipo) {
            if (!modalIconWrap || !modalIcon) return;
            const estilos = {
                EXPIRADA: { wrap: 'bg-rose-500/15 text-rose-600 dark:text-rose-400', icon: 'fa-solid fa-calendar-xmark' },
                RECORDATORIO: { wrap: 'bg-amber-500/15 text-amber-600 dark:text-amber-400', icon: 'fa-solid fa-clock' },
                FICHA: { wrap: 'bg-primary/15 text-primary', icon: 'fa-solid fa-ticket' },
                CITA: { wrap: 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400', icon: 'fa-solid fa-calendar-check' },
                SISTEMA: { wrap: 'bg-slate-500/15 text-subtitle-custom', icon: 'fa-solid fa-bell' },
            };
            const cfg = estilos[tipo] || estilos.SISTEMA;
            modalIconWrap.className = `w-10 h-10 rounded-xl flex items-center justify-center shrink-0 text-sm ${cfg.wrap}`;
            modalIcon.className = cfg.icon;
        }

        function abrirModalNotificacion(row) {
            if (!row || !bsModal) return;
            const tipo = row.dataset.tipo || 'SISTEMA';
            const tipoLabel = row.dataset.tipoLabel || 'Aviso';
            const fecha = row.dataset.fecha || '';
            const titulo = row.dataset.titulo || '';
            const mensaje = row.dataset.mensaje || '';
            const url = (row.dataset.url || '').trim();
            const actionLabel = row.dataset.actionLabel || 'Ver Ficha';

            configurarEstiloModal(tipo);
            if (modalTipo) modalTipo.textContent = tipoLabel;
            if (modalFecha) modalFecha.textContent = fecha;
            if (modalTitulo) modalTitulo.textContent = titulo;
            if (modalMensaje) modalMensaje.textContent = mensaje;

            if (modalAccion) {
                if (url) {
                    modalAccion.href = url;
                    modalAccion.className = tipo === 'EXPIRADA'
                        ? 'btn btn-sm btn-warning text-slate-900 rounded-xl px-4 py-2 text-xs font-bold flex items-center gap-1.5 no-underline'
                        : 'btn btn-sm btn-primary rounded-xl px-4 py-2 text-xs font-bold flex items-center gap-1.5 no-underline';
                    modalAccion.innerHTML = tipo === 'EXPIRADA'
                        ? `<i class="fa-solid fa-arrows-rotate"></i> <span>${actionLabel}</span>`
                        : `<i class="fa-solid fa-receipt"></i> <span>${actionLabel}</span>`;
                    modalAccion.classList.remove('hidden');
                } else {
                    modalAccion.href = '#';
                    modalAccion.classList.add('hidden');
                }
            }

            bsModal.show();

            if (row.dataset.leida !== 'true') {
                marcarComoLeida(row);
            }
        }

        // Clic en cada tarjeta de la lista -> abre el modal
        document.querySelectorAll('.notif-item').forEach(row => {
            row.addEventListener('click', function (e) {
                if (e.target.closest('.btn-mark-read')) return;
                abrirModalNotificacion(this);
            });
            row.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    abrirModalNotificacion(this);
                }
            });
        });

        // Botón individual "Leída" sin abrir modal
        document.querySelectorAll('.btn-mark-read').forEach(btn => {
            btn.addEventListener('click', async function (e) {
                e.stopPropagation();
                const row = this.closest('.notif-item');
                await marcarComoLeida(row);
            });
        });

        document.getElementById('btn-marcar-todas')?.addEventListener('click', async function () {
            const data = await postJson({ accion: 'marcar_todas' });
            if (data.ok) {
                Swal.fire({ icon: 'success', title: 'Listo', text: data.mensaje, timer: 1400, showConfirmButton: false })
                    .then(() => window.location.reload());
            }
        });

        document.getElementById('btn-limpiar-leidas')?.addEventListener('click', async function () {
            const data = await postJson({ accion: 'eliminar_leidas' });
            if (data.ok) {
                Swal.fire({ icon: 'success', title: 'Bandeja limpia', text: data.mensaje, timer: 1400, showConfirmButton: false })
                    .then(() => window.location.reload());
            }
        });

        const formPref = document.getElementById('form-preferencias-notif');
        formPref?.addEventListener('submit', async function (e) {
            e.preventDefault();
            const payload = {
                notificar_correo_citas: !!formPref.querySelector('[name=notificar_correo_citas]')?.checked,
                notificar_campanas: !!formPref.querySelector('[name=notificar_campanas]')?.checked,
                alertas_sonoras: !!formPref.querySelector('[name=alertas_sonoras]')?.checked,
                resumen_diario: !!formPref.querySelector('[name=resumen_diario]')?.checked,
            };
            const data = await postJson(payload);
            Swal.fire({
                icon: data.ok ? 'success' : 'error',
                title: data.ok ? 'Guardado' : 'Error',
                text: data.mensaje || 'Preferencias actualizadas.',
            });
        });
    });
})();
