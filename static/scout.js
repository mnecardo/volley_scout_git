let state = null;
let selected = 'Z1';
let scoutMode = localStorage.getItem('scoutMode') || 'simple';

const simpleSkills = [
 ['Serve', 'Battuta'],
 ['Attack', 'Attacco'],
 ['Reception', 'Ricezione / Difesa'],
 ['Block', 'Muro']
];

const fullSkills = [
 ['Serve', 'Battuta'],
 ['Reception', 'Ricezione'],
 ['Set', 'Alzata'],
 ['Attack', 'Attacco'],
 ['Block', 'Muro'],
 ['Dig', 'Difesa']
];

async function call(url, data = {}) {
 const r = await fetch(url, {
 method: 'POST',
 headers: {'Content-Type': 'application/json'},
 body: JSON.stringify(data)
 });
 const j = await r.json();
 if (!r.ok) {
 status(j.error || 'Errore');
 return null;
 }
 state = j;
 render();
 return j;
}

function status(text) {
 document.querySelector('#status').textContent = text;
}

function setScoutMode(mode) {
 scoutMode = mode;
 localStorage.setItem('scoutMode', mode);
 renderActions();
 renderMode();
}

function renderMode() {
 document.querySelectorAll('[data-mode]').forEach(btn => {
 btn.classList.toggle('active', btn.dataset.mode === scoutMode);
 });
}

function actionButtonsHtml(zone) {
 const skills = scoutMode === 'simple' ? simpleSkills : fullSkills;
 const fullEvaluations = [['#', '#', 'point'], ['+', '+'], ['!', '!'], ['-', '-'], ['=', '=', 'error']];
 const defaultSimpleEvaluations = [['#', '+', 'point'], ['=', '-', 'error']];
 const receptionSimpleEvaluations = [['=', '-', 'error']];

 return `<div class="player-actions ${scoutMode}">
 ${skills.map(([skill, label]) => {
 const evaluations = scoutMode === 'simple'
 ? (skill === 'Reception' ? receptionSimpleEvaluations : defaultSimpleEvaluations)
 : fullEvaluations;

 return `<div class="player-skill">
 <span>${label}</span>
 <div>
 ${evaluations.map(([evaluation, text, css = '']) => `
 <button type="button" class="mini-action ${css}"
 onclick="event.stopPropagation(); actionForZone('${zone}', '${skill}', '${evaluation}')">${text}</button>
 `).join('')}
 </div>
 </div>`;
 }).join('')}
 </div>`;
}

function renderActions() {
 const actions = document.querySelector('#actions');
 if (actions) {
 actions.innerHTML = '<div class="inline-actions-note">Azioni disponibili direttamente nella scheda del giocatore selezionato.</div>';
 }
}

function actionForZone(zone, skill, evaluation) {
 actionOnZone(zone, skill, evaluation);
}

function playerSetSummary(playerNumber) {
 const playerEvents = (state.events || []).filter(e =>
 e.kind === 'player' &&
 e.player &&
 Number(e.player.number) === Number(playerNumber)
 );

 const sets = [...new Set(playerEvents.map(e => Number(e.set)))].sort((a, b) => a - b);
 if (!sets.length) {
 return '<div class="player-trend empty">Nessun dato</div>';
 }

 return `<div class="player-trend">
 ${sets.map(setNo => {
 const events = playerEvents.filter(e => Number(e.set) === setNo);
 const points = events.filter(e => e.evaluation === '#').length;
 const errors = events.filter(e => e.evaluation === '=').length;
 const total = events.length;
 const errorPct = total ? Math.round((errors / total) * 100) : 0;
 const delta = points - errors;
 const trendClass = delta > 0 ? 'good' : delta < 0 ? 'bad' : 'neutral';
 const trend = delta > 0 ? '▲' : delta < 0 ? '▼' : '■';
 return `<div class="set-trend ${trendClass}" title="Set ${setNo}: ${points} punti, ${errors} errori, ${total} azioni">
 <span>S${setNo}</span>
 <b>${trend} +${points}/-${errors}</b>
 <small>E ${errorPct}%</small>
 </div>`;
 }).join('')}
 </div>`;
}

function renderPlayerNotesSection(p) {
    const notes = p.notes || [];
    return `
        <div class="player-notes-container" style="margin-top: 10px; border-top: 1px solid #ddd; padding-top: 8px;">
            <strong>📝 Note Giocatore (Incrementali):</strong>
            <div class="notes-list" style="max-height: 120px; overflow-y: auto; margin: 6px 0; display: flex; flex-direction: column; gap: 4px;">
                ${notes.length ? notes.map(n => `
                    <div class="note-item" style="background: #fff3cd; padding: 5px 8px; border-radius: 6px; font-size: 0.85rem; border-left: 3px solid #ffc107;">
                        <small style="color: #6c757d;">Set ${n.set} - ${n.timestamp.replace('T', ' ')}</small>
                        <div>${n.text}</div>
                    </div>
                `).join('') : '<small style="color: #888;">Nessuna nota registrata per questo giocatore.</small>'}
            </div>
            <div style="display: flex; gap: 5px; margin-top: 6px;" onclick="event.stopPropagation()">
                <input type="text" id="newPlayerNoteInput" placeholder="Aggiungi nuova nota..." style="flex: 1; padding: 6px; border-radius: 6px; border: 1px solid #ccc; font-size: 0.9rem;">
                <button type="button" onclick="submitPlayerNote(${p.number})" style="padding: 6px 12px; background: #176b45; color: white; border: none; border-radius: 6px; cursor: pointer;">Aggiungi</button>
            </div>
        </div>
    `;
}

async function submitPlayerNote(number) {
    const input = document.querySelector('#newPlayerNoteInput');
    if (!input || !input.value.trim()) return;
    const note = input.value.trim();
    input.value = '';
    await call('/api/player-note', { number, note });
    status(`Nota aggiunta per il giocatore #${number}`);
}

function render() {
    if (!state) return;
    document.querySelector('#home').textContent = state.home;
    document.querySelector('#away').textContent = state.away;
    document.querySelector('#set').textContent = 'SET ' + state.set;
    const servingBadge = document.querySelector('#servingBadge');

    if (servingBadge) {
        if (state.serving === 'home') {
            servingBadge.textContent = '🎾 NOI AL SERVIZIO';
            servingBadge.className = 'serving-badge home';
        } else if (state.serving === 'away') {
            servingBadge.textContent = '🎾 AVVERSARI AL SERVIZIO';
            servingBadge.className = 'serving-badge away';
        } else {
            servingBadge.textContent = '';
        }
    }
    document.querySelector('#setScores').textContent = state.set_scores.map(x => x.join('-')).join(' | ');

    document.querySelectorAll('.zone').forEach(btn => {
        const z = btn.dataset.zone;
        const p = state.court[z];
        const inlineActions = actionButtonsHtml(z);
        const trend = playerSetSummary(p.number);
        btn.innerHTML = `<div class="zone-player"><small>${z}</small><strong>#${p.number} ${p.name}</strong><small>${p.role || ''}</small>${trend}</div>${inlineActions}`;
        btn.classList.toggle('selected', z === selected);
    });

    const p = state.court[selected];
    const selectedContainer = document.querySelector('#selected');
    if (selectedContainer) {
        selectedContainer.innerHTML = `
            <div>${selected} · #${p.number} ${p.name} <small>(${p.role || ''})</small></div>
            ${renderPlayerNotesSection(p)}
        `;
    }

    document.querySelector('#bench').innerHTML = state.bench.length
        ? state.bench.map(p => `<button onclick="substitute(${p.number})"><strong>ENTRA #${p.number} ${p.name}</strong><br><small>${p.role || ''}</small></button>`).join('')
        : '<span>Nessun giocatore in panchina</span>';

    renderMode();
    renderActions();
}

function select(zone) {
 selected = zone;
 render();
 status('Zona selezionata: ' + zone);
}

function action(skill, evaluation) {
 actionOnZone(selected, skill, evaluation);
}

function actionOnZone(zone, skill, evaluation) {
 const p = state.court[zone];
 call('/api/action', {
 zone,
 skill,
 evaluation,
 mode: scoutMode
 });
 status(`#${p.number} ${p.name} · ${skill} · ${evaluation}`);
}

function opponent(type) {
 call('/api/opponent', {type});
 status(type === 'point' ? 'Punto avversari' : 'Errore avversari');
}

function rotate() {
 call('/api/rotate');
 status('Rotazione effettuata');
}

function undo() {
 call('/api/undo');
 status('Ultima operazione annullata');
}

async function closeSet() {
 if (!confirm('Chiudere il set corrente?')) return;
 const j = await call('/api/close-set');
 if (j) openLineupPanel();
}

let lineupDraft = {};
let lineupSelectedPlayer = null;
let initialServing = null;

function allPlayers() {
 return [...Object.values(state.court), ...state.bench]
 .filter((p, i, a) => a.findIndex(x => Number(x.number) === Number(p.number)) === i)
 .sort((a, b) => Number(a.number) - Number(b.number));
}

function openLineupPanel() {
 document.querySelector('#lineupTitle').textContent = `Formazione iniziale SET ${state.set}`;
 lineupDraft = {};
 Object.entries(state.court).forEach(([zone, player]) => {
 lineupDraft[zone] = Number(player.number);
 });
 lineupSelectedPlayer = null;
 initialServing = null;
 renderLineupEditor();
 renderInitialServing();
 const panel = document.querySelector('#lineupPanel');
 panel.classList.remove('hidden');
 panel.scrollIntoView({behavior: 'smooth', block: 'start'});
 status(`Conferma la formazione iniziale del SET ${state.set}`);
}

function renderLineupEditor() {
 const players = allPlayers();
 const assigned = new Set(Object.values(lineupDraft).map(Number));

 document.querySelectorAll('[data-drop-zone]').forEach(zoneEl => {
 const zone = zoneEl.dataset.dropZone;
 const num = lineupDraft[zone];
 const p = players.find(x => Number(x.number) === Number(num));
 const slot = zoneEl.querySelector('.lineup-slot');
 slot.innerHTML = p ? playerCard(p, true) : '<span class="empty-slot">Trascina qui</span>';
 zoneEl.ondragover = e => { e.preventDefault(); zoneEl.classList.add('drag-over'); };
 zoneEl.ondragleave = () => zoneEl.classList.remove('drag-over');
 zoneEl.ondrop = e => {
 e.preventDefault();
 zoneEl.classList.remove('drag-over');
 const n = Number(e.dataTransfer.getData('text/plain'));
 assignPlayerToZone(n, zone);
 };
 zoneEl.onclick = e => {
 if (e.target.closest('.lineup-player')) return;
 if (lineupSelectedPlayer !== null) assignPlayerToZone(lineupSelectedPlayer, zone);
 };
 });

 document.querySelector('#lineupRoster').innerHTML = players
 .filter(p => !assigned.has(Number(p.number)))
 .map(p => playerCard(p, false))
 .join('');

 bindLineupCards();
}

function playerCard(p, onCourt) {
 return `<div class="lineup-player ${lineupSelectedPlayer === Number(p.number) ? 'picked' : ''}"
 draggable="true" data-player-number="${p.number}">
 <strong>#${p.number} ${p.name}</strong><small>${p.role || ''}</small>
 ${onCourt ? '<span class="remove-player" title="Rimuovi">×</span>' : ''}
 </div>`;
}

function bindLineupCards() {
 document.querySelectorAll('.lineup-player').forEach(card => {
 const n = Number(card.dataset.playerNumber);
 card.ondragstart = e => e.dataTransfer.setData('text/plain', String(n));
 card.onclick = e => {
 if (e.target.classList.contains('remove-player')) {
 Object.keys(lineupDraft).forEach(z => {
 if (Number(lineupDraft[z]) === n) delete lineupDraft[z];
 });
 lineupSelectedPlayer = null;
 } else {
 lineupSelectedPlayer = lineupSelectedPlayer === n ? null : n;
 }
 renderLineupEditor();
 };
 });
}

function assignPlayerToZone(number, zone) {
 Object.keys(lineupDraft).forEach(z => {
 if (Number(lineupDraft[z]) === Number(number)) delete lineupDraft[z];
 });
 lineupDraft[zone] = Number(number);
 lineupSelectedPlayer = null;
 renderLineupEditor();
}

function clearLineup() {
 lineupDraft = {};
 lineupSelectedPlayer = null;
 renderLineupEditor();
}

function selectInitialServing(team) {
 initialServing = team;
 renderInitialServing();

 status(
 team === 'home'
 ? 'Battuta iniziale: NOI'
 : 'Battuta iniziale: AVVERSARI'
 );
}

function renderInitialServing() {
 document.querySelectorAll('[data-serving]').forEach(btn => {
 btn.classList.toggle(
 'active-serving',
 btn.dataset.serving === initialServing
 );
 });
}

async function confirmLineup() {
 const zones = ['Z1', 'Z2', 'Z3', 'Z4', 'Z5', 'Z6'];
 if (!zones.every(z => lineupDraft[z])) {
 status('Errore: assegna un giocatore a tutte le posizioni');
 return;
 }
 if (!initialServing) {
 status('Errore: seleziona chi batte per primo nel set');
 return;
 }

 const j = await call('/api/set-lineup', {
 lineup: lineupDraft,
 serving: initialServing
 });
 if (j) {
 document.querySelector('#lineupPanel').classList.add('hidden');
 selected = 'Z1';
 render();
 status(`Formazione SET ${state.set} confermata`);
 }
}

function substitute(number) {
 if (!state || !state.court || !state.court[selected]) {
 status('Seleziona prima una zona del campo');
 return;
 }

 const out = state.court[selected];

 if (confirm(`Sostituire #${out.number} ${out.name} con #${number} in ${selected}?`)) {
 call('/api/substitution', {
 zone: selected,
 bench_number: Number(number)
 });
 status('Sostituzione registrata');
 }
}

function rosterRow(player = {}) {
 const number = player.number ?? '';
 const name = player.name ?? '';
 const role = player.role ?? '';
 return `<div class="new-roster-row">
 <input class="roster-number" type="number" min="1" max="99" placeholder="#" value="${number}">
 <input class="roster-name" type="text" placeholder="Nome giocatore" value="${name}">
 <select class="roster-role">
 <option value="" ${role === '' ? 'selected' : ''}>Ruolo</option>
 <option value="Palleggiatore" ${role === 'Palleggiatore' ? 'selected' : ''}>Palleggiatore</option>
 <option value="Opposto" ${role === 'Opposto' ? 'selected' : ''}>Opposto</option>
 <option value="Schiacciatore" ${role === 'Schiacciatore' ? 'selected' : ''}>Schiacciatore</option>
 <option value="Centrale" ${role === 'Centrale' ? 'selected' : ''}>Centrale</option>
 <option value="Libero" ${role === 'Libero' ? 'selected' : ''}>Libero</option>
 </select>
 <button type="button" class="danger" onclick="this.closest('.new-roster-row').remove()">×</button>
 </div>`;
}

function openNewMatchPanel() {
 const panel = document.querySelector('#newMatchPanel');
 const rows = document.querySelector('#newRosterRows');
 const players = allPlayers();
 document.querySelector('#newTeamName').value = document.querySelector('header .scoreboard span')?.textContent || 'Mia Squadra';
 rows.innerHTML = players.map(rosterRow).join('');
 panel.classList.remove('hidden');
 document.querySelector('#lineupPanel').classList.add('hidden');
 panel.scrollIntoView({behavior: 'smooth', block: 'start'});
 status('Imposta il roster della nuova partita');
}

function cancelNewMatch() {
 document.querySelector('#newMatchPanel').classList.add('hidden');
 status('Nuova partita annullata');
}

function addRosterRow() {
 document.querySelector('#newRosterRows').insertAdjacentHTML('beforeend', rosterRow());
}

async function createNewMatch() {
 const players = [...document.querySelectorAll('.new-roster-row')].map(row => ({
 number: row.querySelector('.roster-number').value,
 name: row.querySelector('.roster-name').value.trim(),
 role: row.querySelector('.roster-role').value
 })).filter(p => p.number !== '' || p.name !== '');

 if (players.length < 6) {
 status('Errore: inserisci almeno 6 giocatori');
 return;
 }

 const response = await fetch('/api/new-match', {
 method: 'POST',
 headers: {'Content-Type': 'application/json'},
 body: JSON.stringify({
 team_name: document.querySelector('#newTeamName').value.trim() || 'Mia Squadra',
 players
 })
 });
 const result = await response.json();
 if (!response.ok) {
 status(result.error || 'Errore durante la creazione della partita');
 return;
 }

 state = result;
 document.querySelector('#newMatchPanel').classList.add('hidden');
 render();
 openLineupPanel();
 status('Roster salvato. Imposta formazione iniziale e battuta del SET 1');
}

async function resetGame() {
 if (!confirm('Azzerare partita, punteggio ed eventi?')) return;
 const j = await call('/api/reset');
 if (j) openLineupPanel();
}

async function saveGame() {
 const j = await call('/api/save');
 const statusMsg = j && j.file ? 'Partita salvata in data/' + j.file : '';
 status(statusMsg);
}

async function saveOvs() {
 const j = await call('/api/save-ovs');
 if (j && j.file) status('File OVS salvato in data/' + j.file);
}

document.querySelectorAll('.zone').forEach(btn => {
 btn.addEventListener('click', () => select(btn.dataset.zone));
});

document.querySelectorAll('[data-mode]').forEach(btn => {
 btn.addEventListener('click', () => setScoutMode(btn.dataset.mode));
});

fetch('/api/state')
 .then(r => r.json())
 .then(j => {
 state = j;
 render();
 if (state.lineup_required) openLineupPanel();
 });
 
function rotateLineup(direction) {
 const chain = ['Z1', 'Z6', 'Z5', 'Z4', 'Z3', 'Z2'];
 const newDraft = {};
 chain.forEach((z, i) => {
 const sourceIndex = direction === 'right'
 ? (i - 1 + 6) % 6
 : (i + 1) % 6;
 const sourceZone = chain[sourceIndex];
 if (lineupDraft[sourceZone] !== undefined) {
 newDraft[z] = lineupDraft[sourceZone];
 }
 });
 lineupDraft = newDraft;
 renderLineupEditor();
 status(direction === 'right' ? 'Formazione ruotata a destra' : 'Formazione ruotata a sinistra');
}

function renderPlayerNotesSection(p) {
    const notes = p.notes || [];
    return `
        <div class="player-notes-container" style="margin-top: 10px; border-top: 1px solid #ddd; padding-top: 8px;">
            <strong>📝 Note Giocatore (Incrementali):</strong>
            <div class="notes-list" style="max-height: 120px; overflow-y: auto; margin: 6px 0; display: flex; flex-direction: column; gap: 4px;">
                ${notes.length ? notes.map(n => `
                    <div class="note-item" style="background: #fff3cd; padding: 5px 8px; border-radius: 6px; font-size: 0.85rem; border-left: 3px solid #ffc107;">
                        <small style="color: #6c757d;">Set ${n.set} - ${n.timestamp.replace('T', ' ')}</small>
                        <div>${n.text}</div>
                    </div>
                `).join('') : '<small style="color: #888;">Nessuna nota registrata per questo giocatore.</small>'}
            </div>
            <div style="display: flex; gap: 5px; margin-top: 6px;">
                <input type="text" id="newPlayerNoteInput" placeholder="Aggiungi nuova nota..." style="flex: 1; padding: 6px; border-radius: 6px; border: 1px solid #ccc; font-size: 0.9rem;">
                <button type="button" onclick="submitPlayerNote(${p.number})" style="padding: 6px 12px; background: #176b45; color: white; border: none; border-radius: 6px; cursor: pointer;">Aggiungi</button>
            </div>
        </div>
    `;
}

async function submitPlayerNote(number) {
    const input = document.querySelector('#newPlayerNoteInput');
    if (!input || !input.value.trim()) return;
    const note = input.value.trim();
    input.value = '';
    await call('/api/player-note', { number, note });
    status(`Nota aggiunta per il giocatore #${number}`);
}

async function closeMatch() {
    if (!confirm('Vuoi chiudere ufficialmente la partita? Verrà salvato il file riepilogativo finale.')) return;
    
    const res = await fetch('/api/close-match', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'}
    });
    
    if (res.ok) {
        const data = await res.json();
        status(`🏁 Partita conclusa e salvata in data/${data.file}!`);
        alert(`Partita chiusa con successo!\nFile salvato: data/${data.file}`);
    } else {
        status('Errore durante la chiusura della partita.');
    }
}

function loadGameFile(event) {
    const file = event.target.files[0];
    if (!file) return;
    
    const reader = new FileReader();
    reader.onload = async function(e) {
        try {
            const data = JSON.parse(e.target.result);
            const res = await fetch('/api/load-match', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            
            if (res.ok) {
                state = await res.json();
                render();
                status("📂 Partita caricata con successo! Puoi riprendere lo scout.");
            } else {
                status("Errore durante il caricamento del file.");
            }
        } catch (err) {
            status("Errore: il file selezionato non è un JSON valido.");
            console.error(err);
        }
    };
    reader.readAsText(file);
}