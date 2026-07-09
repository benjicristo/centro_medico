/**
 * Configuración global y exportadores personalizados para DataTables
 * Traduce al idioma español y añade CSV, Word, PDF y Vista Previa de Impresión.
 * Excluye por completo el botón de Excel.
 */

$(document).ready(function () {
    // Definir la configuración por defecto de DataTables globalmente
    $.extend(true, $.fn.dataTable.defaults, {
        language: {
            processing: "Procesando...",
            search: "Buscar:",
            lengthMenu: "Mostrar _MENU_ registros",
            info: "Mostrando registros del _START_ al _END_ de un total de _TOTAL_ registros",
            infoEmpty: "Mostrando registros del 0 al 0 de un total de 0 registros",
            infoFiltered: "(filtrado de un total de _MAX_ registros)",
            infoPostFix: "",
            loadingRecords: "Cargando...",
            zeroRecords: "No se encontraron resultados",
            emptyTable: "Ningún dato disponible en esta tabla",
            paginate: {
                first: "Primero",
                previous: "Anterior",
                next: "Siguiente",
                last: "Último"
            },
            aria: {
                sortAscending: ": Activar para ordenar la columna de manera ascendente",
                sortDescending: ": Activar para ordenar la columna de manera descendente"
            },
            buttons: {
                copy: "Copiar",
                colvis: "Visibilidad"
            }
        },
        // Configuración de los botones por defecto
        dom: 'lBfrtip',
        buttons: [
            // 1. CSV Button
            {
                extend: 'csvHtml5',
                text: '<i class="fa-solid fa-file-csv text-emerald-600"></i> CSV',
                className: 'btn btn-outline-secondary btn-sm rounded-lg px-3 py-1.5 font-semibold text-xs border border-slate-200 hover:bg-slate-50 transition-colors mr-2',
                exportOptions: {
                    columns: ':not(:last-child)' // Excluye la columna de acciones por defecto
                }
            },
            // 2. Word Button (Custom HTML-Word Native Export)
            {
                text: '<i class="fa-solid fa-file-word text-blue-600"></i> Word',
                className: 'btn btn-outline-secondary btn-sm rounded-lg px-3 py-1.5 font-semibold text-xs border border-slate-200 hover:bg-slate-50 transition-colors mr-2',
                action: function (e, dt, button, config) {
                    var originalTable = dt.table().node();
                    var clonedTable = $(originalTable).clone();
                    
                    // Remover la última columna de cabecera y cuerpo (generalmente Acciones)
                    clonedTable.find('tr').each(function() {
                        var row = $(this);
                        row.find('th:last-child, td:last-child').remove();
                    });

                    // Añadir estilos directos para compatibilidad con Word
                    clonedTable.attr('border', '1');
                    clonedTable.attr('cellspacing', '0');
                    clonedTable.attr('cellpadding', '6');
                    clonedTable.css({
                        'font-family': 'Arial, sans-serif',
                        'border-collapse': 'collapse',
                        'width': '100%'
                    });

                    clonedTable.find('th').css({
                        'background-color': '#0f766e',
                        'color': '#ffffff',
                        'font-weight': 'bold',
                        'text-align': 'left'
                    });

                    clonedTable.find('td').css({
                        'border': '1px solid #cbd5e1'
                    });

                    var exportTitle = dt.button(button).inst().settings().oFeatures.bInfo ? $('title').text() : 'Reporte de Centro Médico';
                    var contentHtml = clonedTable.prop('outerHTML');
                    
                    var docTemplate = 
                        '<html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40">' +
                        '<head><title>' + exportTitle + '</title>' +
                        '<!--[if gte mso 9]><xml><w:WordDocument><w:View>Print</w:View></w:WordDocument></xml><![endif]-->' +
                        '</head>' +
                        '<body style="padding:40px;">' +
                        '  <h2 style="color:#0f766e; border-bottom: 2px solid #0f766e; padding-bottom:10px; font-family:Arial, sans-serif;">' + exportTitle.toUpperCase() + '</h2>' +
                        '  <p style="font-family:Arial, sans-serif; font-size:12px; color:#64748b;">Reporte generado el: ' + new Date().toLocaleString('es-ES') + '</p>' +
                        '  <br/>' +
                        contentHtml +
                        '</body>' +
                        '</html>';

                    var blob = new Blob(['\ufeff' + docTemplate], { type: 'application/msword' });
                    var url = URL.createObjectURL(blob);
                    var a = document.createElement('a');
                    a.href = url;
                    a.download = exportTitle.replace(/\s+/g, '_').toLowerCase() + '_' + new Date().getTime() + '.doc';
                    document.body.appendChild(a);
                    a.click();
                    document.body.removeChild(a);
                }
            },
            // 3. PDF Button (pdfmake styling)
            {
                extend: 'pdfHtml5',
                text: '<i class="fa-solid fa-file-pdf text-red-600"></i> PDF',
                className: 'btn btn-outline-secondary btn-sm rounded-lg px-3 py-1.5 font-semibold text-xs border border-slate-200 hover:bg-slate-50 transition-colors mr-2',
                exportOptions: {
                    columns: ':not(:last-child)'
                },
                customize: function (doc) {
                    doc.styles.tableHeader = {
                        fillColor: '#0f766e',
                        color: 'white',
                        alignment: 'left',
                        bold: true
                    };
                    doc.defaultStyle.fontSize = 10;
                    doc.styles.title = {
                        color: '#0f766e',
                        fontSize: 16,
                        bold: true,
                        alignment: 'center'
                    };
                    doc.content[1].table.widths = Array(doc.content[1].table.body[0].length).fill('*');
                }
            },
            // 4. Custom Branded Print Preview Button
            {
                text: '<i class="fa-solid fa-print text-indigo-600"></i> Vista Previa',
                className: 'btn btn-outline-secondary btn-sm rounded-lg px-3 py-1.5 font-semibold text-xs border border-slate-200 hover:bg-slate-50 transition-colors mr-2',
                action: function (e, dt, button, config) {
                    var originalTable = dt.table().node();
                    var clonedTable = $(originalTable).clone();
                    
                    // Excluir la última columna de acciones
                    clonedTable.find('tr').each(function() {
                        var row = $(this);
                        row.find('th:last-child, td:last-child').remove();
                    });

                    // Remover clases de DataTables de orden y filtros interactivos
                    clonedTable.removeClass('dataTable no-footer');
                    clonedTable.find('th').removeClass('sorting sorting_asc sorting_desc');

                    var exportTitle = $('title').text();
                    var printWindow = window.open('', '_blank');
                    
                    var printHtml = 
                        '<!DOCTYPE html>' +
                        '<html>' +
                        '<head>' +
                        '  <meta charset="utf-8">' +
                        '  <title>Imprimir - ' + exportTitle + '</title>' +
                        '  <link href="/static/vendor/bootstrap/css/bootstrap.min.css" rel="stylesheet">' +
                        '  <style>' +
                        '    body { font-family: "Arial", sans-serif; color: #1e293b; padding: 40px; background-color: #ffffff; }' +
                        '    .print-header { display: flex; align-items: center; justify-content: space-between; border-bottom: 2px solid #0f766e; padding-bottom: 20px; margin-bottom: 30px; }' +
                        '    .print-title { color: #0f766e; font-weight: 800; font-size: 24px; margin: 0; }' +
                        '    .print-meta { text-align: right; font-size: 12px; color: #64748b; }' +
                        '    .table { width: 100%; margin-bottom: 30px; border-collapse: collapse; }' +
                        '    .table th { background-color: #f8fafc !important; color: #0f766e !important; border-bottom: 2px solid #e2e8f0; font-weight: bold; padding: 10px; }' +
                        '    .table td { padding: 10px; border-bottom: 1px solid #e2e8f0; }' +
                        '    .floating-print-btn { position: fixed; bottom: 30px; right: 30px; padding: 12px 24px; border-radius: 50px; font-weight: bold; background-color: #0f766e; color: white; border: none; box-shadow: 0 4px 10px rgba(0,0,0,0.15); cursor: pointer; display: flex; align-items: center; gap: 8px; font-size: 14px; z-index: 9999; }' +
                        '    .floating-print-btn:hover { background-color: #0d9488; }' +
                        '    @media print { .no-print { display: none !important; } body { padding: 0; } }' +
                        '  </style>' +
                        '</head>' +
                        '<body>' +
                        '  <div class="print-header">' +
                        '    <div>' +
                        '      <h2 class="print-title">CENTRO MÉDICO</h2>' +
                        '      <p class="m-0 text-muted" style="font-size: 12px;">Gestión de Salud Integral de Excelencia</p>' +
                        '    </div>' +
                        '    <div class="print-meta">' +
                        '      <p class="m-0"><b>Reporte:</b> ' + exportTitle + '</p>' +
                        '      <p class="m-0"><b>Fecha:</b> ' + new Date().toLocaleString('es-ES') + '</p>' +
                        '    </div>' +
                        '  </div>' +
                        '  <div class="print-content">' +
                        '    <h4 class="mb-4 text-secondary uppercase font-bold" style="font-size: 14px; letter-spacing: 1px;">Detalle de Registros</h4>' +
                             clonedTable.prop('outerHTML') +
                        '  </div>' +
                        '  <button onclick="window.print()" class="floating-print-btn no-print">' +
                        '    <span>Imprimir Documento</span>' +
                        '  </button>' +
                        '</body>' +
                        '</html>';

                    printWindow.document.write(printHtml);
                    printWindow.document.close();
                }
            }
        ]
    });
});
