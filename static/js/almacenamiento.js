/**
 * Controlador global de carpeta de descargas en el dispositivo (File System Access API + IndexedDB).
 * Si el usuario no selecciona carpeta o su navegador no soporta la API, todas las descargas
 * utilizan automáticamente la carpeta predeterminada de Descargas del navegador.
 */
(function (window) {
    'use strict';

    const DB_NAME = 'cm_almacenamiento_db';
    const STORE_NAME = 'config';
    const HANDLE_KEY = 'carpeta_descargas';
    const STORAGE_NAME_KEY = 'cm-storage-folder-name';

    function openDb() {
        return new Promise((resolve, reject) => {
            if (!('indexedDB' in window)) {
                reject(new Error('IndexedDB no disponible'));
                return;
            }
            const req = window.indexedDB.open(DB_NAME, 1);
            req.onupgradeneeded = () => {
                const db = req.result;
                if (!db.objectStoreNames.contains(STORE_NAME)) {
                    db.createObjectStore(STORE_NAME);
                }
            };
            req.onsuccess = () => resolve(req.result);
            req.onerror = () => reject(req.error);
        });
    }

    async function getSavedHandle() {
        try {
            const db = await openDb();
            return await new Promise((resolve, reject) => {
                const tx = db.transaction(STORE_NAME, 'readonly');
                const store = tx.objectStore(STORE_NAME);
                const req = store.get(HANDLE_KEY);
                req.onsuccess = () => resolve(req.result || null);
                req.onerror = () => reject(req.error);
            });
        } catch (err) {
            return null;
        }
    }

    async function saveHandle(handle) {
        const db = await openDb();
        return await new Promise((resolve, reject) => {
            const tx = db.transaction(STORE_NAME, 'readwrite');
            const store = tx.objectStore(STORE_NAME);
            const req = store.put(handle, HANDLE_KEY);
            req.onsuccess = () => {
                localStorage.setItem(STORAGE_NAME_KEY, handle.name || 'Carpeta personalizada');
                resolve(true);
            };
            req.onerror = () => reject(req.error);
        });
    }

    async function clearFolder() {
        try {
            const db = await openDb();
            await new Promise((resolve, reject) => {
                const tx = db.transaction(STORE_NAME, 'readwrite');
                const store = tx.objectStore(STORE_NAME);
                const req = store.delete(HANDLE_KEY);
                req.onsuccess = () => resolve(true);
                req.onerror = () => reject(req.error);
            });
        } catch (err) {
            // Ignorar si IndexedDB no está disponible
        }
        localStorage.removeItem(STORAGE_NAME_KEY);
    }

    function isSupported() {
        return typeof window.showDirectoryPicker === 'function' && window.isSecureContext;
    }

    async function getFolderState() {
        const supported = isSupported();
        const handle = supported ? await getSavedHandle() : null;
        if (!handle) {
            return {
                supported,
                configured: false,
                name: localStorage.getItem(STORAGE_NAME_KEY) || '',
                permission: 'none',
            };
        }
        let permission = 'prompt';
        try {
            permission = await handle.queryPermission({ mode: 'readwrite' });
        } catch (err) {
            permission = 'prompt';
        }
        return {
            supported,
            configured: true,
            name: handle.name || localStorage.getItem(STORAGE_NAME_KEY) || 'Carpeta seleccionada',
            permission,
            handle,
        };
    }

    async function selectFolder() {
        if (!isSupported()) {
            throw new Error('Este navegador utiliza automáticamente la carpeta Descargas del dispositivo.');
        }
        const handle = await window.showDirectoryPicker({
            id: 'centro-medico-escobar-descargas',
            mode: 'readwrite',
        });
        const perm = await handle.requestPermission({ mode: 'readwrite' });
        if (perm !== 'granted') {
            throw new Error('No se concedió permiso de escritura en la carpeta seleccionada.');
        }
        await saveHandle(handle);
        return handle;
    }

    async function verifyPermission() {
        const handle = await getSavedHandle();
        if (!handle) return false;
        let perm = await handle.queryPermission({ mode: 'readwrite' });
        if (perm !== 'granted') {
            perm = await handle.requestPermission({ mode: 'readwrite' });
        }
        return perm === 'granted';
    }

    function parseFilenameFromDisposition(disposition, fallbackName) {
        if (disposition) {
            const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
            if (utf8Match && utf8Match[1]) {
                return decodeURIComponent(utf8Match[1].replace(/["']/g, ''));
            }
            const asciiMatch = disposition.match(/filename="?([^";]+)"?/i);
            if (asciiMatch && asciiMatch[1]) {
                return asciiMatch[1].trim();
            }
        }
        return fallbackName || 'archivo_centro_medico.png';
    }

    async function saveUrlToChosenFolder(url, suggestedFilename) {
        if (!isSupported()) return { saved: false, reason: 'unsupported' };
        const handle = await getSavedHandle();
        if (!handle) return { saved: false, reason: 'not_configured' };

        const granted = await verifyPermission();
        if (!granted) return { saved: false, reason: 'denied' };

        const response = await fetch(url, { credentials: 'same-origin' });
        if (!response.ok) {
            throw new Error('No se pudo obtener el archivo desde el servidor.');
        }
        const blob = await response.blob();
        const disposition = response.headers.get('Content-Disposition');
        const filename = parseFilenameFromDisposition(disposition, suggestedFilename);

        const fileHandle = await handle.getFileHandle(filename, { create: true });
        const writable = await fileHandle.createWritable();
        await writable.write(blob);
        await writable.close();

        return { saved: true, filename, folderName: handle.name };
    }

    function triggerStandardDownload(url, filename) {
        const link = document.createElement('a');
        link.href = url;
        if (filename) link.download = filename;
        link.setAttribute('data-cm-bypass', '1');
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    }

    document.addEventListener('click', async function (event) {
        const anchor = event.target.closest('a[data-cm-folder-download]');
        if (!anchor || anchor.getAttribute('data-cm-bypass') === '1') return;

        const configuredName = localStorage.getItem(STORAGE_NAME_KEY);
        if (!configuredName || !isSupported()) return;

        const href = anchor.getAttribute('href');
        if (!href || href.startsWith('#')) return;

        event.preventDefault();
        const fallbackName = anchor.getAttribute('download') || 'comprobante_centro_medico';

        try {
            const res = await saveUrlToChosenFolder(href, fallbackName);
            if (res.saved) {
                if (window.Swal) {
                    Swal.fire({
                        toast: true,
                        position: 'top-end',
                        icon: 'success',
                        title: `Guardado en "${res.folderName}"`,
                        text: res.filename,
                        showConfirmButton: false,
                        timer: 2800,
                        timerProgressBar: true,
                    });
                }
                return;
            }
            triggerStandardDownload(href, fallbackName);
        } catch (err) {
            triggerStandardDownload(href, fallbackName);
        }
    });

    window.CentroMedicoStorage = {
        isSupported,
        getFolderState,
        selectFolder,
        clearFolder,
        verifyPermission,
        saveUrlToChosenFolder,
    };
})(window);
