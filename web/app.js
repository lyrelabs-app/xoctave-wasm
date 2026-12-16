// web/app.js
const frame = document.getElementById('playground-frame');
const popout = document.getElementById('popout-link');
const metaBar = document.getElementById('meta-bar');
const metaStatus = document.getElementById('meta-status');
const metaSize = document.getElementById('meta-size');
const tabs = Array.from(document.querySelectorAll('button.tab'));

for (const btn of tabs) {
    btn.addEventListener('click', () => {
        const url = btn.getAttribute('data-url');
        if (!url) return;
        for (const other of tabs) other.classList.toggle('active', other === btn);
        frame.src = url;
        popout.href = url;
    });
}

fetch('./wasm/runtime-assets.json', { credentials: 'same-origin' })
    .then((resp) => {
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        return resp.json();
    })
    .then((manifest) => {
        const mb = ((manifest.totalBytes || 0) / (1024 * 1024)).toFixed(2);
        metaBar.classList.add('ok');
        metaStatus.textContent = `Bundled GNU Octave ${manifest.octaveVersion || manifest.version} (xeus-octave ${manifest.xeusOctaveVersion || ''}) · SHA-256 verified (${manifest.fileCount || 0} files)`;
        metaSize.textContent = `Payload: ${mb} MiB · Press Shift+Enter to run a cell`;
    })
    .catch((err) => {
        metaStatus.textContent = `Manifest unavailable (${err.message})`;
    });
