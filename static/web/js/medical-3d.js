/* ==========================================================================
   MOTOR 3D NATIVO Y OPTIMIZADO - CENTRO MÉDICO (HTML5 CANVAS 2D + MATH 3D)
   ========================================================================== */

class Medical3DScene {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        if (!this.canvas) return;
        this.ctx = this.canvas.getContext('2d');

        // Dimensiones del Canvas
        this.width = 0;
        this.height = 0;
        this.dpr = 1;

        // Parámetros de Cámara y Perspectiva 3D
        this.fov = 320;
        this.cameraDistance = 460;
        this.minClippingDistance = 10;

        // Variables de Rotación
        this.rotationY = 0;
        this.rotationX = 0;
        this.targetRotationY = 0;
        this.targetRotationX = 0;
        this.scrollFactor = 0;

        // Colecciones de Geometría
        this.nodes = [];
        this.pairs = [];
        this.particles = [];
        this.numNodes = 28;

        // Estructuras de Renderizado
        this.projectedNodes = [];
        this.projectedParticles = [];
        this.projectedPairs = [];

        this.init();
    }

    /**
     * Inicialización general del motor 3D
     */
    init() {
        this.resize();
        this.generateGeometry();
        this.bindEvents();
        this.animate();
    }

    /**
     * Registro de eventos (Resize, Mouse, Scroll)
     */
    bindEvents() {
        window.addEventListener('resize', () => this.resize(), { passive: true });

        // Rotación con el puntero del mouse
        window.addEventListener('mousemove', (e) => {
            if (!this.canvas) return;
            const rect = this.canvas.getBoundingClientRect();
            if (e.clientY >= rect.top - 300 && e.clientY <= rect.bottom + 300) {
                const mouseX = (e.clientX - (rect.left + rect.width / 2)) / rect.width;
                const mouseY = (e.clientY - (rect.top + rect.height / 2)) / rect.height;
                this.targetRotationY = mouseX * 0.9;
                this.targetRotationX = -mouseY * 0.6;
            }
        }, { passive: true });

        // Conexión con el desplazamiento (Scroll) de la página
        window.addEventListener('scroll', () => {
            this.scrollFactor = (window.scrollY || window.pageYOffset) * 0.003;
        }, { passive: true });
    }

    /**
     * Ajuste de tamaño del Canvas con prevención de escalado acumulativo
     */
    resize() {
        if (!this.canvas || !this.canvas.parentElement) return;
        const rect = this.canvas.parentElement.getBoundingClientRect();
        this.width = rect.width || 500;
        this.height = rect.height || 500;

        this.dpr = window.devicePixelRatio || 1;
        this.canvas.width = Math.floor(this.width * this.dpr);
        this.canvas.height = Math.floor(this.height * this.dpr);

        // Previene la acumulación de transformaciones en el contexto
        this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    }

    /**
     * Generación de la geometría de la Doble Hélice de ADN y Partículas
     */
    generateGeometry() {
        this.nodes = [];
        this.pairs = [];
        this.particles = [];

        const radius = 95;
        const heightStep = 15;

        // Generar nodos de las dos cadenas de ADN
        for (let i = 0; i < this.numNodes; i++) {
            const angle = (i / this.numNodes) * Math.PI * 4;
            const y = (i - this.numNodes / 2) * heightStep;

            // Cadena A (Verde Esmeralda)
            const nodeA = {
                id: i,
                x: Math.cos(angle) * radius,
                y: y,
                z: Math.sin(angle) * radius,
                strand: 'A',
                color: '#0f766e',
                glowColor: 'rgba(15, 118, 110, 0.25)'
            };

            // Cadena B (Índigo Azul)
            const nodeB = {
                id: i + this.numNodes,
                x: Math.cos(angle + Math.PI) * radius,
                y: y,
                z: Math.sin(angle + Math.PI) * radius,
                strand: 'B',
                color: '#4f46e5',
                glowColor: 'rgba(79, 70, 229, 0.25)'
            };

            this.nodes.push(nodeA, nodeB);

            // Estructura de pares O(1) para evitar búsquedas .find() durante el render
            this.pairs.push({ nodeA, nodeB });
        }

        // Generar partículas de luz ambientales
        const particleColors = ['#0f766e', '#4f46e5', '#ea580c', '#06b6d4', '#7c3aed'];
        for (let p = 0; p < 50; p++) {
            const pAngle = Math.random() * Math.PI * 2;
            const pRadius = 110 + Math.random() * 90;
            this.particles.push({
                x: Math.cos(pAngle) * pRadius,
                y: (Math.random() - 0.5) * 420,
                z: Math.sin(pAngle) * pRadius,
                size: 2 + Math.random() * 3.5,
                color: particleColors[Math.floor(Math.random() * particleColors.length)],
                speed: 0.01 + Math.random() * 0.02,
                offset: Math.random() * Math.PI * 2
            });
        }
    }

    /**
     * Función de proyección 3D con trigonometría optimizada y clipping
     */
    projectPoint(x, y, z, cosY, sinY, cosX, sinX) {
        // Rotación alrededor del eje Y
        const x1 = x * cosY + z * sinY;
        const z1 = -x * sinY + z * cosY;

        // Rotación alrededor del eje X
        const y2 = y * cosX - z1 * sinX;
        const z2 = y * sinX + z1 * cosX;

        // Denominador de perspectiva con protección contra división cero
        const denom = this.cameraDistance + z2;

        // Clipping: descartar objetos detrás del plano de la cámara
        if (denom <= this.minClippingDistance) {
            return null;
        }

        const scale = this.fov / denom;
        const x2d = x1 * scale + this.width / 2;
        const y2d = y2 * scale + this.height / 2;

        return { x: x2d, y: y2d, scale, z: z2 };
    }

    /**
     * Actualización matemática de rotaciones y posiciones
     */
    update() {
        // Suavizado de rotación interpolada (Lerp) + rotación continua
        this.rotationY += (this.targetRotationY - this.rotationY) * 0.05 + 0.008;
        this.rotationX += (this.targetRotationX - this.rotationX) * 0.05;

        // Precalculado único de funciones trigonométricas por frame
        const radY = this.rotationY + this.scrollFactor;
        const radX = this.rotationX;

        const cosY = Math.cos(radY);
        const sinY = Math.sin(radY);
        const cosX = Math.cos(radX);
        const sinX = Math.sin(radX);

        // 1. Proyectar Nodos
        this.projectedNodes = [];
        const nodeMap = new Map();

        for (let i = 0; i < this.nodes.length; i++) {
            const n = this.nodes[i];
            const proj = this.projectPoint(n.x, n.y, n.z, cosY, sinY, cosX, sinX);
            if (proj) {
                const item = { ...n, px: proj.x, py: proj.y, pScale: proj.scale, pZ: proj.z };
                this.projectedNodes.push(item);
                nodeMap.set(n, item);
            }
        }

        // 2. Mapeo directo O(1) para pares de conexión
        this.projectedPairs = [];
        for (let i = 0; i < this.pairs.length; i++) {
            const pair = this.pairs[i];
            const pA = nodeMap.get(pair.nodeA);
            const pB = nodeMap.get(pair.nodeB);

            if (pA && pB) {
                this.projectedPairs.push({
                    pA,
                    pB,
                    avgZ: (pA.pZ + pB.pZ) * 0.5
                });
            }
        }

        // 3. Proyectar Partículas
        this.projectedParticles = [];
        for (let i = 0; i < this.particles.length; i++) {
            const p = this.particles[i];
            p.offset += p.speed;
            const pX = p.x + Math.sin(p.offset) * 15;
            const pY = p.y + Math.cos(p.offset * 0.7) * 10;
            const proj = this.projectPoint(pX, pY, p.z, cosY, sinY, cosX, sinX);

            if (proj && proj.scale > 0) {
                this.projectedParticles.push({
                    x: proj.x,
                    y: proj.y,
                    size: Math.max(1, p.size * proj.scale),
                    color: p.color,
                    alpha: Math.max(0.2, Math.min(0.9, proj.scale * 0.8)),
                    pZ: proj.z
                });
            }
        }

        // Algoritmo del Pintor: Ordenación por profundidad Z
        this.projectedNodes.sort((a, b) => b.pZ - a.pZ);
        this.projectedPairs.sort((a, b) => b.avgZ - a.avgZ);
        this.projectedParticles.sort((a, b) => b.pZ - a.pZ);
    }

    /**
     * Renderizado optimizado en Canvas
     */
    render() {
        this.ctx.clearRect(0, 0, this.width, this.height);

        // A. Dibujar Puentes de Conexión de la Doble Hélice (O(1))
        for (let i = 0; i < this.projectedPairs.length; i++) {
            const { pA, pB } = this.projectedPairs[i];
            const alpha = Math.max(0.15, Math.min(0.85, (pA.pScale + pB.pScale) * 0.5));
            const strokeWidth = Math.max(1, 2.5 * ((pA.pScale + pB.pScale) * 0.5));

            const gradient = this.ctx.createLinearGradient(pA.px, pA.py, pB.px, pB.py);
            gradient.addColorStop(0, `rgba(15, 118, 110, ${alpha})`);
            gradient.addColorStop(0.5, `rgba(234, 88, 12, ${alpha * 0.8})`);
            gradient.addColorStop(1, `rgba(79, 70, 229, ${alpha})`);

            this.ctx.beginPath();
            this.ctx.moveTo(pA.px, pA.py);
            this.ctx.lineTo(pB.px, pB.py);
            this.ctx.lineWidth = strokeWidth;
            this.ctx.strokeStyle = gradient;
            this.ctx.stroke();
        }

        // B. Dibujar Partículas Flotantes
        for (let i = 0; i < this.projectedParticles.length; i++) {
            const p = this.projectedParticles[i];
            this.ctx.beginPath();
            this.ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
            this.ctx.fillStyle = p.color;
            this.ctx.globalAlpha = p.alpha;
            this.ctx.fill();
        }
        this.ctx.globalAlpha = 1.0;

        // C. Dibujar Nodos de las Cadenas
        for (let i = 0; i < this.projectedNodes.length; i++) {
            const node = this.projectedNodes[i];
            const radius = Math.max(3, 7 * node.pScale);
            const alpha = Math.max(0.3, Math.min(1.0, node.pScale));

            // Resplandor de fondo
            this.ctx.beginPath();
            this.ctx.arc(node.px, node.py, radius * 1.8, 0, Math.PI * 2);
            this.ctx.fillStyle = node.glowColor;
            this.ctx.fill();

            // Esfera Principal
            this.ctx.beginPath();
            this.ctx.arc(node.px, node.py, radius, 0, Math.PI * 2);
            this.ctx.fillStyle = node.color;
            this.ctx.globalAlpha = alpha;
            this.ctx.fill();

            // Destello Blanco Central
            this.ctx.beginPath();
            this.ctx.arc(node.px - radius * 0.3, node.py - radius * 0.3, radius * 0.3, 0, Math.PI * 2);
            this.ctx.fillStyle = 'rgba(255, 255, 255, 0.8)';
            this.ctx.fill();
        }
        this.ctx.globalAlpha = 1.0;
    }

    /**
     * Bucle de animación continuo
     */
    animate() {
        requestAnimationFrame(() => this.animate());
        this.update();
        this.render();
    }
}

// Inicialización global autohospedada
document.addEventListener('DOMContentLoaded', () => {
    window.medical3DInstance = new Medical3DScene('medical-3d-canvas');
});
