const POINT_SKILLS = new Set(["Serve", "Attack", "Block"]);
const SKILLS_LIST = ["Serve", "Reception", "Attack", "Block", "Dig"];
const SKILL_LABELS = {
    Serve: "Battuta",
    Reception: "Ricezione",
    Attack: "Attacco",
    Block: "Muro",
    Dig: "Difesa"
};
const EVALUATIONS_LIST = ["#", "+", "!", "-", "="];
const ZONES_LIST = ["Z4", "Z3", "Z2", "Z5", "Z6", "Z1"];
const FRONT_ROW_ZONES = new Set(["Z4", "Z3", "Z2"]);
const PLAYER_NOTES_STORAGE_KEY = "volley_scout_player_notes_v1";

function getSkillLabel(skill) {
    return SKILL_LABELS[skill] || skill || "Altro";
}
let state = {
    set: 1,
    home: 0,
    away: 0,
    events: [],
    set_scores: [],
    court: {},
    bench: [],
    lineup_required: true,
    serving: "home",
    mode: "full"
};

let selectedZone = null;
let selectedSkill = "Attack";
let playerNotes = loadPlayerNotesFromStorage();

// Stato temporaneo formazione e nuova partita
let lineupDraft = {};
let lineupSelectedRosterNumber = null;
let lineupInitialServing = "home";
let newMatchRosterDraft = [];

function loadPlayerNotesFromStorage() {
    try {
        const raw = localStorage.getItem(PLAYER_NOTES_STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : {};
        return parsed && typeof parsed === "object" ? parsed : {};
    } catch (e) {
        return {};
    }
}

function savePlayerNotesToStorage() {
    try {
        localStorage.setItem(PLAYER_NOTES_STORAGE_KEY, JSON.stringify(playerNotes));
    } catch (e) {}
}

function getPlayerNoteText(playerNumber) {
    if (playerNumber === undefined || playerNumber === null) return "";
    return String(playerNotes[String(playerNumber)] || "");
}

function setPlayerNoteText(playerNumber, text) {
    if (playerNumber === undefined || playerNumber === null) return;
    const key = String(playerNumber);
    const cleaned = String(text || "").trim();
    if (cleaned) {
        playerNotes[key] = cleaned;
    } else {
        delete playerNotes[key];
    }
    savePlayerNotesToStorage();
    const activePlayer = getSelectedPlayer();
    if (activePlayer && Number(activePlayer.number) === Number(playerNumber)) {
        renderPlayerDetails(activePlayer);
    }
}

function getSelectedPlayer() {
    if (!selectedZone || !state.court || !state.court[selectedZone]) return null;
    return state.court[selectedZone];
}

function isLiberoPlayer(p) {
    return Boolean(p && String(p.role || "").trim().toLowerCase() === "libero");
}

// ============================================================================
// AGGREGATORE UNICO DEGLI EVENTI
// ============================================================================
function buildMatchSummary(events = [], currentSet = 1) {
    const summary = {
        team: {
            actions: 0,
            pointsScored: 0,      // Nostri punti diretti (# su Serve/Attack/Block)
            opponentErrors: 0,    // Err.Avv
            totalHomePoints: 0,   // Punti totali NOI
            directErrors: 0,      // Nostri errori diretti (=)
            pointErrors: 0,       // Errori che danno punto all'avversario
            opponentPoints: 0,    // + Pt Avv
            totalAwayPoints: 0,   // Punti totali AVV
            breakPoints: 0,       // Punti fatti quando batte NOI
            sideOutPoints: 0,     // Punti fatti quando batte AVV
            bySkill: {}
        },
        players: {},
        bySet: {},
        recentPoints: [],
        recentTimeline: []
    };

    const ensureSkillBucket = (container, skill) => {
        if (!container[skill]) {
            container[skill] = { total: 0, "#": 0, "+": 0, "!": 0, "-": 0, "=": 0 };
        }
        return container[skill];
    };

    const ensurePlayerBucket = (player) => {
        const num = Number(player.number);
        if (!summary.players[num]) {
            summary.players[num] = {
                number: num,
                name: player.name || `#${num}`,
                role: player.role || "",
                actions: 0,
                points: 0,
                errors: 0,
                bySkill: {},
                bySet: {},
                recentPoints: []
            };
        }
        return summary.players[num];
    };

    for (const ev of (Array.isArray(events) ? events : [])) {
        if (!ev || typeof ev !== "object") continue;
        const setNo = Number(ev.set || currentSet || 1);
        if (!summary.bySet[setNo]) {
            summary.bySet[setNo] = { homePoints: 0, awayPoints: 0, actions: 0, errors: 0 };
        }

        if (ev.kind === "player" && ev.player) {
            const pBucket = ensurePlayerBucket(ev.player);
            const skill = ev.skill || "Altro";
            const evalSym = String(ev.evaluation || "").trim();
            const mode = ev.mode || "full";

            summary.team.actions += 1;
            pBucket.actions += 1;
            summary.bySet[setNo].actions += 1;

            if (!pBucket.bySet[setNo]) {
                pBucket.bySet[setNo] = { actions: 0, points: 0, errors: 0 };
            }
            pBucket.bySet[setNo].actions += 1;

            const tSkill = ensureSkillBucket(summary.team.bySkill, skill);
            const pSkill = ensureSkillBucket(pBucket.bySkill, skill);
            tSkill.total += 1;
            pSkill.total += 1;
            if (evalSym in tSkill) {
                tSkill[evalSym] += 1;
                pSkill[evalSym] += 1;
            }

            const isPoint = evalSym === "#" && (mode === "simple" || POINT_SKILLS.has(skill));
            const isError = evalSym === "=";
            const givesAwayPoint = evalSym === "=" && (mode === "simple" || POINT_SKILLS.has(skill));

            if (isPoint) {
                summary.team.pointsScored += 1;
                summary.team.totalHomePoints += 1;
                summary.bySet[setNo].homePoints += 1;
                pBucket.points += 1;
                pBucket.bySet[setNo].points += 1;

                if (ev.before_serving === "home") summary.team.breakPoints += 1;
                else summary.team.sideOutPoints += 1;

                const ptItem = {
                    set: setNo,
                    number: pBucket.number,
                    playerName: pBucket.name,
                    skill: getSkillLabel(skill),
                    zone: ev.zone || "",
                    note: ev.note || ""
                };
                pBucket.recentPoints.push(ptItem);
                summary.recentPoints.push({
                    ...ptItem,
                    label: `#${pBucket.number} ${pBucket.name}`
                });
            }

            if (isError) {
                summary.team.directErrors += 1;
                summary.bySet[setNo].errors += 1;
                pBucket.errors += 1;
                pBucket.bySet[setNo].errors += 1;
            }

            if (givesAwayPoint) {
                summary.team.pointErrors += 1;
                summary.team.totalAwayPoints += 1;
                summary.bySet[setNo].awayPoints += 1;
            }

           summary.recentTimeline.push({
                kind: "player",
                set: setNo,
                label: `#${pBucket.number} ${pBucket.name}`,
                detail: `${getSkillLabel(skill)} (${evalSym || "-"}) · ${ev.zone || ""}`,
                isPoint,
                isError: givesAwayPoint,
                note: ev.note || ""
            });
        } else if (ev.kind === "opponent") {
            if (ev.type === "error") {
                summary.team.opponentErrors += 1;
                summary.team.totalHomePoints += 1;
                summary.bySet[setNo].homePoints += 1;
                if (ev.before_serving === "home") summary.team.breakPoints += 1;
                else summary.team.sideOutPoints += 1;
            } else if (ev.type === "point") {
                summary.team.opponentPoints += 1;
                summary.team.totalAwayPoints += 1;
                summary.bySet[setNo].awayPoints += 1;
            }

            summary.recentTimeline.push({
                kind: "opponent",
                set: setNo,
                label: "Avversari",
                detail: ev.label || (ev.type === "error" ? "Errore avversari" : "Punto avversari"),
                isPoint: ev.type === "error",
                isError: ev.type === "point",
                note: ev.note || ""
            });
        } else if (ev.kind === "substitution" && ev.in && ev.out) {
            summary.recentTimeline.push({
                kind: "substitution",
                set: setNo,
                label: "Cambio",
                detail: `Entra #${ev.in.number} ${ev.in.name} per #${ev.out.number} ${ev.out.name} (${ev.zone || ""})`,
                isPoint: false,
                isError: false,
                note: ""
            });
        }

        if (ev.libero_swap && ev.libero_swap.libero && ev.libero_swap.replaced_player) {
            const sw = ev.libero_swap;
            const actionLabel = sw.direction === "in"
                ? `🛡️ Entra Libero #${sw.libero.number} per #${sw.replaced_player.number} (${sw.zone})`
                : `↩️ Esce Libero #${sw.libero.number}, rientra #${sw.replaced_player.number} (${sw.zone})`;
            summary.recentTimeline.push({
                kind: "libero_swap",
                set: setNo,
                label: "Rotazione Libero",
                detail: actionLabel,
                isPoint: false,
                isError: false,
                note: ""
            });
        }
    }

    return summary;
}

// ============================================================================
// RENDERING CAMPO, PANCHINA, AZIONI E DETTAGLI / RIEPILOGO
// ============================================================================
function renderCourt() {
    document.querySelectorAll(".zone").forEach(btn => {
        const z = btn.dataset.zone;
        const p = state.court && state.court[z];
        btn.classList.toggle("selected", z === selectedZone);
        if (p) {
            const libero = isLiberoPlayer(p);
            const invalidFrontRow = libero && FRONT_ROW_ZONES.has(z);
            btn.innerHTML = `
                <div class="zone-player">
                    <small>${z}${libero ? " · 🛡️ LIBERO" : ""}</small>
                    <span>#${p.number} ${p.name}</span>
                    <small style="opacity: 0.75;">${p.role || ""}</small>
                    ${invalidFrontRow ? `<small style="color: #dc2626; font-weight: 700;">⚠️ Libero in 1ª linea</small>` : ""}
                </div>
            `;
        } else {
            btn.innerHTML = `<div class="zone-player"><small>${z}</small><span>Vuota</span></div>`;
        }
    });
}

function renderBench() {
    const benchEl = document.querySelector("#bench");
    if (!benchEl) return;
    const bench = Array.isArray(state.bench) ? state.bench : [];
    if (!bench.length) {
        benchEl.innerHTML = `<small style="opacity: 0.75;">Nessun giocatore in panchina.</small>`;
        return;
    }

    const sortedBench = [...bench].sort((a, b) => Number(isLiberoPlayer(b)) - Number(isLiberoPlayer(a)));

    benchEl.innerHTML = sortedBench.map(p => {
        const libero = isLiberoPlayer(p);
        const cls = libero ? "libero-btn" : "";
        const prefix = libero ? "🛡️ " : "";
        return `
            <button type="button" class="${cls}" onclick="substitute(${Number(p.number)})">
                ${prefix}#${p.number} ${p.name} ${p.role ? `· <small>${p.role}</small>` : ""}
            </button>
        `;
    }).join("");
}

function renderPlayerCard() {
    const selectedTitle = document.querySelector("#selected");
    const bodyEl = document.querySelector("#playerCardBody");
    if (!selectedTitle || !bodyEl) return;

    const p = getSelectedPlayer();
    if (!p) {
        selectedTitle.textContent = "1. Tocca una zona in campo";
        bodyEl.innerHTML = `<small style="opacity: 0.8;">Seleziona un giocatore in campo per registrare un'azione o effettuare un cambio.</small>`;
        return;
    }

    const libero = isLiberoPlayer(p);
    if (libero && POINT_SKILLS.has(selectedSkill)) {
        selectedSkill = "Reception";
    }

    selectedTitle.textContent = `${selectedZone} · #${p.number} ${p.name}${libero ? " (Libero)" : ""}`;

    const availableSkills = libero ? ["Reception", "Dig"] : SKILLS_LIST;

   const skillButtonsHtml = availableSkills.map(sk => {
        const active = sk === selectedSkill ? "active" : "";
        const style = sk === selectedSkill ? "background: #001f5b; color: #ffcc00;" : "";
        return `<button type="button" class="${active}" style="${style} min-height: 38px; padding: 6px 10px; font-size: 0.8rem;" onclick="selectSkill('${sk}')">${getSkillLabel(sk)}</button>`;
    }).join("");

    const evalButtonsHtml = EVALUATIONS_LIST.map(ev => {
        let cls = "";
        if (ev === "#") cls = "point";
        else if (ev === "=") cls = "error";
        return `<button type="button" class="${cls}" onclick="sendAction('${selectedSkill}', '${ev}')">${ev}</button>`;
    }).join("");

  bodyEl.innerHTML = `
        <div style="margin-bottom: 8px;">
            <strong style="display: block; font-size: 0.82rem; margin-bottom: 6px;">Fondamentale:</strong>
            <div style="display: flex; flex-wrap: wrap; gap: 6px;">${skillButtonsHtml}</div>
        </div>
        <div class="player-actions-below-notes">
            <strong>Valutazione (${getSkillLabel(selectedSkill)}):</strong>
            <div id="actions" class="actions">${evalButtonsHtml}</div>
        </div>
    `;
}

function renderPlayerSetTrend(playerSummary) {
    const sets = Object.keys(playerSummary.bySet).map(Number).sort((a, b) => a - b);
    if (!sets.length) {
        return `<small style="opacity: 0.75;">Nessun dato per set ancora registrato.</small>`;
    }

    return `<div style="display: flex; flex-wrap: wrap; gap: 6px; margin-top: 6px;">
        ${sets.map(sNo => {
            const sData = playerSummary.bySet[sNo];
            const delta = sData.points - sData.errors;
            const sign = delta > 0 ? `+${delta}` : `${delta}`;
            return `<span style="background: rgba(148,163,184,0.16); padding: 4px 8px; border-radius: 6px; font-size: 0.78rem;">
                <b>S${sNo}</b>: ${sData.points} pt / ${sData.errors} err (${sign})
            </span>`;
        }).join("")}
    </div>`;
}

function renderPlayerSkillsBreakdown(playerSummary) {
    const activeSkills = Object.entries(playerSummary.bySkill).filter(([, v]) => v.total > 0);
    if (!activeSkills.length) return "";

return `<div style="margin-top: 8px; display: flex; flex-direction: column; gap: 4px;">
        ${activeSkills.map(([sk, v]) => `
            <div style="display: flex; justify-content: space-between; font-size: 0.78rem; background: rgba(148,163,184,0.1); padding: 4px 8px; border-radius: 6px;">
                <b>${getSkillLabel(sk)}</b>
                <span>#${v["#"]} · +${v["+"]} · !${v["!"]} · -${v["-"]} · =${v["="]} (Tot ${v.total})</span>
            </div>
        `).join("")}
    </div>`;renderScoreboardAndStatus
}

function renderPlayerNotesSection(p) {
    const currentNote = getPlayerNoteText(p.number);
    return `
        <div style="margin-top: 8px; border-top: 1px solid rgba(148,163,184,0.3); padding-top: 8px;">
            <strong>📝 Note Giocatore (#${p.number}):</strong>
            <div style="display: flex; gap: 6px; margin-top: 6px;">
                <input id="playerNoteInput" type="text" value="${currentNote.replace(/"/g, "&quot;")}" placeholder="Appunti su #${p.number}..." style="flex: 1; min-height: 36px; padding: 6px 8px; border-radius: 8px; border: 1px solid #cbd5e1; font-size: 0.84rem;">
                <button type="button" onclick="saveCurrentPlayerNote(${Number(p.number)})" style="min-height: 36px; padding: 6px 10px; font-size: 0.8rem;">Salva</button>
            </div>
        </div>
    `;
}

function saveCurrentPlayerNote(playerNumber) {
    const input = document.querySelector("#playerNoteInput");
    if (!input) return;
    setPlayerNoteText(playerNumber, input.value);
}

function renderPlayerDetails(p = getSelectedPlayer()) {
    const titleEl = document.querySelector("#playerDetailsTitle");
    const bodyEl = document.querySelector("#playerDetailsBody");
    if (!titleEl || !bodyEl) return;

    const summary = buildMatchSummary(state.events, state.set);
    const t = summary.team;

    const teamBlockHtml = `
        <div>
            <strong>🏟️ Riepilogo Squadra:</strong>
            <div class="player-summary-grid">
                <div class="player-stat-box"><span>Punti NOI</span><b>${t.totalHomePoints}</b></div>
                <div class="player-stat-box"><span>Punti AVV</span><b>${t.totalAwayPoints}</b></div>
                <div class="player-stat-box"><span>Errori</span><b>${t.directErrors}</b></div>
                <div class="player-stat-box"><span>Azioni</span><b>${t.actions}</b></div>
            </div>
            <div style="font-size: 0.78rem; opacity: 0.85; margin-bottom: 8px;">
                Diretti: <b>${t.pointsScored}</b> · Err.Avv: <b>${t.opponentErrors}</b> · Break: <b>${t.breakPoints}</b> · Side-out: <b>${t.sideOutPoints}</b>
            </div>
        </div>
    `;

    const recentTeamPoints = summary.recentPoints.slice(-5).reverse();
    const teamPointsHtml = `
        <div style="border-top: 1px solid rgba(148,163,184,0.3); padding-top: 8px;">
            <strong>🏆 Ultimi Punti Squadra:</strong>
            <div class="recent-points-list">
                ${recentTeamPoints.length ? recentTeamPoints.map(pt => `
                    <div class="recent-point-item">
                        <b>Set ${pt.set}</b> · <b>${pt.label}</b> · ${pt.skill}${pt.zone ? ` (${pt.zone})` : ""}${pt.note ? ` · <i>${pt.note}</i>` : ""}
                    </div>
                `).join("") : `<small style="opacity: 0.75;">Nessun punto ancora registrato.</small>`}
            </div>
        </div>
    `;

    if (!p) {
        const recentEvents = summary.recentTimeline.slice(-5).reverse();
        titleEl.textContent = "Statistiche, Ultimi Punti & Note";
        bodyEl.innerHTML = `
            ${teamBlockHtml}
            ${teamPointsHtml}
            <div style="border-top: 1px solid rgba(148,163,184,0.3); padding-top: 8px;">
                <strong>🕒 Ultimi Eventi:</strong>
                <div class="recent-points-list">
                    ${recentEvents.length ? recentEvents.map(ev => `
                        <div class="recent-point-item" style="border-left-color: ${ev.isPoint ? "#16a34a" : (ev.isError ? "#dc2626" : "#0284c7")};">
                            <b>S${ev.set}</b> · <b>${ev.label}</b> · ${ev.detail}${ev.note ? ` · <i>${ev.note}</i>` : ""}
                        </div>
                    `).join("") : `<small style="opacity: 0.75;">Nessun evento registrato.</small>`}
                </div>
            </div>
            <small style="opacity: 0.75;">Seleziona una zona in campo per dettagli, ultimi punti e note del giocatore.</small>
        `;
        return;
    }

    const pSum = summary.players[Number(p.number)] || {
        number: Number(p.number),
        name: p.name,
        actions: 0,
        points: 0,
        errors: 0,
        bySkill: {},
        bySet: {},
        recentPoints: []
    };

    const balance = pSum.points - pSum.errors;
    const balanceStr = balance > 0 ? `+${balance}` : `${balance}`;
    const pRecentPoints = pSum.recentPoints.slice(-5).reverse();

    titleEl.textContent = `#${p.number} ${p.name} · Dettagli & Note`;
    bodyEl.innerHTML = `
        ${teamBlockHtml}
        <div style="border-top: 1px solid rgba(148,163,184,0.3); padding-top: 8px;">
            <strong>📈 Statistiche #${p.number} ${p.name}:</strong>
            <div class="player-summary-grid">
                <div class="player-stat-box"><span>Punti</span><b>${pSum.points}</b></div>
                <div class="player-stat-box"><span>Errori</span><b>${pSum.errors}</b></div>
                <div class="player-stat-box"><span>Saldo</span><b>${balanceStr}</b></div>
                <div class="player-stat-box"><span>Azioni</span><b>${pSum.actions}</b></div>
            </div>
            ${renderPlayerSetTrend(pSum)}
            ${renderPlayerSkillsBreakdown(pSum)}
        </div>
        <div style="border-top: 1px solid rgba(148,163,184,0.3); padding-top: 8px; margin-top: 8px;">
            <strong>🏐 Ultimi Punti #${p.number}:</strong>
            <div class="recent-points-list">
                ${pRecentPoints.length ? pRecentPoints.map(pt => `
                    <div class="recent-point-item">
                        <b>Set ${pt.set}</b> · ${pt.skill}${pt.zone ? ` (${pt.zone})` : ""}${pt.note ? ` · <i>${pt.note}</i>` : ""}
                    </div>
                `).join("") : `<small style="opacity: 0.75;">Nessun punto registrato per questo giocatore.</small>`}
            </div>
        </div>
        ${renderPlayerNotesSection(p)}
    `;
}

function renderScoreboardAndStatus() {
    const homeEl = document.querySelector("#home");
    const awayEl = document.querySelector("#away");
    const setEl = document.querySelector("#set");
    const setScoresEl = document.querySelector("#setScores");
    const servingBadge = document.querySelector("#servingBadge");
    const statusEl = document.querySelector("#status");

    if (homeEl) homeEl.textContent = state.home ?? 0;
    if (awayEl) awayEl.textContent = state.away ?? 0;
    if (setEl) setEl.textContent = `SET ${state.set ?? 1}`;

    if (setScoresEl) {
        const scores = Array.isArray(state.set_scores) ? state.set_scores : [];
        setScoresEl.textContent = scores.length
            ? `(${scores.map(s => `${s[0]}-${s[1]}`).join(", ")})`
            : "";
    }

    if (servingBadge) {
        const isHome = state.serving === "home";
        servingBadge.className = `serving-badge ${isHome ? "home" : "away"}`;
        servingBadge.textContent = isHome ? "🏐 Battuta: NOI" : "🏐 Battuta: AVVERSARI";
    }

    if (statusEl) {
        if (state.lineup_required) {
            statusEl.textContent = `Formazione richiesta per il SET ${state.set ?? 1}`;
        }else if (selectedZone && state.court && state.court[selectedZone]) {
            const pl = state.court[selectedZone];
            statusEl.textContent = `Zona ${selectedZone} selezionata: #${pl.number} ${pl.name} · Fondamentale: ${getSkillLabel(selectedSkill)}`;
        } else {
            statusEl.textContent = "Seleziona prima una zona in campo";
        }
    }
}

async function rotateBack() {
    const applyLiberoSwap = await resolveRotationLiberoConfirmation("/api/rotate-back", {});
    const updated = await postJson("/api/rotate-back", {
        preview_only: false,
        apply_libero_swap: applyLiberoSwap
    });
    if (updated) {
        state = { ...updated, mode: "full" };
        renderAll();
    }
}


let matchSessionReady = false;

function showStartMatchModal(show = true) {
  const modal = document.querySelector('#startMatchModal');
  if (!modal) return;
  modal.classList.toggle('hidden', !show);
}

function chooseNewMatch() {
  matchSessionReady = true;
  showStartMatchModal(false);
  if (typeof openLineupPanel === 'function') {
    openLineupPanel();
  }
  status('Nuova partita: imposta la formazione iniziale e chi batte per primo.');
}

function status(message) {
  const statusEl = document.querySelector("#status");
  if (statusEl) statusEl.textContent = message;
}

function triggerLoadOvsFromStart() {
  const input = document.querySelector('#startOvsFileInput');
  if (input) input.click();
}

async function handleStartOvsFile(event) {
  const input = event.target;
  const file = input.files && input.files[0];
  if (!file) return;

  try {
    const text = await file.text();
    const payload = JSON.parse(text);
    const params = new URLSearchParams(window.location.search);
    const teamSlug = params.get('team');
    const url = teamSlug ? `/api/load-match?team=${encodeURIComponent(teamSlug)}` : '/api/load-match';

    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });

    const data = await res.json();
    if (!res.ok) {
      status(data.error || 'Errore durante il caricamento del file OVS.');
      input.value = '';
      return;
    }

    if (payload.player_notes && typeof payload.player_notes === "object") {
      playerNotes = { ...playerNotes, ...payload.player_notes };
      savePlayerNotesToStorage();
    }
    state = data;
    matchSessionReady = true;
    showStartMatchModal(false);
    const lineupPanel = document.querySelector('#lineupPanel');
    if (lineupPanel) lineupPanel.classList.add('hidden');
    render();
    status(`📂 File "${file.name}" recuperato! Puoi riprendere la partita.`);
  } catch (err) {
    console.error(err);
    status('Errore: il file selezionato non è un OVS/JSON valido.');
  } finally {
    input.value = '';
  }
}

fetch('/api/state')
  .then(r => r.json())
  .then(j => {
    state = j;
    render();
    showStartMatchModal(!matchSessionReady);
  });

function renderLineupPanel() {
    const panel = document.querySelector("#lineupPanel");
    if (!panel) return;
    panel.classList.toggle("hidden", !state.lineup_required);
    if (!state.lineup_required) return;

    const titleEl = document.querySelector("#lineupTitle");
    if (titleEl) titleEl.textContent = `Formazione iniziale · SET ${state.set ?? 1}`;

    const allPlayers = [
        ...Object.values(state.court || {}),
        ...(Array.isArray(state.bench) ? state.bench : [])
    ];
    const uniqueByNum = new Map();
    allPlayers.forEach(p => {
        if (p && p.number !== undefined) uniqueByNum.set(Number(p.number), p);
    });
    const rosterList = Array.from(uniqueByNum.values());

    if (!Object.keys(lineupDraft).length) {
        ZONES_LIST.forEach(z => {
            if (state.court && state.court[z]) lineupDraft[z] = Number(state.court[z].number);
        });
    }

    const usedNumbers = new Set(Object.values(lineupDraft).filter(Boolean).map(Number));

    document.querySelectorAll("[data-drop-zone]").forEach(zoneEl => {
        const z = zoneEl.dataset.dropZone;
        const slotEl = zoneEl.querySelector(".lineup-slot");
        const num = lineupDraft[z];
        const player = num ? uniqueByNum.get(Number(num)) : null;

        zoneEl.ondragover = (e) => {
            e.preventDefault();
            zoneEl.classList.add("drag-over");
        };
        zoneEl.ondragleave = () => zoneEl.classList.remove("drag-over");
        zoneEl.ondrop = (e) => {
            e.preventDefault();
            zoneEl.classList.remove("drag-over");
            const droppedNum = Number(e.dataTransfer.getData("text/plain") || lineupSelectedRosterNumber);
            if (droppedNum) {
                lineupDraft[z] = droppedNum;
                lineupSelectedRosterNumber = null;
                renderLineupPanel();
            }
        };
        zoneEl.onclick = () => {
            if (lineupSelectedRosterNumber) {
                lineupDraft[z] = Number(lineupSelectedRosterNumber);
                lineupSelectedRosterNumber = null;
                renderLineupPanel();
            } else if (lineupDraft[z]) {
                delete lineupDraft[z];
                renderLineupPanel();
            }
        };

        if (!slotEl) return;
        if (player) {
            slotEl.innerHTML = `<div class="lineup-player"><b>#${player.number} ${player.name}</b><small>${player.role || ""}</small></div>`;
        } else {
            slotEl.innerHTML = `<div class="empty-slot">Tocca o trascina</div>`;
        }
    });

    const rosterEl = document.querySelector("#lineupRoster");
    if (rosterEl) {
        rosterEl.innerHTML = rosterList.map(p => {
            const num = Number(p.number);
            const inCourt = usedNumbers.has(num);
            const isPicked = Number(lineupSelectedRosterNumber) === num;
            return `
                <div class="lineup-player ${isPicked ? "picked" : ""}"
                     draggable="true"
                     style="${inCourt ? "opacity: 0.45;" : ""}"
                     ondragstart="event.dataTransfer.setData('text/plain', '${num}')"
                     onclick="lineupSelectedRosterNumber = ${num}; renderLineupPanel();">
                    <b>#${p.number} ${p.name}</b>
                    <small>${p.role || ""} ${inCourt ? "· In campo" : ""}</small>
                </div>
            `;
        }).join("");
    }

    document.querySelectorAll(".serve-selector button[data-serving]").forEach(btn => {
        btn.classList.toggle("active-serving", btn.dataset.serving === lineupInitialServing);
    });
}

function renderAll() {
    renderScoreboardAndStatus();
    renderCourt();
    renderBench();
    renderPlayerCard();
    renderPlayerDetails(getSelectedPlayer());
    renderLineupPanel();
}

// ============================================================================
// INTERAZIONI UTENTE & CHIAMATE API
// ============================================================================
function selectZone(zone) {
    selectedZone = zone;
    renderAll();
}

function selectSkill(skill) {
    selectedSkill = skill;
    renderPlayerCard();
    renderScoreboardAndStatus();
}

async function postJson(url, payload = {}) {
    const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
    });
    let data = {};
    try {
        data = await res.json();
    } catch (e) {
        data = { error: `Errore di risposta dal server (HTTP ${res.status})` };
    }
    if (!res.ok) {
        alert(data.error || "Errore durante l'operazione");
        return null;
    }
    return data;
}

async function resolveRotationLiberoConfirmation(url, basePayload) {
    let applyLiberoSwap = true;
    try {
        const previewRes = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ...basePayload, preview_only: true })
        });
        if (previewRes.ok) {
            const preview = await previewRes.json();
            if (preview && preview.needs_confirmation && preview.swap_plan && preview.swap_plan.message) {
                applyLiberoSwap = window.confirm(preview.swap_plan.message);
            }
        }
    } catch (e) {
        applyLiberoSwap = true;
    }
    return applyLiberoSwap;
}

async function sendAction(skill, evaluation) {
    if (!selectedZone) {
        alert("Seleziona prima una zona in campo.");
        return;
    }
    const noteInput = document.querySelector("#eventNoteInput");
    const noteText = noteInput ? noteInput.value.trim() : "";
    const payload = {
        zone: selectedZone,
        mode: "full",
        skill,
        evaluation,
        note: noteText
    };

    const shouldCheckSwap = (evaluation === "#" && POINT_SKILLS.has(skill) && state.serving === "away");
    const applyLiberoSwap = shouldCheckSwap
        ? await resolveRotationLiberoConfirmation("/api/action", payload)
        : true;

    const updated = await postJson("/api/action", {
        ...payload,
        preview_only: false,
        apply_libero_swap: applyLiberoSwap
    });

    if (updated) {
        if (noteInput && noteText) noteInput.value = "";
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function opponent(type) {
    const noteInput = document.querySelector("#eventNoteInput");
    const noteText = noteInput ? noteInput.value.trim() : "";
    const payload = { type, note: noteText };

    const shouldCheckSwap = (type === "error" && state.serving === "away");
    const applyLiberoSwap = shouldCheckSwap
        ? await resolveRotationLiberoConfirmation("/api/opponent", payload)
        : true;

    const updated = await postJson("/api/opponent", {
        ...payload,
        preview_only: false,
        apply_libero_swap: applyLiberoSwap
    });

    if (updated) {
        if (noteInput && noteText) noteInput.value = "";
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function rotate() {
    const applyLiberoSwap = await resolveRotationLiberoConfirmation("/api/rotate", {});
    const updated = await postJson("/api/rotate", {
        preview_only: false,
        apply_libero_swap: applyLiberoSwap
    });
    if (updated) {
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function substitute(benchNumber) {
    if (!selectedZone) {
        alert("Seleziona prima una zona in campo da sostituire.");
        return;
    }
    const updated = await postJson("/api/substitution", {
        zone: selectedZone,
        bench_number: Number(benchNumber)
    });
    if (updated) {
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function undo() {
    const updated = await postJson("/api/undo", {});
    if (updated) {
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function closeSet() {
    const updated = await postJson("/api/close-set", {});
    if (updated) {
        lineupDraft = {};
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

async function closeMatch() {
    await saveGame();
    const updated = await postJson("/api/reset", {});
    if (updated) {
        selectedZone = null;
        lineupDraft = {};
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

function selectInitialServing(who) {
    lineupInitialServing = who;
    renderLineupPanel();
}

function rotateLineup(direction) {
    const chain = ["Z1", "Z6", "Z5", "Z4", "Z3", "Z2"];
    const snapshot = { ...lineupDraft };
    chain.forEach((z, idx) => {
        const srcZone = direction === "left"
            ? chain[(idx + 1) % 6]
            : chain[(idx + 5) % 6];
        if (snapshot[srcZone]) lineupDraft[z] = snapshot[srcZone];
        else delete lineupDraft[z];
    });
    renderLineupPanel();
}

function clearLineup() {
    lineupDraft = {};
    lineupSelectedRosterNumber = null;
    renderLineupPanel();
}

async function confirmLineup() {
    const updated = await postJson("/api/set-lineup", {
        lineup: lineupDraft,
        serving: lineupInitialServing
    });
    if (updated) {
        lineupDraft = {};
        lineupSelectedRosterNumber = null;
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

// ============================================================================
// NUOVA PARTITA & IMPORT/EXPORT FILE
// ============================================================================
function openNewMatchPanel() {
    const panel = document.querySelector("#newMatchPanel");
    if (!panel) return;
    newMatchRosterDraft = [
        ...Object.values(state.court || {}),
        ...(Array.isArray(state.bench) ? state.bench : [])
    ].map(p => ({
        number: Number(p.number),
        name: p.name || "",
        role: p.role || ""
    }));
    if (!newMatchRosterDraft.length) {
        newMatchRosterDraft = Array.from({ length: 6 }, (_, i) => ({ number: i + 1, name: "", role: "" }));
    }
    renderNewMatchRows();
    panel.classList.remove("hidden");
}

function cancelNewMatch() {
    const panel = document.querySelector("#newMatchPanel");
    if (panel) panel.classList.add("hidden");
}

function addRosterRow() {
    newMatchRosterDraft.push({ number: "", name: "", role: "" });
    renderNewMatchRows();
}

function renderNewMatchRows() {
    const container = document.querySelector("#newRosterRows");
    if (!container) return;
    container.innerHTML = newMatchRosterDraft.map((row, idx) => `
        <div class="new-roster-row" style="display: grid; grid-template-columns: 80px 1fr 140px auto; gap: 8px; margin-bottom: 8px;">
            <input type="number" value="${row.number}" placeholder="#" onchange="newMatchRosterDraft[${idx}].number = this.value">
            <input type="text" value="${(row.name || "").replace(/"/g, "&quot;")}" placeholder="Nome Giocatore" onchange="newMatchRosterDraft[${idx}].name = this.value">
            <input type="text" value="${(row.role || "").replace(/"/g, "&quot;")}" placeholder="Ruolo" onchange="newMatchRosterDraft[${idx}].role = this.value">
            <button type="button" class="danger" onclick="newMatchRosterDraft.splice(${idx}, 1); renderNewMatchRows();">✕</button>
        </div>
    `).join("");
}

async function createNewMatch() {
    const nameInput = document.querySelector("#newTeamName");
    const teamName = nameInput && nameInput.value.trim() ? nameInput.value.trim() : "Mia Squadra";
    const updated = await postJson("/api/new-match", {
        team_name: teamName,
        players: newMatchRosterDraft
    });
    if (updated) {
        cancelNewMatch();
        selectedZone = null;
        lineupDraft = {};
        state = { ...updated, mode: "full" };
        renderAll();
    }
}

function downloadJsonFile(filename, payload) {
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
}

async function saveGame() {
    const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");
    downloadJsonFile(`volley-scout-${stamp}.json`, { ...state, player_notes: playerNotes });
}

async function saveOvs() {
    const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");
    downloadJsonFile(`volley-scout-${stamp}.ovs.json`, {
        file_format: "volley-scout-ovs",
        match: {
            current_set: state.set,
            current_score: { home: state.home, visiting: state.away },
            set_scores: state.set_scores
        },
        current_state: {
            court: state.court,
            bench: state.bench
        },
        plays: state.events,
        player_notes: playerNotes
    });
}

async function loadGameFile(event) {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    try {
        const text = await file.text();
        const data = JSON.parse(text);
        if (data.player_notes && typeof data.player_notes === "object") {
            playerNotes = { ...playerNotes, ...data.player_notes };
            savePlayerNotesToStorage();
        }
        if (data.file_format === "volley-scout-ovs") {
            const m = data.match || {};
            const cs = data.current_state || {};
            state = {
                set: m.current_set || 1,
                home: (m.current_score && m.current_score.home) || 0,
                away: (m.current_score && m.current_score.visiting) || 0,
                events: Array.isArray(data.plays) ? data.plays : [],
                set_scores: Array.isArray(m.set_scores) ? m.set_scores : [],
                court: cs.court || {},
                bench: cs.bench || [],
                lineup_required: false,
                serving: "home",
                mode: "full"
            };
        } else {
            state = { ...data, mode: "full" };
        }
        renderAll();
    } catch (err) {
        alert("Impossibile leggere il file selezionato.");
    } finally {
        event.target.value = "";
    }
}

// ============================================================================
// INIZIALIZZAZIONE
// ============================================================================
document.addEventListener("DOMContentLoaded", async () => {
    document.querySelectorAll(".court .zone[data-zone]").forEach(btn => {
        btn.addEventListener("click", () => selectZone(btn.dataset.zone));
    });

    try {
        const res = await fetch("/api/state");
        if (res.ok) {
            const serverState = await res.json();
            state = { ...state, ...serverState, mode: "full" };
        }
    } catch (e) {}

    renderAll();
});