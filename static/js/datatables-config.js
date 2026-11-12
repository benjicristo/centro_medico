/**
 * Sistema Estandarizado de DataTables M3 / AdminLTE (Reescrito desde Cero)
 * Formato unificado y nativo de reportes para Excel, CSV e Impresión Membretada.
 */

if (window.jQuery && $.fn && $.fn.dataTable) {
    $.extend(true, $.fn.dataTable.defaults, {
        responsive: false,
        autoWidth: false,
        scrollX: false,
        pageLength: 10,
        lengthMenu: [[5, 10, 25, 50, 100, -1], [5, 10, 25, 50, 100, "Todos"]],
        dom: '<"dt-header p-4 border-b border-card flex flex-col md:flex-row items-center justify-between gap-3 bg-slate-500/5"lBf><"table-responsive w-full overflow-x-auto my-0"t><"dt-footer p-4 border-t border-card flex flex-col md:flex-row items-center justify-between gap-3 bg-slate-500/5"ip>',
        language: {
            processing: "Procesando registros...",
            search: "",
            searchPlaceholder: "Buscar...",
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
            // 1. Exportador CSV Estándar con UTF-8 BOM
            {
                extend: 'csvHtml5',
                text: '<i class="fa-solid fa-file-csv text-emerald-600"></i> CSV',
                className: 'btn btn-outline-secondary btn-sm rounded-xl px-3 py-1.5 font-bold text-xs border border-slate-200 hover:bg-slate-50 transition-colors',
                charset: 'utf-8',
                bom: true,
                title: function() {
                    var $cfg = $('#report-config-data');
                    var sub = ($cfg.length && $cfg.attr('data-subtitle')) ? $cfg.attr('data-subtitle') : 'CENTRO MÉDICO';
                    var sede = ($cfg.length && $cfg.attr('data-sede-nombre')) ? ' - ' + $cfg.attr('data-sede-nombre') : '';
                    return sub + sede + ' - REPORTE';
                },
                exportOptions: {
                    columns: function(idx, data, node) {
                        if (!node) return true;
                        var txt = $(node).text().trim().toLowerCase();
                        return !txt.includes('acción') && !txt.includes('acciones') && !txt.includes('accion');
                    },
                    format: {
                        body: function (data, row, column, node) {
                            if (!node) return data;
                            var $clone = $(node).clone();
                            $clone.find('button, form, input, select, .btn, .no-export').remove();
                            return $clone.text().replace(/\s+/g, ' ').trim();
                        },
                        header: function (data, row, column, node) {
                            return node ? $(node).text().replace(/\s+/g, ' ').trim() : (data || '');
                        }
                    }
                }
            },

            // 2. Exportador Excel Valido OpenXML
            {
                extend: 'excelHtml5',
                text: '<i class="fa-solid fa-file-excel text-emerald-600"></i> Excel',
                className: 'btn btn-outline-secondary btn-sm rounded-xl px-3 py-1.5 font-bold text-xs border border-slate-200 hover:bg-slate-50 transition-colors',
                title: function() {
                    var $cfg = $('#report-config-data');
                    var sub = ($cfg.length && $cfg.attr('data-subtitle')) ? $cfg.attr('data-subtitle') : 'CENTRO MÉDICO';
                    var sede = ($cfg.length && $cfg.attr('data-sede-nombre')) ? ' - ' + $cfg.attr('data-sede-nombre') : '';
                    return sub + sede + ' - REPORTE EJECUTIVO';
                },
                exportOptions: {
                    columns: function(idx, data, node) {
                        if (!node) return true;
                        var txt = $(node).text().trim().toLowerCase();
                        return !txt.includes('acción') && !txt.includes('acciones') && !txt.includes('accion');
                    },
                    format: {
                        body: function (data, row, column, node) {
                            if (!node) return data;
                            var $clone = $(node).clone();
                            $clone.find('button, form, input, select, .btn, .no-export').remove();
                            return $clone.text().replace(/\s+/g, ' ').trim();
                        },
                        header: function (data, row, column, node) {
                            return node ? $(node).text().replace(/\s+/g, ' ').trim() : (data || '');
                        }
                    }
                }
            },

            // 3. Impresión Membretada de Alta Fidelidad
            {
                text: '<i class="fa-solid fa-print text-primary"></i> Imprimir',
                className: 'btn btn-outline-secondary btn-sm rounded-xl px-3 py-1.5 font-bold text-xs border border-slate-200 hover:bg-slate-50 transition-colors',
                action: function (e, dt, button, config) {
                    var exportData = dt.buttons.exportData({
                        columns: function(idx, data, node) {
                            if (!node) return true;
                            var txt = $(node).text().trim().toLowerCase();
                            return !txt.includes('acción') && !txt.includes('acciones') && !txt.includes('accion');
                        },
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

                    var footerHtml = '<div class="print-footer" style="margin-top: 24px; padding-top: 10px; border-top: 1px solid #cbd5e1; display: flex; justify-content: space-between; font-size: 10px; color: #64748b;">' +
                        '<span>' + reportSubtitle + ' &copy; Documento Impreso Oficial Verificado</span>' +
                        '<span>Página 1</span>' +
                    '</div>';

                    var printStyles = '<style>' +
                        'body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; padding: 25px; background: #fff; color: #0f172a; } ' +
                        'table { width: 100% !important; border-collapse: collapse; margin-top: 10px; } ' +
                        'th { background: #f8fafc !important; color: #0f172a !important; padding: 8px 10px; font-size: 10px; text-transform: uppercase; font-weight: 800; border-bottom: 2px solid ' + primaryColor + ' !important; text-align: left; } ' +
                        'td { padding: 8px 10px; font-size: 11px; border-bottom: 1px solid #e2e8f0; vertical-align: middle; } ' +
                        'td img:not(.print-logo) { width: 36px !important; height: 36px !important; max-width: 36px !important; max-height: 36px !important; border-radius: 50% !important; object-fit: cover !important; display: inline-block !important; vertical-align: middle !important; margin-right: 8px !important; } ' +
                        '.badge { display: inline-block; padding: 3px 8px; font-size: 9px; font-weight: 800; text-transform: uppercase; border-radius: 12px; border: 1px solid #e2e8f0; } ' +
                        '@media print { .no-print { display: none !important; } body { padding: 0; } }' +
                        '</style>';

                    var printWindow = window.open('', '_blank');
                    var printHtml = '<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=1200"><title>Reporte Impreso - Centro Médico Escobar</title><link href="/static/vendor/bootstrap/css/bootstrap.min.css" rel="stylesheet"><link href="/static/vendor/fontawesome/css/all.min.css" rel="stylesheet">' + printStyles + '</head><body>' + headerHtml + tableHtml + footerHtml + '<div class="no-print mt-4 text-center"><button onclick="window.print()" class="btn btn-primary btn-sm rounded-xl font-bold px-4 py-2"><i class="fa-solid fa-print"></i> Imprimir Documento</button> <button onclick="window.close()" class="btn btn-secondary btn-sm rounded-xl font-bold px-4 py-2"><i class="fa-solid fa-xmark"></i> Cerrar</button></div></body></html>';
                    printWindow.document.write(printHtml);
                    printWindow.document.close();
                }
            }
        ]
    });
}
