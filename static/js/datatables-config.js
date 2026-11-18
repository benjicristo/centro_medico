/**
 * Sistema Estandarizado de DataTables M3 / AdminLTE (Reescrito desde Cero)
 * Formato unificado y nativo de reportes para Excel, CSV e Impresión Membretada.
 */

if (window.jQuery && $.fn && $.fn.dataTable) {
    function esColumnaValidaExportacion(idx, data, node) {
        if (!node) return true;
        var $n = $(node);
        if ($n.hasClass('no-print') || $n.hasClass('no-export')) return false;
        var txt = $n.text().trim().toLowerCase();
        // Excluir columnas interactivas o de botones:
        // 'acciones', 'acciones de seguridad', 'metadatos', 'opciones' o exactamente 'acción'/'accion'
        if (txt.includes('acciones') || txt.includes('metadatos') || txt.includes('opciones') || txt === 'acción' || txt === 'accion') {
            return false;
        }
        return true;
    }

    var exportFormatTabular = {
        body: function (data, rowIdx, colIdx, node) {
            if (!node) return (data || '');
            var $node = $(node);
            var $clone = $node.clone();
            
            // 1. Eliminar botones, formularios y elementos marcados para no exportar
            $clone.find('button, form, input, select, .btn, .btn-action-icon, .no-export, .no-print').remove();
            
            // 2. Extraer nombre y correo si es celda combinada de Personal/Usuario
            var $flexCol = $clone.find('.flex-col');
            if ($flexCol.length) {
                var $spans = $flexCol.find('span');
                if ($spans.length >= 2) {
                    var nombre = $spans.eq(0).text().replace(/\s+/g, ' ').trim();
                    var $emailClone = $spans.eq(1).clone();
                    $emailClone.find('i, svg').remove();
                    var correo = $emailClone.text().replace(/\s+/g, ' ').trim();
                    
                    if (correo.indexOf('@') !== -1) {
                        return nombre + '|||' + correo;
                    }
                }
            }
            
            // 3. Eliminar avatares (fotos img o divs circulares con inicial), NUNCA spans ni badges
            $clone.find('img, div.w-10, div.w-8, div.rounded-full, div[class*="avatar"]').remove();
            
            // 4. Eliminar iconos (fontawesome, svg) de cualquier celda
            $clone.find('i, svg').remove();
            
            // 5. Retornar texto plano limpio (conservando intactos los badges de Rol, Sede Asignada y Estado)
            return $clone.text().replace(/\s+/g, ' ').trim();
        },
        header: function (data, rowIdx, colIdx, node) {
            if (!node) return (data || '');
            var $clone = $(node).clone();
            $clone.find('button, form, i, svg').remove();
            return $clone.text().replace(/\s+/g, ' ').trim();
        }
    };

    function procesarDatosTabulares(exportData) {
        if (!exportData || !exportData.body || !exportData.header) return;
        
        // Buscar si alguna columna tiene valores con el delimitador '|||'
        var splitColIndex = -1;
        for (var c = 0; c < exportData.header.length; c++) {
            var hasDelimiter = exportData.body.some(function(row) {
                return typeof row[c] === 'string' && row[c].indexOf('|||') !== -1;
            });
            if (hasDelimiter) {
                splitColIndex = c;
                break;
            }
        }
        
        // Si encontramos una columna combinada que debe separarse
        if (splitColIndex !== -1) {
            // 1. Reemplazar encabezado 'Personal / Usuario' por 'Nombre Completo'
            // e insertar 'Correo Electrónico' inmediatamente a la derecha
            exportData.header[splitColIndex] = 'Nombre Completo';
            exportData.header.splice(splitColIndex + 1, 0, 'Correo Electrónico');
            
            // 2. Dividir cada fila en dos columnas independientes
            exportData.body.forEach(function(row) {
                var rawVal = row[splitColIndex] || '';
                var partes = (typeof rawVal === 'string') ? rawVal.split('|||') : [rawVal, ''];
                var nombre = (partes[0] || '').trim();
                var correo = (partes[1] || '').trim();
                
                row[splitColIndex] = nombre;
                row.splice(splitColIndex + 1, 0, correo);
            });
        }
        
        // Limpieza de caracteres invisibles o de control
        for (var r = 0; r < exportData.body.length; r++) {
            for (var k = 0; k < exportData.body[r].length; k++) {
                if (typeof exportData.body[r][k] === 'string') {
                    exportData.body[r][k] = exportData.body[r][k]
                        .replace(/\uFEFF/g, '')
                        .replace(/[\u200B-\u200D\uFEFF]/g, '')
                        .trim();
                }
            }
        }
    }

    $.extend(true, $.fn.dataTable.defaults, {
        responsive: false,
        autoWidth: false,
        scrollX: false,
        pageLength: 10,
        lengthMenu: [[10, 25, 50, 100], [10, 25, 50, 100]],
        dom: '<"dt-header p-4 border-b border-card flex flex-col md:flex-row items-center justify-between gap-3 bg-slate-500/5"lBf><"table-responsive w-full overflow-x-auto my-0"t><"dt-footer p-4 border-t border-card flex flex-col md:flex-row items-center justify-between gap-3 bg-slate-500/5"ip>',
        language: {
            processing: "Procesando registros...",
            search: "",
            searchPlaceholder: "Buscar en esta tabla...",
            lengthMenu: "Mostrar _MENU_ registros",
            info: "Mostrando _START_ a _END_ de _TOTAL_ registros",
            infoEmpty: "Mostrando 0 a 0 de 0 registros",
            infoFiltered: "(filtrado de _MAX_ registros totales)",
            loadingRecords: "Cargando datos...",
            zeroRecords: "No se encontraron resultados",
            emptyTable: "No hay información disponible",
            paginate: {
                first: '<i class="fa-solid fa-angles-left"></i>',
                previous: '<i class="fa-solid fa-chevron-left"></i>',
                next: '<i class="fa-solid fa-chevron-right"></i>',
                last: '<i class="fa-solid fa-angles-right"></i>'
            }
        },
        buttons: [
            // 1. Exportador CSV Estándar con UTF-8 BOM para Tableau Public / BI
            {
                extend: 'csvHtml5',
                text: '<i class="fa-solid fa-file-csv text-emerald-600"></i> CSV',
                className: 'btn btn-sm btn-outline-secondary rounded-xl font-bold border border-card text-subtitle-custom hover:bg-primary-rgba hover:text-primary transition-all',
                charset: 'utf-8',
                bom: true,
                action: function (e, dt, button, config) {
                    this.processing(true);
                    var exportData = dt.buttons.exportData(config.exportOptions);
                    
                    // Separar columnas combinadas (Nombre Completo y Correo Electrónico) y limpiar datos
                    procesarDatosTabulares(exportData);
                    
                    // Estructura tabular pura: Fila 1 es encabezado de campos (sin títulos decorativos arriba)
                    var sep = ',';
                    var boundary = '"';
                    var newline = '\r\n';
                    
                    function escapeCsvCell(val) {
                        if (val === null || val === undefined) val = '';
                        val = ('' + val).replace(/"/g, '""');
                        if (val.indexOf(sep) !== -1 || val.indexOf(boundary) !== -1 || val.indexOf('\n') !== -1 || val.indexOf('\r') !== -1) {
                            val = boundary + val + boundary;
                        }
                        return val;
                    }
                    
                    var csvLines = [];
                    // Fila 1: Nombres de campo limpios (Tableau detecta automáticamente esta fila como esquema)
                    csvLines.push(exportData.header.map(escapeCsvCell).join(sep));
                    
                    // Filas 2..N: Datos limpios
                    exportData.body.forEach(function (row) {
                        csvLines.push(row.map(escapeCsvCell).join(sep));
                    });
                    
                    var csvString = csvLines.join(newline);
                    var blob = new Blob(['\uFEFF' + csvString], { type: 'text/csv;charset=utf-8;' });
                    
                    var $cfg = $('#report-config-data');
                    var baseName = ($cfg.length && $cfg.attr('data-subtitle')) ? $cfg.attr('data-subtitle').toLowerCase().replace(/\s+/g, '_') : 'reporte';
                    var nowStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
                    var filename = baseName + '_' + nowStr + '.csv';
                    
                    $.fn.dataTable.fileSave(blob, filename);
                    this.processing(false);
                },
                exportOptions: {
                    columns: esColumnaValidaExportacion,
                    format: exportFormatTabular
                }
            },

            // 2. Exportador Excel Valido OpenXML
            {
                extend: 'excelHtml5',
                text: '<i class="fa-solid fa-file-excel text-emerald-600"></i> Excel',
                className: 'btn btn-sm btn-outline-secondary rounded-xl font-bold border border-card text-subtitle-custom hover:bg-primary-rgba hover:text-primary transition-all',
                title: null, // Sin fila de título decorativo arriba para compatibilidad con BI y Tableau
                filename: function () {
                    var $cfg = $('#report-config-data');
                    var sub = ($cfg.length && $cfg.attr('data-subtitle')) ? $cfg.attr('data-subtitle').toLowerCase().replace(/\s+/g, '_') : 'reporte';
                    var nowStr = new Date().toISOString().slice(0, 10).replace(/-/g, '');
                    return sub + '_' + nowStr;
                },
                autoFilter: true,
                sheetName: 'Datos',
                customizeData: function (exportData) {
                    procesarDatosTabulares(exportData);
                },
                exportOptions: {
                    columns: esColumnaValidaExportacion,
                    format: exportFormatTabular
                }
            },

            // 3. Impresión Membretada de Alta Fidelidad
            {
                text: '<i class="fa-solid fa-print text-primary"></i> Imprimir',
                className: 'btn btn-sm btn-outline-secondary rounded-xl font-bold border border-card text-subtitle-custom hover:bg-primary-rgba hover:text-primary transition-all',
                action: function (e, dt, button, config) {
                    var exportData = dt.buttons.exportData({
                        columns: esColumnaValidaExportacion,
                        modifier: { page: 'all' },
                        format: {
                            body: function (data, row, column, node) {
                                if (!node) return data;
                                var $clone = $(node).clone();
                                $clone.find('button, form, input, select, .btn, .no-print').remove();
                                return $clone.html();
                            },
                            header: function (data, row, column, node) {
                                return node ? $(node).text().trim() : (data || '');
                            }
                        }
                    });

                    var tableHtml = '<table class="table table-bordered align-middle full-data-table" id="printReportTable"><thead><tr>';
                    exportData.header.forEach(function(h) { tableHtml += '<th>' + h + '</th>'; });
                    tableHtml += '</tr></thead><tbody>';
                    exportData.body.forEach(function(row) {
                        tableHtml += '<tr>';
                        row.forEach(function(cell) { tableHtml += '<td>' + cell + '</td>'; });
                        tableHtml += '</tr>';
                    });
                    tableHtml += '</tbody></table>';

                    var now = new Date();
                    var fechaStr = now.toLocaleDateString('es-ES') + ' ' + now.toLocaleTimeString('es-ES', {hour: '2-digit', minute:'2-digit'});

                    var $cfg = $('#report-config-data');
                    var mostrarLogo = $cfg.length ? ($cfg.attr('data-mostrar-logo') === 'true') : true;
                    var mostrarSede = $cfg.length ? ($cfg.attr('data-mostrar-sede') === 'true') : true;
                    var mostrarFecha = $cfg.length ? ($cfg.attr('data-mostrar-fecha') === 'true') : true;
                    var usarColorTema = $cfg.length ? ($cfg.attr('data-usar-color-tema') === 'true') : false;

                    var reportTitle = ($cfg.length && $cfg.attr('data-title')) ? $cfg.attr('data-title') : 'CENTRO MÉDICO';
                    var reportSubtitle = ($cfg.length && $cfg.attr('data-subtitle')) ? $cfg.attr('data-subtitle') : 'GESTIÓN DE SALUD INTEGRAL DE EXCELENCIA';
                    var reportLogo = ($cfg.length && $cfg.attr('data-logo')) ? $cfg.attr('data-logo') : '';
                    var reportNit = ($cfg.length && $cfg.attr('data-nit')) ? $cfg.attr('data-nit') : '';
                    var reportTel = ($cfg.length && $cfg.attr('data-telefono')) ? $cfg.attr('data-telefono') : '';
                    var reportDir = ($cfg.length && $cfg.attr('data-direccion')) ? $cfg.attr('data-direccion') : '';
                    var reportSede = ($cfg.length && $cfg.attr('data-sede-nombre')) ? $cfg.attr('data-sede-nombre') : '';
                    var esPrincipal = $cfg.length ? ($cfg.attr('data-es-principal') === 'true') : true;

                    var sedeTipoTxt = esPrincipal ? '(Principal)' : '(Subsede)';
                    var primaryColor = '#0f172a';
                    var subtitleColor = '#0f172a';
                    if (usarColorTema) {
                        try {
                            primaryColor = getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() || '#0f766e';
                            subtitleColor = primaryColor;
                        } catch (e) {
                            primaryColor = '#0f766e';
                            subtitleColor = '#0f766e';
                        }
                    }

                    var logoHtml = (mostrarLogo && reportLogo) ? 
                        '<div style="margin-right: 14px;"><img src="' + reportLogo + '" class="print-logo" style="max-height: 48px !important; width: auto !important; max-width: 150px !important; object-fit: contain !important;" alt="Logo"></div>' : '';

                    var sedeHtml = (mostrarSede && reportSede) ? 
                        '<p style="margin: 3px 0 0 0; font-size: 10px; color: #64748b; font-weight: 600;"><i class="fa-solid fa-building" style="margin-right: 4px;"></i> Establecimiento: <strong>' + reportSede + ' ' + sedeTipoTxt + '</strong></p>' : '';

                    var fechaHtml = mostrarFecha ? 
                        '<p style="margin:0;"><b>Fecha:</b> ' + fechaStr + '</p>' : '';

                    var nitHtml = reportNit ? '<p style="margin:0;"><b>NIT:</b> ' + reportNit + '</p>' : '';
                    var telHtml = reportTel ? '<p style="margin:0;"><b>Telf:</b> ' + reportTel + '</p>' : '';
                    var dirHtml = reportDir ? '<p style="margin:0;"><b>Dirección:</b> ' + reportDir + '</p>' : '';

                    var headerHtml = '<div class="print-header" style="margin-bottom: 20px; padding-bottom: 12px; border-bottom: 2.5px solid ' + primaryColor + '; display: flex; align-items: flex-start; justify-content: space-between; font-family: Arial, sans-serif;">' +
                        '<div style="display: flex; align-items: center;">' +
                            logoHtml +
                            '<div>' +
                                '<h1 style="margin:0; font-size: 15px; font-weight: 900; color: #0f172a; text-transform: uppercase; letter-spacing: -0.3px;">' + reportTitle + '</h1>' +
                                '<h2 style="margin:2px 0 0 0; font-size: 11px; font-weight: 800; color: ' + subtitleColor + '; text-transform: uppercase; letter-spacing: -0.2px;">' + reportSubtitle + '</h2>' +
                                sedeHtml +
                            '</div>' +
                        '</div>' +
                        '<div style="text-align: right; font-size: 10px; color: #475569; line-height: 1.4;">' +
                            '<h3 style="margin:0 0 3px 0; font-size: 11px; font-weight: 800; color: #0f172a; text-transform: uppercase;">REPORTE OFICIAL DE SISTEMA</h3>' +
                            fechaHtml +
                            nitHtml +
                            telHtml +
                            dirHtml +
                        '</div>' +
                    '</div>';

                    var footerHtml = '<div class="print-footer" style="margin-top: 24px; padding-top: 10px; border-top: 1px solid #cbd5e1; display: flex; justify-content: space-between; align-items: center; font-size: 9.5px; color: #64748b;">' +
                        '<span>' + reportSubtitle + ' &copy; Documento Impreso Oficial Verificado</span>' +
                        '<span style="font-size: 9px; color: #94a3b8; font-weight: 700;"><i class="fa-solid fa-shield-check" style="color: #0d9488; margin-right: 4px;"></i>Centro Médico Escobar</span>' +
                    '</div>';

                    var printStyles = '<style>' +
                        '* { -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; box-sizing: border-box !important; } ' +
                        'body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; padding: 20px 24px; background: #ffffff !important; color: #0f172a; } ' +
                        'table { width: 100% !important; border-collapse: collapse !important; margin-top: 14px !important; } ' +
                        'thead { display: table-header-group !important; } ' +
                        'tfoot { display: table-footer-group !important; } ' +
                        'tr { page-break-inside: avoid !important; break-inside: avoid !important; } ' +
                        'th { background-color: #f8fafc !important; color: #1e293b !important; padding: 8px 12px; font-size: 10px; text-transform: uppercase; font-weight: 800; letter-spacing: 0.03em; border-bottom: 2px solid ' + primaryColor + ' !important; border-top: 1px solid #e2e8f0; text-align: left; } ' +
                        'td { padding: 8px 12px; font-size: 11px; border-bottom: 1px solid #f1f5f9; vertical-align: middle; } ' +
                        
                        '/* 1. Primera celda: Flex contenedor alineado al centro */ ' +
                        'table tbody td:first-child > div, table tbody td > div.flex, table tbody td .flex { display: flex !important; align-items: center !important; gap: 10px !important; width: auto !important; max-width: 100% !important; } ' +
                        
                        '/* 2. Avatar fijo 32px x 32px circular centrado sin estirarse */ ' +
                        'table tbody td:first-child img, table tbody td img:not(.print-logo), ' +
                        'table tbody td:first-child > div > div:first-child:not([class*="flex-col"]), ' +
                        'table tbody td:first-child .w-10, table tbody td:first-child .rounded-full:not(span) { ' +
                            'width: 32px !important; height: 32px !important; min-width: 32px !important; max-width: 32px !important; min-height: 32px !important; max-height: 32px !important; ' +
                            'border-radius: 50% !important; display: flex !important; align-items: center !important; justify-content: center !important; ' +
                            'object-fit: cover !important; flex-shrink: 0 !important; margin: 0 !important; padding: 0 !important; ' +
                            'background-color: #fce7f3 !important; color: #be185d !important; font-weight: 800 !important; font-size: 11px !important; ' +
                            'text-transform: uppercase !important; border: 1px solid #fbcfe8 !important; line-height: 1 !important; ' +
                        '} ' +
                        
                        '/* 3. Bloque de texto a la derecha: Flex en columna */ ' +
                        'table tbody td:first-child > div > div[class*="flex-col"], table tbody td:first-child > div > div:last-child { ' +
                            'display: flex !important; flex-direction: column !important; justify-content: center !important; align-items: flex-start !important; ' +
                            'text-align: left !important; line-height: 1.3 !important; gap: 1px !important; width: auto !important; ' +
                        '} ' +
                        '/* Nombre en negrita arriba */ ' +
                        'table tbody td:first-child > div > div[class*="flex-col"] > span:first-child, ' +
                        'table tbody td:first-child > div > div:last-child > *:first-child, ' +
                        'table tbody td:first-child .text-title-custom { ' +
                            'font-weight: 700 !important; color: #0f172a !important; font-size: 11px !important; display: block !important; line-height: 1.25 !important; ' +
                        '} ' +
                        '/* Correo en gris abajo */ ' +
                        'table tbody td:first-child > div > div[class*="flex-col"] > span:last-child, ' +
                        'table tbody td:first-child > div > div:last-child > *:last-child, ' +
                        'table tbody td:first-child .text-subtitle-custom { ' +
                            'font-size: 9.5px !important; color: #64748b !important; display: block !important; font-weight: 500 !important; line-height: 1.25 !important; ' +
                        '} ' +
                        'table tbody td:first-child > div > div[class*="flex-col"] > span:last-child i, ' +
                        'table tbody td:first-child > div > div:last-child > *:last-child i { ' +
                            'font-size: 9px !important; color: #94a3b8 !important; margin-right: 3px !important; ' +
                        '} ' +
                        
                        '/* 4. Badges de Rol, Sede y Estado: Estilo Píldora */ ' +
                        '.badge, span.badge, table tbody td span[class*="badge"], table tbody td span[class*="rounded-full"] { ' +
                            'display: inline-flex !important; align-items: center !important; justify-content: center !important; gap: 4px !important; ' +
                            'padding: 2.5px 8.5px !important; border-radius: 9999px !important; font-weight: 800 !important; font-size: 9px !important; ' +
                            'text-transform: uppercase !important; letter-spacing: 0.03em !important; border: 1px solid transparent !important; ' +
                            'width: auto !important; min-width: 0 !important; max-width: none !important; height: auto !important; white-space: nowrap !important; line-height: 1.3 !important; ' +
                        '} ' +
                        '/* Rol Asignado / Primario */ ' +
                        'table tbody td span.bg-primary-rgba, .badge.bg-primary-rgba { background-color: #fdf2f8 !important; color: #be185d !important; border: 1px solid #fbcfe8 !important; } ' +
                        '/* Sede Asignada / Teal */ ' +
                        'table tbody td .badge.bg-teal-500\\/10, table tbody td .text-teal-600, table tbody td span[class*="teal"] { background-color: #f0fdfa !important; color: #0d9488 !important; border: 1px solid #99f6e4 !important; } ' +
                        '/* Estado Activo / Creación / Verde esmeralda */ ' +
                        'table tbody td .text-emerald-600, table tbody td .bg-emerald-500\\/10, table tbody td span[class*="emerald"] { background-color: #ecfdf5 !important; color: #059669 !important; border: 1px solid #a7f3d0 !important; } ' +
                        '/* Estado Pausado / Modificación / Ámbar */ ' +
                        'table tbody td .text-amber-600, table tbody td .bg-amber-500\\/10, table tbody td span[class*="amber"] { background-color: #fffbeb !important; color: #d97706 !important; border: 1px solid #fde68a !important; } ' +
                        '/* Estado Papelera / Desactivación / Rojo carmesí */ ' +
                        'table tbody td .text-rose-600, table tbody td .bg-rose-500\\/10, table tbody td span[class*="rose"] { background-color: #fff1f2 !important; color: #e11d48 !important; border: 1px solid #fecdd3 !important; } ' +
                        '/* Eventos generales / Azul cielo */ ' +
                        'table tbody td .text-sky-600, table tbody td .bg-sky-500\\/10, table tbody td span[class*="sky"] { background-color: #f0f9ff !important; color: #0284c7 !important; border: 1px solid #bae6fd !important; } ' +
                        
                        '/* Celdas generales */ ' +
                        'table tbody td span.block, table tbody td .block { display: block !important; } ' +
                        'table tbody td .font-mono { font-family: SFMono-Regular, Menlo, Monaco, Consolas, monospace !important; font-size: 10px !important; color: #475569 !important; } ' +
                        
                        '@media print { .no-print { display: none !important; } body { padding: 0 !important; } @page { margin: 10mm 8mm; } }' +
                        '</style>';

                    var printWindow = window.open('', '_blank');
                    var printHtml = '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=1200"><title>Reporte Impreso - Centro Médico Escobar</title><link href="/static/vendor/bootstrap/css/bootstrap.min.css" rel="stylesheet"><link href="/static/vendor/fontawesome/css/all.min.css" rel="stylesheet"><link href="/static/css/base.css" rel="stylesheet"><link href="/static/css/themes.css" rel="stylesheet">' + printStyles + '</head><body>' + headerHtml + tableHtml + footerHtml + '<div class="no-print mt-4 text-center"><button onclick="window.print()" class="btn btn-primary btn-sm rounded-xl font-bold px-4 py-2"><i class="fa-solid fa-print"></i> Imprimir Documento</button> <button onclick="window.close()" class="btn btn-secondary btn-sm rounded-xl font-bold px-4 py-2"><i class="fa-solid fa-xmark"></i> Cerrar</button></div></body></html>';
                    printWindow.document.write(printHtml);
                    printWindow.document.close();
                }
            }
        ]
    });
}
