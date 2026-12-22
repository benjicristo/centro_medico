(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const modalEl = document.getElementById('sedeFormModal');
        const mapEl = document.getElementById('map');
        if (!modalEl || !mapEl || typeof L === 'undefined') return;

        const latInput = document.getElementById('id_latitud');
        const lngInput = document.getElementById('id_longitud');
        const dirInput = document.getElementById('id_direccion');
        const baseInput = document.getElementById('sede_direccion_mapa_base');
        const detallesInput = document.getElementById('input_detalles_sede');
        const coordsDisplay = document.getElementById('coords-display-sede');

        let map = null;
        let marker = null;
        let streetLayer = null;
        let satelliteLayer = null;
        let hybridGroup = null;

        // Pre-cargar base y detalles si el campo ya contiene "[Detalles: ...]"
        if (dirInput && dirInput.value) {
            const match = dirInput.value.match(/^(.*?)\s*\[Detalles:\s*(.*?)\]\s*$/);
            if (match) {
                if (baseInput) baseInput.value = match[1].trim();
                if (detallesInput) detallesInput.value = match[2].trim();
            } else if (baseInput) {
                baseInput.value = dirInput.value.trim();
            }
        }

        function combinarDireccionSede() {
            if (!dirInput) return;
            const base = baseInput ? baseInput.value.trim() : '';
            const detalles = detallesInput ? detallesInput.value.trim() : '';

            if (base && detalles) {
                dirInput.value = `${base} [Detalles: ${detalles}]`;
            } else if (base) {
                dirInput.value = base;
            } else if (detalles) {
                dirInput.value = detalles;
            }
        }

        function actualizarCoordsDisplay(lat, lng) {
            if (latInput) latInput.value = lat.toFixed(6);
            if (lngInput) lngInput.value = lng.toFixed(6);
            if (coordsDisplay) {
                coordsDisplay.textContent = `Lat: ${lat.toFixed(4)} | Lng: ${lng.toFixed(4)}`;
            }
        }

        function obtenerDireccionGeocodificada(lat, lng) {
            if (coordsDisplay) {
                coordsDisplay.innerHTML = '<span class="text-primary font-bold"><i class="fa-solid fa-spinner fa-spin mr-1"></i> Buscando dirección exacta...</span>';
            }
            fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}`)
                .then(res => res.json())
                .then(data => {
                    if (data && data.display_name && baseInput) {
                        baseInput.value = data.display_name;
                        combinarDireccionSede();
                    } else if (baseInput) {
                        baseInput.value = `Ubicación en mapa (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
                        combinarDireccionSede();
                    }
                    if (coordsDisplay) {
                        coordsDisplay.textContent = `Lat: ${lat.toFixed(4)} | Lng: ${lng.toFixed(4)}`;
                    }
                })
                .catch(() => {
                    if (baseInput && !baseInput.value) {
                        baseInput.value = `Ubicación en mapa (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
                        combinarDireccionSede();
                    }
                    if (coordsDisplay) {
                        coordsDisplay.textContent = `Lat: ${lat.toFixed(4)} | Lng: ${lng.toFixed(4)}`;
                    }
                });
        }

        function parseCoord(val, fallback) {
            if (!val) return fallback;
            const parsed = parseFloat(String(val).replace(',', '.').trim());
            return isNaN(parsed) ? fallback : parsed;
        }

        function inicializarMapa() {
            const initialLat = parseCoord(latInput && latInput.value, -16.5000);
            const initialLng = parseCoord(lngInput && lngInput.value, -68.1500);

            if (!map) {
                map = L.map('map').setView([initialLat, initialLng], 14);

                streetLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: 'Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ, TomTom',
                });

                satelliteLayer = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: 'Tiles &copy; Esri',
                });

                const labelsOverlay = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}', {
                    maxZoom: 19,
                    attribution: 'Tiles &copy; Esri',
                });

                hybridGroup = L.layerGroup([satelliteLayer, labelsOverlay]);
                streetLayer.addTo(map);

                L.control.layers({
                    '🗺️ Calles': streetLayer,
                    '🛰️ Vista Satelital': satelliteLayer,
                    '🏷️ Vista Híbrida': hybridGroup,
                }, null, { position: 'topright' }).addTo(map);

                marker = L.marker([initialLat, initialLng], { draggable: true }).addTo(map);
                actualizarCoordsDisplay(initialLat, initialLng);

                map.on('click', function (e) {
                    marker.setLatLng(e.latlng);
                    actualizarCoordsDisplay(e.latlng.lat, e.latlng.lng);
                    obtenerDireccionGeocodificada(e.latlng.lat, e.latlng.lng);
                });

                marker.on('dragend', function () {
                    const pos = marker.getLatLng();
                    actualizarCoordsDisplay(pos.lat, pos.lng);
                    obtenerDireccionGeocodificada(pos.lat, pos.lng);
                });
            }

            setTimeout(() => {
                if (map) map.invalidateSize();
            }, 180);
        }

        function cambiarCapaMapa(tipo) {
            if (!map) return;
            if (map.hasLayer(streetLayer)) map.removeLayer(streetLayer);
            if (map.hasLayer(satelliteLayer)) map.removeLayer(satelliteLayer);
            if (map.hasLayer(hybridGroup)) map.removeLayer(hybridGroup);

            if (tipo === 'satelite') satelliteLayer.addTo(map);
            else if (tipo === 'hibrido') hybridGroup.addTo(map);
            else streetLayer.addTo(map);

            document.querySelectorAll('[data-sede-map-layer]').forEach(b => {
                b.classList.toggle('activo', b.getAttribute('data-sede-map-layer') === tipo);
            });
        }

        document.querySelectorAll('[data-sede-map-layer]').forEach(btn => {
            btn.addEventListener('click', function () {
                cambiarCapaMapa(this.getAttribute('data-sede-map-layer'));
            });
        });

        detallesInput?.addEventListener('input', combinarDireccionSede);
        dirInput?.addEventListener('input', function () {
            const match = (dirInput.value || '').match(/^(.*?)\s*\[Detalles:\s*(.*?)\]\s*$/);
            if (baseInput) baseInput.value = match ? match[1].trim() : dirInput.value.trim();
        });

        modalEl.addEventListener('shown.bs.modal', inicializarMapa);
        if (modalEl.classList.contains('show')) {
            inicializarMapa();
        }
    });
})();
