/* ==========================================================================
   CENTRO MÉDICO ESCOBAR — MOTOR CROMÁTICO GEMINI (REPULSIÓN ORGÁNICA)
   Diseño editorial limpio, elegante y sobrio para entorno quirúrgico/médico:
   1. Fondo blanco puro innegociable con micro-luces y burbujas de resplandor
      cromático (Teal Quirúrgico, Rosa Neón Clínico, Cyan y Azul Marino).
   2. Física de resortes orbitales y repulsión elástica ultra-suave al puntero.
   3. Desplazamiento por paralaje sutil al hacer scroll en la página.
   4. Rendimiento ligero (60 FPS sin saturación visual ni elementos 3D invasivos).
   5. Motor de respaldo Canvas 2D nativo en caso de dispositivos sin WebGL.
   ========================================================================== */

(function () {
  'use strict';

  var canvas = document.getElementById('medical-3d-canvas');
  if (!canvas) return;

  /* ---------- 1. Detección de Capacidades del Dispositivo ---------- */
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var coarse = window.matchMedia('(pointer: coarse)').matches;
  var mem = navigator.deviceMemory || 4;
  var cores = navigator.hardwareConcurrency || 4;
  var saveData = navigator.connection && navigator.connection.saveData;

  function hasWebGL() {
    try {
      var c = document.createElement('canvas');
      return !!(window.WebGLRenderingContext &&
        (c.getContext('webgl') || c.getContext('experimental-webgl')));
    } catch (e) {
      return false;
    }
  }

  // Tier 0: Gama baja/móvil austero | Tier 1: Gama media | Tier 2: Equipo potente
  var tier = (mem <= 2 || cores <= 2 || saveData) ? 0 : ((coarse || mem <= 4 || cores <= 4) ? 1 : 2);

  var CFG = [
    { blobCount: 5, dpr: 1.0,  fps: 30 },
    { blobCount: 6, dpr: 1.25, fps: 45 },
    { blobCount: 7, dpr: 1.5,  fps: 60 }
  ][tier];

  // Configuración de estilo del lienzo: fondo blanco absoluto detrás de todo el contenido
  canvas.style.position = 'fixed';
  canvas.style.inset = '0';
  canvas.style.width = '100vw';
  canvas.style.height = '100vh';
  canvas.style.zIndex = '0';
  canvas.style.pointerEvents = 'none';
  canvas.style.background = '#ffffff';
  canvas.style.backgroundColor = '#ffffff';

  /* ---------- 2. Carga Diferida y Espejos de Three.js (con Fallback 2D) ---------- */
  var CDN_PRIMARY = 'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js';
  var CDN_SECONDARY = 'https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js';

  function loadScript(src, onSuccess, onError) {
    var s = document.createElement('script');
    s.src = src;
    s.async = true;
    s.onload = onSuccess;
    s.onerror = onError;
    document.head.appendChild(s);
  }

  function boot() {
    if (!hasWebGL()) {
      initFallback2D(canvas);
      return;
    }

    if (window.THREE) {
      initChromaticEngine(window.THREE);
      return;
    }

    loadScript(CDN_PRIMARY, function () {
      if (window.THREE) initChromaticEngine(window.THREE);
      else initFallback2D(canvas);
    }, function () {
      loadScript(CDN_SECONDARY, function () {
        if (window.THREE) initChromaticEngine(window.THREE);
        else initFallback2D(canvas);
      }, function () {
        initFallback2D(canvas);
      });
    });
  }

  var start = function () {
    (window.requestIdleCallback || function (cb) { setTimeout(cb, 100); })(boot);
  };

  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start);

  /* ==========================================================================
     3. MOTOR CROMÁTICO CON FÍSICA DE REPULSIÓN (THREE.JS SPRITES)
     ========================================================================== */
  function initChromaticEngine(THREE) {
    var renderer = new THREE.WebGLRenderer({
      canvas: canvas,
      alpha: true,
      antialias: false,
      powerPreference: 'low-power'
    });

    var dpr = Math.min(window.devicePixelRatio || 1, CFG.dpr);
    renderer.setPixelRatio(dpr);
    renderer.setClearColor(0x000000, 0); // Búfer transparente para mostrar el blanco puro del CSS

    var scene = new THREE.Scene();
    scene.background = null;

    var camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.z = 25;

    /* Textura de Resplandor Radial Suave Generada Dinámicamente */
    function createGlowTexture() {
      var sz = 256;
      var c = document.createElement('canvas');
      c.width = sz;
      c.height = sz;
      var ctx = c.getContext('2d');
      var half = sz / 2;
      var g = ctx.createRadialGradient(half, half, 0, half, half, half);
      g.addColorStop(0,    'rgba(255, 255, 255, 1.0)');
      g.addColorStop(0.38, 'rgba(255, 255, 255, 0.65)');
      g.addColorStop(0.72, 'rgba(255, 255, 255, 0.18)');
      g.addColorStop(1.0,  'rgba(255, 255, 255, 0.0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, sz, sz);

      var tex = new THREE.CanvasTexture(c);
      tex.generateMipmaps = false;
      tex.minFilter = THREE.LinearFilter;
      tex.magFilter = THREE.LinearFilter;
      return tex;
    }

    var glowTexture = createGlowTexture();

    // Paleta cromática médica exclusiva: Teal, Rosa Quirúrgico, Cyan y Marino
    var BLOB_DEFS = [
      { r: 15,  g: 118, b: 110, alpha: 0.20, baseRadius: 10.0, px: 0.18, py: 0.22 }, // Verde Teal Quirúrgico Intenso
      { r: 13,  g: 148, b: 136, alpha: 0.18, baseRadius: 8.8,  px: 0.82, py: 0.20 }, // Teal Claro Luminoso
      { r: 255, g: 20,  b: 147, alpha: 0.15, baseRadius: 8.0,  px: 0.70, py: 0.50 }, // Rosa Quirúrgico Neón
      { r: 15,  g: 118, b: 110, alpha: 0.17, baseRadius: 9.2,  px: 0.28, py: 0.76 }, // Verde Teal Base
      { r: 219, g: 39,  b: 119, alpha: 0.13, baseRadius: 7.2,  px: 0.12, py: 0.58 }, // Rosa Magenta Clínico
      { r: 14,  g: 165, b: 233, alpha: 0.14, baseRadius: 8.2,  px: 0.88, py: 0.78 }, // Cyan Respiratorio
      { r: 10,  g: 25,  b: 47,  alpha: 0.07, baseRadius: 7.5,  px: 0.50, py: 0.90 }  // Azul Marino Estructural
    ].slice(0, CFG.blobCount);

    var groupBlobs = new THREE.Group();
    scene.add(groupBlobs);

    var blobs = BLOB_DEFS.map(function (def, i) {
      var mat = new THREE.SpriteMaterial({
        map: glowTexture,
        color: new THREE.Color(def.r / 255, def.g / 255, def.b / 255),
        transparent: true,
        opacity: def.alpha,
        depthWrite: false,
        depthTest: false,
        blending: THREE.NormalBlending
      });

      var sprite = new THREE.Sprite(mat);
      groupBlobs.add(sprite);

      return {
        sprite: sprite,
        def: def,
        x: 0, y: 0,
        vx: 0, vy: 0,
        originX: 0, originY: 0,
        orbitX: 0, orbitY: 0,
        angle: i * 1.15,
        speed: 0.0032 + (i * 0.0007),
        baseOrbit: 1.6 + (i * 0.32)
      };
    });

    /* Medición y dimensiones del mundo */
    var blobHalfH, blobHalfW;

    function measure() {
      var w = Math.max(window.innerWidth || 1, 1);
      var hgt = Math.max(window.innerHeight || 1, 1);
      camera.aspect = w / hgt;
      camera.updateProjectionMatrix();

      blobHalfH = Math.tan((45 / 2) * Math.PI / 180) * camera.position.z;
      blobHalfW = blobHalfH * camera.aspect;

      blobs.forEach(function (b) {
        b.originX = (b.def.px * 2 - 1) * blobHalfW;
        b.originY = -(b.def.py * 2 - 1) * blobHalfH;
        b.orbitX = b.baseOrbit * (blobHalfH / 14);
        b.orbitY = b.orbitX * 0.82;

        var curRadius = b.def.baseRadius * (blobHalfH / 14);
        b.sprite.scale.set(curRadius * 2, curRadius * 2, 1);
      });
    }

    function scatter() {
      blobs.forEach(function (b) {
        b.x = b.originX;
        b.y = b.originY;
        b.vx = 0;
        b.vy = 0;
      });
    }

    var lastW = 0, lastH = 0, rt;
    function resize(force) {
      var w = Math.max(window.innerWidth || 1, 1);
      var hgt = Math.max(window.innerHeight || 1, 1);
      if (!force && w === lastW && hgt === lastH) return;
      lastW = w;
      lastH = hgt;
      renderer.setSize(w, hgt, false);
      measure();
      try {
        renderer.render(scene, camera);
      } catch (e) {}
    }

    window.addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(function () {
        var first = !lastW;
        resize(first);
        if (first) scatter();
      }, 50);
    }, { passive: true });

    resize(true);
    scatter();

    /* Interacción con el puntero (Física de repulsión elástica) */
    var ptrBlob = { x: 9999, y: 9999 };
    var RADIUS_BLOB = coarse ? 10.5 : 8.5;

    function setPtr(e) {
      var w = window.innerWidth, h = window.innerHeight;
      var ndcX = (e.clientX / w) * 2 - 1;
      var ndcY = -(e.clientY / h) * 2 + 1;

      ptrBlob.x = ndcX * blobHalfW;
      ptrBlob.y = ndcY * blobHalfH;
    }

    function clearPtr() {
      ptrBlob.x = 9999;
      ptrBlob.y = 9999;
    }

    window.addEventListener('pointermove', setPtr, { passive: true });
    window.addEventListener('pointerdown', setPtr, { passive: true });
    window.addEventListener('pointerup', function (e) {
      if (e.pointerType !== 'mouse') clearPtr();
    }, { passive: true });
    window.addEventListener('pointercancel', clearPtr, { passive: true });
    document.addEventListener('mouseleave', clearPtr);

    var scrollY = 0;
    if (tier > 0) {
      window.addEventListener('scroll', function () {
        scrollY = window.scrollY || window.pageYOffset;
      }, { passive: true });
    }

    /* Bucle de Animación Continuo */
    var minDt = 1000 / CFG.fps - 2;
    var last = 0, raf = 0, running = false;
    var acc = 0, frames = 0, warm = 0;

    function frame(now) {
      raf = requestAnimationFrame(frame);
      var elapsed = now - last;
      if (elapsed > 500) {
        last = now;
        return;
      }
      if (elapsed < minDt) return;
      last = now;

      var dt = Math.min(elapsed / 1000, 0.05);

      // Desplazamiento por paralaje suave con el scroll
      var targetYBlobs = Math.min(scrollY * 0.002, 3.5);
      groupBlobs.position.y += (targetYBlobs - groupBlobs.position.y) * Math.min(1, dt * 2.8);

      var blobDamp = Math.pow(0.14, dt);
      var blobR2 = RADIUS_BLOB * RADIUS_BLOB;

      for (var bIdx = 0; bIdx < blobs.length; bIdx++) {
        var b = blobs[bIdx];
        b.angle += b.speed * (dt * 60);

        var tx = b.originX + Math.cos(b.angle) * b.orbitX;
        var ty = b.originY + Math.sin(b.angle * 0.85) * b.orbitY;

        var bdx = b.x - ptrBlob.x;
        var bdy = b.y - (ptrBlob.y - groupBlobs.position.y);
        var bd2 = bdx * bdx + bdy * bdy;

        // Repulsión elástica por puntero
        if (bd2 < blobR2 && bd2 > 0.0001) {
          var bdist = Math.sqrt(bd2);
          var bforce = (1 - bdist / RADIUS_BLOB) * 38 * dt;
          b.vx += (bdx / bdist) * bforce;
          b.vy += (bdy / bdist) * bforce;
        }

        // Retorno elástico suave a la órbita natural
        b.vx += (tx - b.x) * (1.1 * dt);
        b.vy += (ty - b.y) * (1.1 * dt);

        b.vx *= blobDamp;
        b.vy *= blobDamp;

        b.x += b.vx;
        b.y += b.vy;

        b.sprite.position.set(b.x, b.y, 0);
      }

      renderer.render(scene, camera);
    }

    function run() {
      if (running) return;
      running = true;
      last = performance.now();
      warm = 0;
      acc = 0;
      frames = 0;
      raf = requestAnimationFrame(frame);
    }

    function stop() {
      running = false;
      cancelAnimationFrame(raf);
    }

    if (reduceMotion) {
      renderer.render(scene, camera);
    } else {
      document.addEventListener('visibilitychange', function () {
        if (document.hidden) {
          stop();
        } else {
          last = performance.now();
          warm = 0;
          acc = 0;
          frames = 0;
          resize(true);
          run();
        }
      });

      canvas.addEventListener('webglcontextlost', function (e) {
        e.preventDefault();
        stop();
      });

      canvas.addEventListener('webglcontextrestored', function () {
        if (window.THREE) {
          try {
            renderer.dispose();
          } catch (err) {}
          initChromaticEngine(window.THREE);
        }
      });

      run();
    }

    window.medical3DInstance = {
      type: 'ChromaticGeminiEngine',
      tier: tier,
      pause: stop,
      resume: run,
      destroy: function () {
        stop();
        renderer.dispose();
      }
    };
  }

  /* ==========================================================================
     4. MOTOR DE RESPALDO NATIVO 2D (HTML5 CANVAS)
     ========================================================================== */
  function initFallback2D(targetCanvas) {
    var ctx = targetCanvas.getContext('2d', { alpha: false });
    if (!ctx) return;

    var width = window.innerWidth;
    var height = window.innerHeight;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var mouse = { x: -1000, y: -1000, radius: 280 };
    var blobs = [];

    function resize() {
      width = window.innerWidth;
      height = window.innerHeight;
      targetCanvas.width = Math.round(width * dpr);
      targetCanvas.height = Math.round(height * dpr);
      targetCanvas.style.width = width + 'px';
      targetCanvas.style.height = height + 'px';
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function createBlobs() {
      var config = [
        { r: 15,  g: 118, b: 110, alpha: 0.20, radius: 400, x: width * 0.18, y: height * 0.22 },
        { r: 13,  g: 148, b: 136, alpha: 0.18, radius: 350, x: width * 0.82, y: height * 0.20 },
        { r: 255, g: 20,  b: 147, alpha: 0.15, radius: 290, x: width * 0.70, y: height * 0.50 },
        { r: 15,  g: 118, b: 110, alpha: 0.17, radius: 370, x: width * 0.28, y: height * 0.76 },
        { r: 219, g: 39,  b: 119, alpha: 0.13, radius: 270, x: width * 0.12, y: height * 0.58 },
        { r: 14,  g: 165, b: 233, alpha: 0.14, radius: 310, x: width * 0.88, y: height * 0.78 },
        { r: 10,  g: 25,  b: 47,  alpha: 0.07, radius: 290, x: width * 0.50, y: height * 0.90 }
      ];

      blobs = config.map(function (c, i) {
        return {
          r: c.r, g: c.g, b: c.b, alpha: c.alpha, radius: c.radius,
          x: c.x, y: c.y,
          originX: c.x, originY: c.y,
          vx: 0, vy: 0,
          angle: i * 1.15,
          speed: 0.0032 + (i * 0.0007),
          orbit: 35 + (i * 7)
        };
      });
    }

    function update() {
      for (var i = 0; i < blobs.length; i++) {
        var b = blobs[i];
        b.angle += b.speed;
        var tx = b.originX + Math.cos(b.angle) * b.orbit;
        var ty = b.originY + Math.sin(b.angle * 0.85) * b.orbit;

        var dx = b.x - mouse.x;
        var dy = b.y - mouse.y;
        var dist = Math.sqrt(dx * dx + dy * dy) || 1;

        if (dist < mouse.radius) {
          var force = (mouse.radius - dist) / mouse.radius;
          b.vx += (dx / dist) * force * 4.5;
          b.vy += (dy / dist) * force * 4.5;
        }

        b.vx += (tx - b.x) * 0.022;
        b.vy += (ty - b.y) * 0.022;
        b.vx *= 0.89;
        b.vy *= 0.89;
        b.x += b.vx;
        b.y += b.vy;
      }
    }

    function render() {
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, width, height);

      for (var i = 0; i < blobs.length; i++) {
        var b = blobs[i];
        var grad = ctx.createRadialGradient(b.x, b.y, 0, b.x, b.y, b.radius);
        grad.addColorStop(0,    'rgba(' + b.r + ',' + b.g + ',' + b.b + ',' + b.alpha + ')');
        grad.addColorStop(0.42, 'rgba(' + b.r + ',' + b.g + ',' + b.b + ',' + (b.alpha * 0.6) + ')');
        grad.addColorStop(0.75, 'rgba(' + b.r + ',' + b.g + ',' + b.b + ',' + (b.alpha * 0.2) + ')');
        grad.addColorStop(1,    'rgba(' + b.r + ',' + b.g + ',' + b.b + ',0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(b.x, b.y, b.radius, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    var running2D = true;
    function animate() {
      if (!running2D) return;
      update();
      render();
      requestAnimationFrame(animate);
    }

    resize();
    createBlobs();

    window.addEventListener('resize', function () {
      resize();
      createBlobs();
    }, { passive: true });

    window.addEventListener('mousemove', function (e) {
      mouse.x = e.clientX;
      mouse.y = e.clientY;
    }, { passive: true });

    window.addEventListener('mouseleave', function () {
      mouse.x = -1000;
      mouse.y = -1000;
    }, { passive: true });

    animate();

    window.medical3DInstance = {
      type: 'Canvas2DFallback',
      pause: function () { running2D = false; },
      resume: function () {
        if (!running2D) {
          running2D = true;
          animate();
        }
      }
    };
  }
})();
