function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('volleyScoutTheme', theme);
    const button = document.querySelector('#themeToggle');
    if (button) {
        button.textContent = theme === 'dark' ? '☀️ Tema chiaro' : '🌙 Tema scuro';
    }
}

function toggleTheme() {
    const current = document.documentElement.dataset.theme || 'light';
    applyTheme(current === 'dark' ? 'light' : 'dark');
}

(function initTheme() {
    const saved = localStorage.getItem('volleyScoutTheme');
    const preferred = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    applyTheme(saved || preferred);
})();

// Compatibility bridge for scout.js versions that still call render().
// Resolve the active renderer when called, after scout.js has loaded.
if (typeof window.render !== 'function') {
    window.render = function renderCompatibility() {
        if (typeof window.renderState === 'function') return window.renderState();
        if (typeof window.renderAll === 'function') return window.renderAll();
    };
}

/* Start gate: retain the choice to start a new match, resume the current one,
   or load a saved match before entering the scouting screen. */
(function initMatchStartGate() {
    const nativeFetch = window.fetch.bind(window);
    const guardedEndpoints = new Set([
        '/api/action', '/api/opponent', '/api/rotate', '/api/substitution',
        '/api/undo', '/api/close-set', '/api/player-note', '/api/save',
        '/api/save-ovs', '/api/close-match'
    ]);
    let lineupRequired = false;
    let currentMatchState = null;
    let domReady = document.readyState !== 'loading';
    let stateReady = false;
    let startDialog;

    function setLineupRequired(value) {
        lineupRequired = Boolean(value);
        if (startDialog) {
            const continueButton = startDialog.querySelector('[data-start-action="continue"]');
            if (continueButton) {
                const hasCurrentMatch = currentMatchState && (
                    Number(currentMatchState.set || 1) > 1 ||
                    Number(currentMatchState.home || 0) > 0 ||
                    Number(currentMatchState.away || 0) > 0 ||
                    (Array.isArray(currentMatchState.events) && currentMatchState.events.length > 0) ||
                    (Array.isArray(currentMatchState.set_scores) && currentMatchState.set_scores.length > 0)
                );
                continueButton.hidden = !hasCurrentMatch;
                continueButton.textContent = lineupRequired
                    ? 'Continua partita · imposta formazione'
                    : 'Riprendi partita in corso';
            }
        }
    }

    function hideStartDialog() {
        if (startDialog) startDialog.hidden = true;
    }

    function showStartDialog() {
        if (!startDialog || !domReady || !stateReady) return;
        startDialog.hidden = false;
        setLineupRequired(lineupRequired);
    }

    function buildStartDialog() {
        if (startDialog) return;
        startDialog = document.createElement('div');
        startDialog.id = 'matchStartDialog';
        startDialog.setAttribute('role', 'dialog');
        startDialog.setAttribute('aria-modal', 'true');
        startDialog.setAttribute('aria-labelledby', 'matchStartTitle');
        startDialog.innerHTML = `
            <div class="match-start-card">
                <h2 id="matchStartTitle">Volley Scout</h2>
                <p>Scegli come iniziare: crea una nuova partita oppure carica un salvataggio per riprendere.</p>
                <div class="match-start-actions">
                    <button type="button" class="point" data-start-action="new">➕ Nuova partita</button>
                    <button type="button" data-start-action="load">📂 Carica file e riprendi</button>
                    <button type="button" data-start-action="continue" hidden>Riprendi partita in corso</button>
                </div>
            </div>`;
        Object.assign(startDialog.style, {
            position: 'fixed', inset: '0', zIndex: '3000',
            display: 'grid', placeItems: 'center', padding: '16px',
            background: 'rgba(5, 11, 20, 0.78)'
        });
        const card = startDialog.querySelector('.match-start-card');
        Object.assign(card.style, {
            width: 'min(520px, 100%)', padding: '24px', borderRadius: '14px',
            background: 'var(--card-bg, #fff)', color: 'inherit',
            boxShadow: '0 12px 40px rgba(0,0,0,.4)'
        });
        const actions = startDialog.querySelector('.match-start-actions');
        Object.assign(actions.style, {display: 'flex', flexWrap: 'wrap', gap: '10px'});
        startDialog.querySelector('[data-start-action="new"]').addEventListener('click', () => {
            hideStartDialog();
            if (typeof window.openNewMatchPanel === 'function') window.openNewMatchPanel();
        });
        startDialog.querySelector('[data-start-action="load"]').addEventListener('click', () => {
            const input = document.querySelector('#importFile');
            if (input) input.click();
        });
        startDialog.querySelector('[data-start-action="continue"]').addEventListener('click', () => {
            hideStartDialog();
            if (lineupRequired && typeof window.openLineupPanel === 'function') {
                window.openLineupPanel();
            }
        });
        const importInput = document.querySelector('#importFile');
        if (importInput) {
            importInput.addEventListener('change', () => {
                if (!importInput.files || !importInput.files.length) showStartDialog();
                else hideStartDialog();
            });
        }
        document.body.appendChild(startDialog);
    }

    function blockResponse() {
        return new Response(JSON.stringify({error: 'Prima conferma la formazione iniziale.'}), {
            status: 409,
            headers: {'Content-Type': 'application/json'}
        });
    }

    window.fetch = async function(input, init = {}) {
        const url = new URL(typeof input === 'string' ? input : input.url, window.location.href);
        const method = String(init.method || (typeof input !== 'string' && input.method) || 'GET').toUpperCase();
        const endpoint = url.pathname;

        if (method === 'POST' && lineupRequired && guardedEndpoints.has(endpoint)) {
            return blockResponse();
        }

        const response = await nativeFetch(input, init);
        if (!response.ok) return response;

        if (method === 'GET' && endpoint === '/api/state') {
            try {
                currentMatchState = await response.clone().json();
                setLineupRequired(currentMatchState.lineup_required);
                stateReady = true;
                buildStartDialog();
                showStartDialog();
                return new Response(JSON.stringify({...currentMatchState, lineup_required: false}), {
                    status: response.status,
                    statusText: response.statusText,
                    headers: response.headers
                });
            } catch (e) {}
        }

        if (method === 'POST' && ['/api/new-match', '/api/set-lineup', '/api/load-match', '/api/close-set', '/api/reset'].includes(endpoint)) {
            try {
                const result = await response.clone().json();
                if (endpoint === '/api/new-match' || endpoint === '/api/close-set' || endpoint === '/api/reset') {
                    currentMatchState = result;
                    setLineupRequired(result.lineup_required);
                } else if (endpoint === '/api/set-lineup' || endpoint === '/api/load-match') {
                    currentMatchState = result;
                    setLineupRequired(result.lineup_required);
                    if (lineupRequired && endpoint === '/api/load-match') {
                        setTimeout(() => {
                            if (typeof window.openLineupPanel === 'function') window.openLineupPanel();
                        }, 0);
                    }
                }
            } catch (e) {}
        }
        return response;
    };

    if (!domReady) {
        document.addEventListener('DOMContentLoaded', () => {
            domReady = true;
            showStartDialog();
        }, {once: true});
    }
})();
