// src/catalog.js
// Multi-version & multi-engine profile selection for xoctave-wasm.
// Default selection ALWAYS chooses the current feature-complete xoctave engine for backward compatibility.

export async function loadCatalog(catalogUrl = './wasm/catalog.json') {
    const resp = await fetch(catalogUrl, { credentials: 'same-origin' });
    if (!resp.ok) throw new Error(`Failed to load xoctave-wasm catalog: HTTP ${resp.status}`);
    return resp.json();
}

export function selectProfile(catalog, options = {}) {
    const {
        engineMode = 'xoctave', // 'xoctave' (default) | 'octave-wasm' | 'auto'
        octaveVersion = null,   // null (default current) | '11.3' | '10.3' | '9.4' | '7.2.0'
        buildMode = null,       // 'full' | 'channel' | 'minimal'
        profileId = null,
    } = options;

    const profiles = catalog?.profiles || [];
    if (profiles.length === 0) {
        throw new Error('xoctave-wasm catalog contains no runtime profiles.');
    }
    if (profileId) {
        const exact = profiles.find((p) => p.id === profileId);
        if (!exact) throw new Error(`Unknown xoctave-wasm profileId: ${profileId}`);
        return exact;
    }

    // Default fast path: return default xoctave profile when no overrides given
    if ((engineMode === 'xoctave' || engineMode === 'auto') && !octaveVersion && !buildMode) {
        return profiles.find((p) => p.isDefault) || profiles[0];
    }

    const match = profiles.find((p) => {
        if (engineMode !== 'auto' && p.engine !== engineMode) return false;
        if (octaveVersion && p.octaveVersion !== octaveVersion && !String(p.octaveVersion).startsWith(octaveVersion)) {
            return false;
        }
        if (buildMode && p.buildMode !== buildMode) return false;
        return true;
    });

    if (!match) {
        throw new Error(
            `No xoctave-wasm profile matches ${JSON.stringify({ engineMode, octaveVersion, buildMode })}.`,
        );
    }
    return match;
}
