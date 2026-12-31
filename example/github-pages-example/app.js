// example/github-pages-example/app.js
import { OctaveRunner, XOctave } from './sdk/index.js';

const frame = document.getElementById('playground-frame');
const popout = document.getElementById('popout-link');
const labLink = document.getElementById('lab-link');
const replLink = document.getElementById('repl-link');
const profileSelect = document.getElementById('profile-select');
const profileHint = document.getElementById('profile-hint');
const metaBar = document.getElementById('meta-bar');
const metaStatus = document.getElementById('meta-status');
const metaSize = document.getElementById('meta-size');
const tabs = Array.from(document.querySelectorAll('button.tab'));

const runner = new OctaveRunner({ basePath: './wasm', engineMode: 'xoctave' });
const xoctave = new XOctave(runner);
let activeTab = tabs[0];

function resolveTabUrl(btn) {
    if (!runner.isInitialized()) return btn.getAttribute('data-url');
    if (btn.getAttribute('data-mode') === 'repl') return xoctave.replUrl();
    const nb = btn.getAttribute('data-notebook');
    return nb ? xoctave.notebookUrl(nb) : btn.getAttribute('data-url');
}

function navigateTab(btn) {
    activeTab = btn;
    for (const other of tabs) other.classList.toggle('active', other === btn);
    const url = resolveTabUrl(btn);
    if (!url) return;
    frame.src = url;
    popout.href = url;
}

for (const btn of tabs) {
    btn.addEventListener('click', () => navigateTab(btn));
}

profileSelect.addEventListener('change', () => {
    const prof = runner.selectProfile({ profileId: profileSelect.value });
    profileHint.textContent = `${prof.label} (${prof.buildMode || 'full'})`;
    labLink.href = xoctave.labUrl();
    replLink.href = xoctave.replUrl();
    navigateTab(activeTab);
});

runner
    .initialize(true)
    .then((activeProfile) => {
        const profiles = runner.catalog?.profiles || [activeProfile];
        profileSelect.innerHTML = '';
        for (const p of profiles) {
            if (!p.supportsJupyterLite) continue;
            const opt = document.createElement('option');
            opt.value = p.id;
            opt.textContent = `${p.engine} ${p.octaveVersion} (${p.buildMode || 'full'})${p.isDefault ? ' — default' : ''}`;
            opt.selected = p.id === activeProfile.id;
            profileSelect.appendChild(opt);
        }
        profileHint.textContent = `${activeProfile.label} (${activeProfile.buildMode || 'full'})`;
        labLink.href = xoctave.labUrl();
        replLink.href = xoctave.replUrl();

        const manifest = runner.manifest;
        if (manifest) {
            const mb = ((manifest.totalBytes || 0) / (1024 * 1024)).toFixed(2);
            metaBar.classList.add('ok');
            metaStatus.textContent = `Bundled GNU Octave ${manifest.octaveVersion || manifest.version} (xeus-octave ${manifest.xeusOctaveVersion || ''}) · SHA-256 manifest (${manifest.fileCount || 0} files)`;
            metaSize.textContent = `Payload: ${mb} MiB · Press Shift+Enter to run a cell`;
        }
    })
    .catch((err) => {
        metaStatus.textContent = `Manifest unavailable (${err.message})`;
    });
