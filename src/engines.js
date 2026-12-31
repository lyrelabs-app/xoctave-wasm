// src/engines.js
// Engine wrappers following TeXlyre's Runner + Engine pattern (e.g., XeLatex / PdfLatex / LuaLatex).

export class XOctave {
    constructor(runner, verbose = false) {
        this.runner = runner;
        this.verbose = Boolean(verbose);
    }

    /** Return the JupyterLite notebook URL for the active xoctave profile. */
    notebookUrl(notebookPath = '01_linear_algebra.ipynb') {
        const base = this.runner.getProfile()?.appBasePath || './app';
        return `${base.replace(/\/+$/, '')}/notebooks/index.html?path=${encodeURIComponent(notebookPath)}`;
    }

    /** Return the live interactive xoctave REPL URL for the active profile. */
    replUrl() {
        const base = this.runner.getProfile()?.appBasePath || './app';
        return `${base.replace(/\/+$/, '')}/repl/index.html?kernel=xoctave&toolbar=1`;
    }

    /** Return the full JupyterLab URL for the active profile. */
    labUrl() {
        const base = this.runner.getProfile()?.appBasePath || './app';
        return `${base.replace(/\/+$/, '')}/lab/index.html`;
    }
}

export class OctaveCli {
    constructor(runner) {
        this.runner = runner;
    }

    getManifest() {
        return this.runner.manifest;
    }
}
