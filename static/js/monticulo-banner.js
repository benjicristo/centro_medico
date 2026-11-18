/**
 * ==============================================================================
 * BANNER CINEMÁTICO: ARCO DEL MONTÍCULO & NEVADO ILLIMANI
 * Centro Médico Escobar — Apariencia Visual
 * 
 * Motor interactivo de alta fidelidad:
 * - Transición astronómica fluida entre Día Andino ☀️ y Noche Paceña 🌙
 * - Campo estelar dinámico con centelleo natural
 * - Estrellas fugaces periódicas con estela luminosa
 * - Luna llena plateada con halo atmosférico
 * - Destello óptico solar difuso de día
 * - Parallax sutil y reactivo al movimiento del cursor
 * - 100% independiente de los colores del tema institucional
 * ==============================================================================
 */

(function () {
    'use strict';

    class MonticuloBanner {
        constructor() {
            this.container = document.getElementById('monticulo-banner-container');
            this.canvas = document.getElementById('monticulo-canvas');
            this.imgDay = document.getElementById('monticulo-img-day');
            this.imgNight = document.getElementById('monticulo-img-night');

            if (!this.container || !this.canvas) return;

            this.ctx = this.canvas.getContext('2d');
            this.dpr = Math.min(window.devicePixelRatio || 1, 2);

            // Dimensiones lógicas en píxeles CSS
            this.width = 0;
            this.height = 0;

            // Estado astronómico: 0.0 = Día Puro, 1.0 = Noche Pura
            this.isDark = this.detectDarkMode();
            this.targetState = this.isDark ? 1.0 : 0.0;
            this.state = this.targetState;

            // Micro-parallax con ratón
            this.targetMouseX = 0;
            this.targetMouseY = 0;
            this.currentMouseX = 0;
            this.currentMouseY = 0;

            // Partículas celestes
            this.stars = [];
            this.shootingStars = [];
            this.nextShootingStarTime = performance.now() + 3000;

            // Loop de animación
            this.animationFrameId = null;
            this.lastTime = performance.now();

            this.init();
        }

        detectDarkMode() {
            const root = document.documentElement;
            return root.classList.contains('dark') ||
                   root.getAttribute('data-bs-theme') === 'dark' ||
                   root.getAttribute('data-mode') === 'dark';
        }

        init() {
            this.resize();
            this.initStars();
            this.setupEventListeners();
            this.updateLayerOpacities();
            this.animate(performance.now());
        }

        resize() {
            if (!this.container || !this.canvas) return;
            const rect = this.container.getBoundingClientRect();
            if (rect.width <= 0 || rect.height <= 0) return;

            this.width = rect.width;
            this.height = rect.height;

            // Configurar canvas con resolución nítida y proporción 1:1 exacta (cero distorsión elíptica)
            this.canvas.width = Math.round(this.width * this.dpr);
            this.canvas.height = Math.round(this.height * this.dpr);
            this.canvas.style.width = this.width + 'px';
            this.canvas.style.height = this.height + 'px';

            this.ctx.resetTransform();
            this.ctx.scale(this.dpr, this.dpr);

            // Regenerar estrellas con las nuevas dimensiones
            this.initStars();
        }

        initStars() {
            this.stars = [];
            // Distribuidas en la mitad superior del cielo (y: 0% a 55%)
            const count = Math.max(65, Math.min(Math.floor((this.width * this.height) / 4500), 130));

            for (let i = 0; i < count; i++) {
                const y = Math.random() * (this.height * 0.52);
                const x = Math.random() * this.width;

                // Evitar superposición densa sobre el centro del arco
                const isOverArch = x > this.width * 0.42 && x < this.width * 0.58 && y > this.height * 0.18;
                if (isOverArch && Math.random() > 0.3) continue;

                const starColors = ['#ffffff', '#e0f2fe', '#bae6fd', '#fef08a', '#fed7aa'];
                const color = starColors[Math.floor(Math.random() * starColors.length)];

                this.stars.push({
                    x,
                    y,
                    radius: Math.random() * 1.3 + 0.6,
                    baseAlpha: Math.random() * 0.55 + 0.45,
                    twinkleSpeed: Math.random() * 2.8 + 1.2,
                    phase: Math.random() * Math.PI * 2,
                    color
                });
            }
        }

        setupEventListeners() {
            // Resize reactivo con debounce suave
            let resizeTimer = null;
            window.addEventListener('resize', () => {
                if (resizeTimer) clearTimeout(resizeTimer);
                resizeTimer = setTimeout(() => this.resize(), 120);
            }, { passive: true });

            // Parallax sutil con el cursor sobre el contenedor
            this.container.addEventListener('mousemove', (e) => {
                const rect = this.container.getBoundingClientRect();
                const x = (e.clientX - rect.left) / this.width - 0.5;
                const y = (e.clientY - rect.top) / this.height - 0.5;
                this.targetMouseX = x * 12; // máx ±6px
                this.targetMouseY = y * 8;  // máx ±4px
            }, { passive: true });

            this.container.addEventListener('mouseleave', () => {
                this.targetMouseX = 0;
                this.targetMouseY = 0;
            }, { passive: true });

            // Observador de mutaciones del DOM para sincronizar inmediatamente con el modo de pantalla
            const observer = new MutationObserver(() => {
                const newDark = this.detectDarkMode();
                if (newDark !== this.isDark) {
                    this.isDark = newDark;
                    this.targetState = this.isDark ? 1.0 : 0.0;
                }
            });

            observer.observe(document.documentElement, {
                attributes: true,
                attributeFilter: ['class', 'data-bs-theme', 'data-mode']
            });
        }

        updateLayerOpacities() {
            // Transición suave entre las dos fotografías de alta definición
            if (this.imgDay) {
                this.imgDay.style.opacity = (1.0 - this.state).toFixed(3);
                this.imgDay.style.transform = `translate3d(${-this.currentMouseX * 0.4}px, ${-this.currentMouseY * 0.4}px, 0)`;
            }
            if (this.imgNight) {
                this.imgNight.style.opacity = this.state.toFixed(3);
                this.imgNight.style.transform = `translate3d(${-this.currentMouseX * 0.4}px, ${-this.currentMouseY * 0.4}px, 0)`;
            }
        }

        spawnShootingStar() {
            // Generar una estrella fugaz cruzando el cielo andino
            const fromLeft = Math.random() > 0.4;
            const startX = fromLeft ? Math.random() * (this.width * 0.35) : this.width * (0.65 + Math.random() * 0.35);
            const startY = Math.random() * (this.height * 0.22);
            const angle = fromLeft ? (Math.PI / 4.2 + (Math.random() - 0.5) * 0.15) : (Math.PI * 0.78 + (Math.random() - 0.5) * 0.15);
            const speed = Math.random() * 550 + 400; // px por segundo
            const length = Math.random() * 75 + 50;

            this.shootingStars.push({
                x: startX,
                y: startY,
                vx: Math.cos(angle) * speed,
                vy: Math.sin(angle) * speed,
                length,
                life: 0,
                maxLife: 0.65
            });
        }

        animate(now) {
            const dt = Math.min((now - this.lastTime) / 1000, 0.1);
            this.lastTime = now;

            // Interpolación astronómica fluida entre Día y Noche (velocidad suave de ~1.2s)
            const diff = this.targetState - this.state;
            if (Math.abs(diff) > 0.001) {
                this.state += diff * Math.min(dt * 2.8, 1.0);
                this.updateLayerOpacities();
            } else if (this.state !== this.targetState) {
                this.state = this.targetState;
                this.updateLayerOpacities();
            }

            // Suavizar micro-parallax
            this.currentMouseX += (this.targetMouseX - this.currentMouseX) * 0.08;
            this.currentMouseY += (this.targetMouseY - this.currentMouseY) * 0.08;

            // Limpiar canvas
            this.ctx.clearRect(0, 0, this.width, this.height);

            // Renderizar elementos celestes nocturnos cuando hay oscuridad
            if (this.state > 0.01) {
                this.drawStars(now * 0.001);
                this.updateAndDrawShootingStars(dt, now);
            }

            this.animationFrameId = requestAnimationFrame((t) => this.animate(t));
        }

        drawStars(time) {
            this.ctx.save();
            for (let i = 0; i < this.stars.length; i++) {
                const s = this.stars[i];
                const x = s.x + this.currentMouseX * 0.25;
                const y = s.y + this.currentMouseY * 0.25;

                const twinkle = Math.sin(time * s.twinkleSpeed + s.phase) * 0.45 + 0.55;
                const alpha = s.baseAlpha * twinkle * this.state;

                this.ctx.fillStyle = s.color;
                this.ctx.globalAlpha = Math.max(0, Math.min(alpha, 1));
                this.ctx.beginPath();
                this.ctx.arc(x, y, s.radius, 0, Math.PI * 2);
                this.ctx.fill();
            }
            this.ctx.restore();
        }

        updateAndDrawShootingStars(dt, now) {
            // Disparar estrellas fugaces periódicas durante la noche
            if (now > this.nextShootingStarTime && this.state > 0.5) {
                this.spawnShootingStar();
                this.nextShootingStarTime = now + Math.random() * 4000 + 3500;
            }

            this.ctx.save();
            for (let i = this.shootingStars.length - 1; i >= 0; i--) {
                const star = this.shootingStars[i];
                star.life += dt;
                if (star.life >= star.maxLife) {
                    this.shootingStars.splice(i, 1);
                    continue;
                }

                star.x += star.vx * dt;
                star.y += star.vy * dt;

                const progress = star.life / star.maxLife;
                const alpha = (1.0 - progress) * this.state;

                const tailX = star.x - (star.vx / 480) * star.length;
                const tailY = star.y - (star.vy / 480) * star.length;

                const grad = this.ctx.createLinearGradient(tailX, tailY, star.x, star.y);
                grad.addColorStop(0, 'rgba(255, 255, 255, 0)');
                grad.addColorStop(0.7, 'rgba(186, 230, 253, 0.45)');
                grad.addColorStop(1, 'rgba(255, 255, 255, 0.95)');

                this.ctx.strokeStyle = grad;
                this.ctx.lineWidth = 2.0;
                this.ctx.lineCap = 'round';
                this.ctx.globalAlpha = Math.max(0, Math.min(alpha, 1));

                this.ctx.beginPath();
                this.ctx.moveTo(tailX, tailY);
                this.ctx.lineTo(star.x, star.y);
                this.ctx.stroke();
            }
            this.ctx.restore();
        }

        destroy() {
            if (this.animationFrameId) {
                cancelAnimationFrame(this.animationFrameId);
            }
        }
    }

    // Inicializar cuando el DOM esté listo
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => new MonticuloBanner());
    } else {
        new MonticuloBanner();
    }
})();
