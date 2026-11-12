/* ==========================================================================
   CENTRO MÉDICO ESCOBAR — MOTOR 3D HÍBRIDO ADAPTATIVO
   Combina:
   1. Burbujas Cromáticas Gemini de Fondo (Teal Institucional & Rosa Quirúrgico
      con dinámica orbital y repulsión elástica por física de resortes).
   2. Geometrías Médicas 3D Flotantes (Cruces, Píldoras/Cápsulas, Toroides y
      Moléculas instanciadas en Three.js con iluminación especular, dispersión
      por puntero y paralaje por desplazamiento).
   3. Clasificación por niveles de hardware (Tier 0, 1, 2) y degradación fluida.
   4. Motor de respaldo nativo HTML5 Canvas 2D en caso de falla de red/WebGL.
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
    { count: 12, blobCount: 5, dpr: 1.0,  fps: 30, aa: false, detail: 0 },
    { count: 22, blobCount: 7, dpr: 1.25, fps: 45, aa: false, detail: 1 },
    { count: 38, blobCount: 7, dpr: 1.75, fps: 60, aa: true,  detail: 1 }
  ][tier];

  // Configuración de estilo del lienzo: fondo blanco absoluto detrás de todo el contenido
  canvas.style.position = 'fixed';
  canvas.style.inset = '0';
  canvas.style.width = '100vw';
  canvas.style.height = '100vh';
  canvas.style.zIndex = '0';
  canvas.style.pointerEvents = 'none';
  canvas.style.background = '#ffffff';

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
    // Si el usuario prefiere movimiento reducido, WebGL no existe o falla la red:
    if (!hasWebGL()) {
      initFallback2D(canvas);
      return;
    }

    if (window.THREE) {
      initThreeEngine(window.THREE);
      return;
    }

    // Intentar CDN principal, luego CDN secundario, o caer elegantemente a Canvas 2D
    loadScript(CDN_PRIMARY, function () {
      if (window.THREE) initThreeEngine(window.THREE);
      else initFallback2D(canvas);
    }, function () {
      loadScript(CDN_SECONDARY, function () {
        if (window.THREE) initThreeEngine(window.THREE);
        else initFallback2D(canvas);
      }, function () {
        initFallback2D(canvas);
      });
    });
  }

  var start = function () {
    (window.requestIdleCallback || function (cb) { setTimeout(cb, 120); })(boot);
  };

  if (document.readyState === 'complete') start();
  else window.addEventListener('load', start);

  /* ==========================================================================
     3. MOTOR PRINCIPAL 3D HÍBRIDO (THREE.JS + BURBUJAS CROMÁTICAS GEMINI)
     ========================================================================== */
  function initThreeEngine(THREE) {
    var renderer = new THREE.WebGLRenderer({
      canvas: canvas,
      alpha: true,
      antialias: CFG.aa,
      powerPreference: 'low-power'
    });

    var dpr = Math.min(window.devicePixelRatio || 1, CFG.dpr);
    renderer.setPixelRatio(dpr);
    renderer.setClearColor(0x000000, 0); // Limpieza 100% transparente: evita destellos negros del buffer

    var scene = new THREE.Scene();
    scene.background = null; // Fondo transparente nativo para que el fondo CSS blanco (#ffffff) siempre sea visible

    var camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100);
    camera.position.z = 30;

    // Iluminación de estudio clínico: ambiental equilibrada + 2 luces direccionales
    scene.add(new THREE.AmbientLight(0xffffff, 0.82));

    var dirLight1 = new THREE.DirectionalLight(0xffffff, 0.65);
    dirLight1.position.set(8, 12, 14);
    scene.add(dirLight1);

    var dirLight2 = new THREE.DirectionalLight(0xa5f3fc, 0.35); // Luz de relleno suave cyan
    dirLight2.position.set(-10, -8, 6);
    scene.add(dirLight2);

    /* ----------------------------------------------------------------------
       A. CAPA DE FONDO: BURBUJAS CROMÁTICAS GEMINI (Teal & Rosa Quirúrgico)
       ---------------------------------------------------------------------- */
    // Generar textura de gradiente radial suave en lienzo fuera de pantalla (256x256)
    function createGlowTexture() {
      var sz = 256;
      var c = document.createElement('canvas');
      c.width = sz;
      c.height = sz;
      var ctx = c.getContext('2d');
      var half = sz / 2;
      var g = ctx.createRadialGradient(half, half, 0, half, half, half);
      g.addColorStop(0,    'rgba(255, 255, 255, 1.0)');
      g.addColorStop(0.42, 'rgba(255, 255, 255, 0.62)');
      g.addColorStop(0.78, 'rgba(255, 255, 255, 0.20)');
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

    // Paleta de colores orgánicos de la clínica
    var BLOB_DEFS = [
      { r: 15,  g: 118, b: 110, alpha: 0.22, baseRadius: 10.5, px: 0.18, py: 0.22 }, // Verde Teal Intenso
      { r: 13,  g: 148, b: 136, alpha: 0.18, baseRadius: 9.0,  px: 0.82, py: 0.20 }, // Teal Claro Luminoso
      { r: 255, g: 20,  b: 147, alpha: 0.16, baseRadius: 8.2,  px: 0.70, py: 0.50 }, // Rosa Quirúrgico Neón
      { r: 15,  g: 118, b: 110, alpha: 0.18, baseRadius: 9.8,  px: 0.30, py: 0.75 }, // Verde Teal Base
      { r: 219, g: 39,  b: 119, alpha: 0.14, baseRadius: 7.5,  px: 0.12, py: 0.58 }, // Rosa Magenta
      { r: 14,  g: 165, b: 233, alpha: 0.14, baseRadius: 8.5,  px: 0.88, py: 0.80 }, // Cyan Clínico
      { r: 10,  g: 25,  b: 47,  alpha: 0.08, baseRadius: 8.0,  px: 0.50, py: 0.90 }  // Azul Marino Estructural
    ].slice(0, CFG.blobCount);

    var groupBlobs = new THREE.Group();
    groupBlobs.position.z = -12; // En el fondo, detrás de los objetos 3D
    groupBlobs.renderOrder = 0;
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
        speed: 0.0035 + (i * 0.0008),
        baseOrbit: 1.8 + (i * 0.35)
      };
    });

    /* ----------------------------------------------------------------------
       B. CAPA DE PRIMER PLANO: ELEMENTOS MÉDICOS 3D FLOTANTES (INSTANCIADOS)
       ---------------------------------------------------------------------- */
    var d = CFG.detail;

    // 1. Cruz Médica 3D (ExtrudeGeometry)
    var cs = new THREE.Shape(), a = 0.48, b = 1.45;
    cs.moveTo(-a, -b); cs.lineTo(a, -b); cs.lineTo(a, -a); cs.lineTo(b, -a);
    cs.lineTo(b, a);   cs.lineTo(a, a);   cs.lineTo(a, b);   cs.lineTo(-a, b);
    cs.lineTo(-a, a);  cs.lineTo(-b, a);  cs.lineTo(-b, -a); cs.lineTo(-a, -a);
    cs.closePath();
    var crossGeo = new THREE.ExtrudeGeometry(cs, { depth: 0.55, bevelEnabled: false });
    crossGeo.center();

    // 2. Cápsula / Píldora Médica (LatheGeometry)
    var pts = [], pr = 0.55, ph = 1.1, seg = d ? 6 : 4, i, t;
    for (i = seg; i >= 0; i--) {
      t = (i / seg) * Math.PI / 2;
      pts.push(new THREE.Vector2(Math.cos(t) * pr, -ph / 2 - Math.sin(t) * pr));
    }
    for (i = 0; i <= seg; i++) {
      t = (i / seg) * Math.PI / 2;
      pts.push(new THREE.Vector2(Math.cos(t) * pr,  ph / 2 + Math.sin(t) * pr));
    }
    var pillGeo = new THREE.LatheGeometry(pts, d ? 12 : 8);

    // 3. Toroide / Anillo Celular
    var ringGeo = new THREE.TorusGeometry(0.9, 0.26, d ? 8 : 6, d ? 16 : 10);

    // 4. Molécula / Nodo Icosaédrico
    var moleGeo = new THREE.IcosahedronGeometry(0.75, d);

    // Paleta de los elementos 3D: Teal, Cyan, Rosa Quirúrgico Neón, Navy y Blanco Glaseado
    var palette = [
      new THREE.Color(0x0f766e), // Teal Intenso
      new THREE.Color(0x0d9488), // Teal Claro
      new THREE.Color(0xff1493), // Rosa Neón Quirúrgico
      new THREE.Color(0x06b6d4), // Cyan Clínico
      new THREE.Color(0x0a192f), // Midnight Navy
      new THREE.Color(0xec4899), // Rosa Magenta
      new THREE.Color(0xf1f5f9)  // Blanco Glaseado
    ];

    var group3D = new THREE.Group();
    group3D.renderOrder = 1;
    scene.add(group3D);

    var vw = window.innerWidth, vh = window.innerHeight;
    var area = Math.min(Math.max((vw * vh) / (1440 * 900), 0.5), 1.1);
    var total3D = Math.round(CFG.count * area);
    var perGeo = Math.max(2, Math.ceil(total3D / 4));

    var dummy = new THREE.Object3D();
    var mat3D = new THREE.MeshPhongMaterial({
      color: 0xffffff,
      shininess: 45,
      specular: 0x444444,
      transparent: true,
      opacity: 0.86
    });

    var sets = [crossGeo, pillGeo, ringGeo, moleGeo].map(function (geo) {
      var mesh = new THREE.InstancedMesh(geo, mat3D, perGeo);
      var items = [];
      for (var k = 0; k < perGeo; k++) {
        mesh.setColorAt(k, palette[(Math.random() * palette.length) | 0]);
        items.push({
          x: 0, y: 0, z: 0,
          vx: 0, vy: 0,
          bx: (Math.random() - 0.5) * 0.5,
          by: (Math.random() - 0.5) * 0.45,
          rx: Math.random() * Math.PI * 2,
          ry: Math.random() * Math.PI * 2,
          rz: Math.random() * Math.PI * 2,
          sx: (Math.random() - 0.5) * 0.5,
          sy: (Math.random() - 0.5) * 0.5,
          sz: (Math.random() - 0.5) * 0.35,
          s: 0.65 + Math.random() * 0.75
        });
      }
      mesh.instanceColor.needsUpdate = true;
      mesh.frustumCulled = false;
      group3D.add(mesh);
      return { mesh: mesh, items: items, active: perGeo };
    });

    /* ----------------------------------------------------------------------
       C. CÁLCULO DE DIMENSIONES Y DISTRIBUCIÓN ESPACIAL
       ---------------------------------------------------------------------- */
    var halfH, halfW, bx, by;
    var blobHalfH, blobHalfW;

    function measure() {
      var w = window.innerWidth, hgt = window.innerHeight;
      camera.aspect = w / hgt;
      camera.updateProjectionMatrix();

      // Dimensiones visibles a profundidad z = 0 (capa 3D)
      halfH = Math.tan((45 / 2) * Math.PI / 180) * camera.position.z;
      halfW = halfH * camera.aspect;
      bx = halfW * 1.15;
      by = halfH * 1.30;

      // Dimensiones visibles a profundidad z = -12 (capa de burbujas de fondo)
      var blobDist = camera.position.z - groupBlobs.position.z;
      blobHalfH = Math.tan((45 / 2) * Math.PI / 180) * blobDist;
      blobHalfW = blobHalfH * camera.aspect;

      // Reubicar orígenes y tamaños de las burbujas cromáticas al nuevo tamaño de ventana
      blobs.forEach(function (b) {
        b.originX = (b.def.px * 2 - 1) * blobHalfW;
        b.originY = -(b.def.py * 2 - 1) * blobHalfH;
        b.orbitX = b.baseOrbit * (blobHalfH / 18);
        b.orbitY = b.orbitX * 0.85;

        var curRadius = b.def.baseRadius * (blobHalfH / 18);
        b.sprite.scale.set(curRadius * 2, curRadius * 2, 1);
      });
    }

    function scatter() {
      var narrow = camera.aspect < 1 ? 0.75 : 1.0;
      sets.forEach(function (st) {
        st.items.forEach(function (o) {
          o.x = (Math.random() * 2 - 1) * bx;
          o.y = (Math.random() * 2 - 1) * by;
          o.z = -5 + Math.random() * 10;
          o.vx = o.bx;
          o.vy = o.by;
          o.s0 = o.s * narrow;
        });
      });

      blobs.forEach(function (b) {
        b.x = b.originX;
        b.y = b.originY;
        b.vx = 0;
        b.vy = 0;
      });
    }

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

    var lastW = 0, lastH = 0, rt;
    window.addEventListener('resize', function () {
      clearTimeout(rt);
      rt = setTimeout(function () {
        var first = !lastW;
        resize(first);
        if (first) {
          scatter();
        } else {
          // Mantener partículas dentro de los nuevos límites tras el resize
          sets.forEach(function (st) {
            st.items.forEach(function (o) {
              if (o.x > bx) o.x = bx * 0.9;
              if (o.x < -bx) o.x = -bx * 0.9;
              if (o.y > by) o.y = by * 0.9;
              if (o.y < -by) o.y = -by * 0.9;
            });
          });
        }
      }, 50);
    }, { passive: true });

    resize(true);
    scatter();

    /* ----------------------------------------------------------------------
       D. INTERACCIÓN SINCRONIZADA: REPULSIÓN DE BURBUJAS Y DISPERSIÓN 3D
       ---------------------------------------------------------------------- */
    var ptr3D = { x: 9999, y: 9999 };
    var ptrBlob = { x: 9999, y: 9999 };
    var RADIUS_3D = coarse ? 5.8 : 4.6;
    var RADIUS_BLOB = coarse ? 11.5 : 9.5;

    function setPtr(e) {
      var w = window.innerWidth, h = window.innerHeight;
      var ndcX = (e.clientX / w) * 2 - 1;
      var ndcY = -(e.clientY / h) * 2 + 1;

      // Coordenadas del puntero proyectadas en capa 3D (z = 0)
      ptr3D.x = ndcX * halfW;
      ptr3D.y = ndcY * halfH;

      // Coordenadas del puntero proyectadas en capa de burbujas (z = -12)
      ptrBlob.x = ndcX * blobHalfW;
      ptrBlob.y = ndcY * blobHalfH;
    }

    function clearPtr() {
      ptr3D.x = 9999;
      ptr3D.y = 9999;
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

    /* ----------------------------------------------------------------------
       E. BUCLE DE ANIMACIÓN CON FÍSICA INTEGRADA Y DEGRADACIÓN ADAPTATIVA
       ---------------------------------------------------------------------- */
    var minDt = 1000 / CFG.fps - 2;
    var last = 0, raf = 0, running = false;
    var acc = 0, frames = 0, warm = 0, level = 0;

    function degrade() {
      level++;
      if (level === 1) {
        sets.forEach(function (st) {
          st.active = Math.max(2, Math.floor(st.active * 0.55));
          st.mesh.count = st.active;
        });
      } else if (level === 2) {
        dpr = 1.0;
        renderer.setPixelRatio(1.0);
        resize(true);
      } else {
        // En nivel 3 mantenemos WebGL con el mínimo absoluto de instancias (nunca intentar getContext('2d'))
        sets.forEach(function (st) {
          st.active = 2;
          st.mesh.count = 2;
        });
        CFG.fps = 30;
        minDt = 1000 / 30 - 2;
      }
    }

    function frame(now) {
      raf = requestAnimationFrame(frame);
      var elapsed = now - last;
      if (elapsed > 500) {
        // Si hubo suspensión, minimización o salto grande de tiempo, descartar acumulación
        last = now;
        return;
      }
      if (elapsed < minDt) return;
      last = now;

      // Monitor de salud de rendimiento (tras 1.5 s de inicio)
      warm += elapsed;
      if (warm > 1500 && elapsed < 350) {
        acc += elapsed;
        frames++;
        if (frames >= 60) {
          if ((acc / frames) > (1000 / CFG.fps) * 1.55) degrade();
          acc = 0;
          frames = 0;
        }
      }

      var dt = Math.min(elapsed / 1000, 0.05);

      // Desplazamiento por paralaje suave con profundidad diferenciada
      var targetY3D = Math.min(scrollY * 0.0028, 5.0);
      group3D.position.y += (targetY3D - group3D.position.y) * Math.min(1, dt * 3.5);

      var targetYBlobs = Math.min(scrollY * 0.0014, 2.5); // Las burbujas de fondo se mueven a velocidad menor
      groupBlobs.position.y += (targetYBlobs - groupBlobs.position.y) * Math.min(1, dt * 2.5);

      /* --- 1. Física de las Burbujas Cromáticas Gemini (Fondo) --- */
      var blobDamp = Math.pow(0.12, dt);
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
          var bforce = (1 - bdist / RADIUS_BLOB) * 35 * dt;
          b.vx += (bdx / bdist) * bforce;
          b.vy += (bdy / bdist) * bforce;
        }

        // Retorno elástico (Spring Physics)
        b.vx += (tx - b.x) * (1.2 * dt);
        b.vy += (ty - b.y) * (1.2 * dt);

        b.vx *= blobDamp;
        b.vy *= blobDamp;

        b.x += b.vx;
        b.y += b.vy;

        b.sprite.position.set(b.x, b.y, 0);
      }

      /* --- 2. Física de los Elementos Médicos 3D (Primer Plano) --- */
      var damp3D = Math.pow(0.15, dt);
      var R2_3D = RADIUS_3D * RADIUS_3D;

      for (var s = 0; s < sets.length; s++) {
        var st = sets[s], mesh = st.mesh;
        for (var k = 0; k < st.active; k++) {
          var o = st.items[k];

          var dx = o.x - ptr3D.x;
          var dy = o.y - (ptr3D.y - group3D.position.y);
          var d2 = dx * dx + dy * dy;

          // Dispersión 3D al interactuar con el puntero
          if (d2 < R2_3D && d2 > 0.0001) {
            var dist = Math.sqrt(d2);
            var f = (1 - dist / RADIUS_3D) * 55 * dt;
            o.vx += (dx / dist) * f;
            o.vy += (dy / dist) * f;
          }

          // Retorno elástico a la deriva basal suave
          o.vx = o.bx + (o.vx - o.bx) * damp3D;
          o.vy = o.by + (o.vy - o.by) * damp3D;

          o.x += o.vx * dt;
          o.y += o.vy * dt;

          // Envoltura cíclica suave de bordes
          if (o.x > bx) o.x = -bx; else if (o.x < -bx) o.x = bx;
          if (o.y > by) o.y = -by; else if (o.y < -by) o.y = by;

          // Rotación continua multi-eje
          o.rx += o.sx * dt;
          o.ry += o.sy * dt;
          o.rz += o.sz * dt;

          dummy.position.set(o.x, o.y, o.z);
          dummy.rotation.set(o.rx, o.ry, o.rz);
          dummy.scale.setScalar(o.s0 || o.s);
          dummy.updateMatrix();
          mesh.setMatrixAt(k, dummy.matrix);
        }
        mesh.instanceMatrix.needsUpdate = true;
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

    // Si el usuario prefiere movimiento reducido, renderiza un solo cuadro quieto y pausa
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
          initThreeEngine(window.THREE);
        }
      });

      run();
    }

    window.medical3DInstance = {
      type: 'ThreeHybrid',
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
     Se activa automáticamente si no hay WebGL disponible o si Three.js no carga.
     ========================================================================== */
  function initFallback2D(targetCanvas) {
    var ctx = targetCanvas.getContext('2d', { alpha: false });
    if (!ctx) return;

    var width = window.innerWidth;
    var height = window.innerHeight;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    var mouse = { x: -1000, y: -1000, radius: 320 };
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
        { r: 15,  g: 118, b: 110, alpha: 0.22, radius: 420, x: width * 0.18, y: height * 0.22 },
        { r: 13,  g: 148, b: 136, alpha: 0.18, radius: 360, x: width * 0.82, y: height * 0.20 },
        { r: 255, g: 20,  b: 147, alpha: 0.15, radius: 300, x: width * 0.70, y: height * 0.50 },
        { r: 15,  g: 118, b: 110, alpha: 0.18, radius: 390, x: width * 0.30, y: height * 0.75 },
        { r: 219, g: 39,  b: 119, alpha: 0.14, radius: 280, x: width * 0.12, y: height * 0.58 },
        { r: 14,  g: 165, b: 233, alpha: 0.12, radius: 320, x: width * 0.88, y: height * 0.80 },
        { r: 10,  g: 25,  b: 47,  alpha: 0.08, radius: 310, x: width * 0.50, y: height * 0.90 }
      ];

      blobs = config.map(function (c, i) {
        return {
          r: c.r, g: c.g, b: c.b, alpha: c.alpha, radius: c.radius,
          x: c.x, y: c.y,
          originX: c.x, originY: c.y,
          vx: 0, vy: 0,
          angle: i * 1.15,
          speed: 0.0035 + (i * 0.0008),
          orbit: 40 + (i * 8)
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
          b.vx += (dx / dist) * force * 5.0;
          b.vy += (dy / dist) * force * 5.0;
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
        grad.addColorStop(0.45, 'rgba(' + b.r + ',' + b.g + ',' + b.b + ',' + (b.alpha * 0.6) + ')');
        grad.addColorStop(0.80, 'rgba(' + b.r + ',' + b.g + ',' + b.b + ',' + (b.alpha * 0.2) + ')');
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
