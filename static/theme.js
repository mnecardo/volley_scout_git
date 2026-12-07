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
if (typeof window.render !== 'function') {
    window.render = function renderCompatibility() {
        if (typeof window.renderState === 'function') return window.renderState();
        if (typeof window.renderAll === 'function') return window.renderAll();
    };
}

/* Start gate: choose a new match, resume the current one, or load a saved match. */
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
        if (!startDialog) return;
        const continueButton = startDialog.querySelector('[data-start-action="continue"]');
        if (!continueButton) return;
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
        Object.assign(startDialog.querySelector('.match-start-card').style, {
            width: 'min(520px, 100%)', padding: '24px', borderRadius: '14px',
            background: 'var(--card-bg, #fff)', color: 'inherit',
            boxShadow: '0 12px 40px rgba(0,0,0,.4)'
        });
        Object.assign(startDialog.querySelector('.match-start-actions').style, {
            display: 'flex', flexWrap: 'wrap', gap: '10px'
        });
        startDialog.querySelector('[data-start-action="new"]').addEventListener('click', () => {
            hideStartDialog();
            if (typeof window.openNewMatchPanel === 'function') window.openNewMatchPanel();
        });
        startDialog.querySelector('[data-start-action="load"]').addEventListener('click', () => {
            document.querySelector('#importFile')?.click();
        });
        startDialog.querySelector('[data-start-action="continue"]').addEventListener('click', () => {
            hideStartDialog();
            if (lineupRequired && typeof window.openLineupPanel === 'function') window.openLineupPanel();
        });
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
        if (method === 'POST' && lineupRequired && guardedEndpoints.has(endpoint)) return blockResponse();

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
                currentMatchState = result;
                setLineupRequired(result.lineup_required);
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

/* The new-match setup asks for both teams and the full roster before lineup. */
(function addOpponentTeamToNewMatchSetup() {
    const storageKey = 'volleyScoutOpponentName';

    function setupOpponentField() {
        const panel = document.querySelector('#newMatchPanel');
        const homeInput = document.querySelector('#newTeamName');
        if (!panel || !homeInput || document.querySelector('#newOpponentName')) return;

        const homeLabel = homeInput.closest('label');
        if (homeLabel) {
            const labelText = homeLabel.firstChild;
            if (labelText && labelText.nodeType === Node.TEXT_NODE) labelText.textContent = 'Squadra di casa';
        }

        const opponentLabel = document.createElement('label');
        opponentLabel.className = 'team-name-field';
        opponentLabel.style.display = 'block';
        opponentLabel.style.marginTop = '10px';
        opponentLabel.innerHTML = 'Squadra avversaria<input id="newOpponentName" type="text" placeholder="Avversari" autocomplete="organization">';
        homeInput.closest('label')?.insertAdjacentElement('afterend', opponentLabel);
        const opponentInput = document.querySelector('#newOpponentName');
        if (opponentInput) {
            opponentInput.value = localStorage.getItem(storageKey) || '';
            opponentInput.addEventListener('input', () => localStorage.setItem(storageKey, opponentInput.value.trim()));
        }

        if (!document.querySelector('#matchTeamsLabel')) {
            const title = document.querySelector('header .topbar h1');
            if (title) {
                const teamsLabel = document.createElement('small');
                teamsLabel.id = 'matchTeamsLabel';
                teamsLabel.style.display = 'block';
                teamsLabel.style.fontSize = '.78rem';
                teamsLabel.style.opacity = '.8';
                title.insertAdjacentElement('afterend', teamsLabel);
            }
        }
        updateTeamsLabel();
    }

    function updateTeamsLabel(homeName) {
        const label = document.querySelector('#matchTeamsLabel');
        if (!label) return;
        const home = homeName || document.querySelector('#newTeamName')?.value.trim() || 'Squadra di casa';
        const away = localStorage.getItem(storageKey) || 'Avversari';
        label.textContent = `${home} · ${away}`;
    }

    const previousFetch = window.fetch.bind(window);
    window.fetch = async function(input, init = {}) {
        const url = new URL(typeof input === 'string' ? input : input.url, window.location.href);
        const method = String(init.method || (typeof input !== 'string' && input.method) || 'GET').toUpperCase();
        if (method === 'POST' && url.pathname === '/api/new-match' && init.body) {
            try {
                const payload = JSON.parse(init.body);
                payload.opponent_name = document.querySelector('#newOpponentName')?.value.trim() || 'Avversari';
                localStorage.setItem(storageKey, payload.opponent_name);
                init = {...init, body: JSON.stringify(payload)};
                updateTeamsLabel(payload.team_name);
            } catch (e) {}
        }
        return previousFetch(input, init);
    };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', setupOpponentField, {once:true});
    else setupOpponentField();
})();
