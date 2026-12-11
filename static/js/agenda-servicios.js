(function () {
    'use strict';

    document.addEventListener('DOMContentLoaded', function () {
        const vistaCategorias = document.getElementById('vista-categorias-servicio');
        const vistaEspecialidades = document.getElementById('vista-especialidades-lista');
        const btnAbrirEsp = document.getElementById('btn-explorar-especialidades');
        const btnVolverCat = document.getElementById('btn-volver-categorias');
        const inputBuscador = document.getElementById('buscador-especialidades');
        const btnLimpiarBuscador = document.getElementById('btn-limpiar-buscador-esp');
        const contadorEsp = document.getElementById('contador-especialidades');
        const gridEsp = document.getElementById('grid-especialidades');
        const vacioEsp = document.getElementById('especialidades-sin-resultados');

        if (btnAbrirEsp && vistaCategorias && vistaEspecialidades) {
            btnAbrirEsp.addEventListener('click', function () {
                vistaCategorias.classList.add('hidden');
                vistaEspecialidades.classList.remove('hidden');
                if (inputBuscador) {
                    inputBuscador.focus();
                }
            });
        }

        if (btnVolverCat && vistaCategorias && vistaEspecialidades) {
            btnVolverCat.addEventListener('click', function () {
                vistaEspecialidades.classList.add('hidden');
                vistaCategorias.classList.remove('hidden');
            });
        }

        function normalizar(texto) {
            return (texto || '')
                .toLowerCase()
                .normalize('NFD')
                .replace(/[\u0300-\u036f]/g, '')
                .trim();
        }

        function filtrarEspecialidades() {
            if (!gridEsp) return;
            const termino = normalizar(inputBuscador ? inputBuscador.value : '');
            const cards = gridEsp.querySelectorAll('.especialidad-item');
            let visibles = 0;

            cards.forEach(card => {
                const texto = normalizar(card.dataset.search || card.textContent);
                const coincide = !termino || texto.includes(termino);
                card.classList.toggle('hidden', !coincide);
                if (coincide) visibles += 1;
            });

            if (contadorEsp) {
                contadorEsp.textContent = visibles;
            }
            if (btnLimpiarBuscador) {
                btnLimpiarBuscador.classList.toggle('hidden', !termino);
            }
            if (vacioEsp) {
                vacioEsp.classList.toggle('hidden', visibles > 0);
            }
        }

        if (inputBuscador) {
            inputBuscador.addEventListener('input', filtrarEspecialidades);
        }

        if (btnLimpiarBuscador && inputBuscador) {
            btnLimpiarBuscador.addEventListener('click', function () {
                inputBuscador.value = '';
                filtrarEspecialidades();
                inputBuscador.focus();
            });
        }
    });
})();
