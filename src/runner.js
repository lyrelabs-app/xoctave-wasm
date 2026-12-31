// src/runner.js
// TeXlyre-style Runner API for GNU Octave WebAssembly (aligned with BusyTexRunner & JuliaRunner).
import { loadCatalog, selectProfile } from './catalog.js';

export class OctaveRunner {
    constructor(config = {}) {
        this.config = {
            basePath: config.basePath || './wasm',
            catalogUrl: config.catalogUrl || `${(config.basePath || './wasm').replace(/\/+$/, '')}/catalog.json`,
            manifestUrl: config.manifestUrl || `${(config.basePath || './wasm').replace(/\/+$/, '')}/runtime-assets.json`,
            engineMode: config.engineMode || 'xoctave', // default selects current xoctave
            octaveVersion: config.octaveVersion || null,
            buildMode: config.buildMode || null,
            profileId: config.profileId || null,
            verbose: Boolean(config.verbose),
        };
        this._initialized = false;
        this._useWorker = true;
        this.catalog = null;
        this.manifest = null;
        this.profile = null;
    }

    async initialize(useWorker = true) {
        this._useWorker = Boolean(useWorker);
        const [catResp, manResp] = await Promise.allSettled([
            loadCatalog(this.config.catalogUrl),
            fetch(this.config.manifestUrl, { credentials: 'same-origin' }).then((r) => (r.ok ? r.json() : null)),
        ]);

        this.manifest = manResp.status === 'fulfilled' ? manResp.value : null;
        if (catResp.status === 'fulfilled') {
            this.catalog = catResp.value;
        } else {
            // Backward-compatible fallback when connecting to an older single-profile release without catalog.json
            const ver = this.manifest?.octaveVersion || 'current';
            this.catalog = {
                schemaVersion: 1,
                defaultProfileId: 'xoctave-current-full',
                profiles: [
                    {
                        id: 'xoctave-current-full',
                        spec: `xoctave:${ver}:full`,
                        engine: 'xoctave',
                        label: `GNU Octave ${ver} (xeus-octave)`,
                        octaveVersion: ver,
                        buildMode: 'full',
                        appBasePath: './app',
                        isDefault: true,
                        supportsJupyterLite: true,
                    },
                ],
            };
        }

        this.profile = selectProfile(this.catalog, this.config);
        this._initialized = true;
        if (this.config.verbose) {
            console.log(`[OctaveRunner] Initialized ${this.profile.id} (worker=${this._useWorker})`);
        }
        return this.profile;
    }

    selectProfile(overrides = {}) {
        if (!this.catalog) throw new Error('OctaveRunner must be initialized before selecting a profile.');
        this.profile = selectProfile(this.catalog, { ...this.config, ...overrides });
        return this.profile;
    }

    getProfile() {
        return this.profile;
    }

    isInitialized() {
        return this._initialized;
    }

    terminate() {
        this._initialized = false;
    }
}
