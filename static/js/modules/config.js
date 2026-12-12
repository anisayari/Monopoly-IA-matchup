/** Réglages communs aux panneaux principal et administrateur. */
const FIELDS = [
    ['dolphin-path', 'dolphinPath', 'dolphin_path'],
    ['iso-path', 'isoPath', 'monopoly_iso_path'],
    ['save-path', 'savePath', 'save_file_path'],
    ['memory-engine-path', 'memoryEnginePath', 'memory_engine_path'],
    ['refresh-interval', 'refreshInterval', 'refresh_interval']
];

let config = null;
let pending = false;
let button;
let notify = () => {};

function setPending(value) {
    pending = value;
    if (button) button.disabled = pending || !config;
    for (const [id] of FIELDS) {
        const input = document.getElementById(id);
        if (input) input.disabled = pending || !config;
    }
}

function updateConfigFields() {
    if (!config) return;
    for (const [id, key] of FIELDS) {
        const input = document.getElementById(id);
        if (input) input.value = key === 'refreshInterval' ? config[key] / 1000 : config[key];
    }
}

// N'envoyer que les champs modifiés dans ce panneau. Un autre client a pu
// enregistrer les autres champs depuis l'ouverture du formulaire.
function changes() {
    const patch = {};
    for (const [id, key, name] of FIELDS) {
        const input = document.getElementById(id);
        if (!input) continue;
        let value = input.value;
        if (key === 'refreshInterval') {
            const seconds = Number(value);
            value = Math.round(seconds * 1000);
            if (value / 1000 !== seconds) value = NaN;
        }
        if (value !== config[key]) patch[name] = value;
    }
    return patch;
}

async function loadConfig() {
    // Réouvrir le panneau conserve aussi les modifications après un échec.
    if (pending || (config && Object.keys(changes()).length)) return config;
    setPending(true);
    try {
        const response = await fetch('/api/config', {cache: 'no-store'});
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!FIELDS.every(([, key]) => key === 'refreshInterval'
            ? Number.isInteger(data[key]) && data[key] > 0
            : typeof data[key] === 'string')) throw new Error();
        config = data;
        updateConfigFields();
        return config;
    } catch {
        notify('Chargement impossible. Rouvrez ce panneau ou rechargez la page.', 'error');
        return null;
    } finally {
        setPending(false);
    }
}

async function saveConfig(data) {
    if (pending || !config) return false;
    const patch = {};
    const updated = {...config};
    for (const [, key, name] of FIELDS) {
        if (Object.hasOwn(data, name) || Object.hasOwn(data, key)) {
            patch[name] = Object.hasOwn(data, name) ? data[name] : data[key];
            updated[key] = patch[name];
        }
    }
    if (!Object.keys(patch).length) {
        notify('Aucune modification à enregistrer.', 'info');
        return true;
    }
    if ('refresh_interval' in patch && (!Number.isInteger(patch.refresh_interval)
        || patch.refresh_interval < 1000 || patch.refresh_interval > 2147483647)) {
        notify('Indiquez un intervalle valide d’au moins une seconde.', 'error');
        return false;
    }
    setPending(true);
    try {
        const response = await fetch('/api/config', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(patch)
        });
        if (!response.ok || !(await response.json()).success) throw new Error();
        config = updated;
        notify('Configuration sauvegardée avec succès.', 'success');
        return true;
    } catch {
        notify('Enregistrement impossible. Vos modifications restent dans le formulaire.', 'error');
        return false;
    } finally {
        setPending(false);
    }
}

function initSaveButton(onNotice) {
    const saveButton = document.getElementById('save-config-button');
    if (!saveButton || saveButton === button) return;
    if (onNotice) notify = onNotice;
    button = saveButton;
    setPending(pending);
    button.addEventListener('click', () => {
        if (!pending && config) return saveConfig(changes());
    });
}

export default {
    loadConfig,
    saveConfig,
    getConfig: key => config?.[key],
    getAllConfig: () => ({...config}),
    updateConfigFields,
    initSaveButton
};
