/**
 * Client-side controller for the AAA Mind-Palace Griductive Solver UI.
 * Renders only `PublicState` returned by the server and never holds secrets.
 */
(function (global) {
  "use strict";

  const AUTO_SOLVE_DELAY_MS = 520;

  const INTRO_LINES = [
    '"When you have eliminated the impossible, whatever remains must be logically entailed."',
    '"Every witness on this board speaks the truth — yet guessing is strictly forbidden."',
    '"Raise the lens, trace the red threads, and prove every verdict beyond a shadow of doubt."',
  ];

  const ui = {
    atmosphereCanvas: document.getElementById("atmosphere-canvas"),
    bgmAudio: document.getElementById("bgm-audio"),

    // Cinematic Sherlock Intro Scene
    introScene: document.getElementById("intro-scene"),
    introParallaxStage: document.getElementById("intro-parallax-stage"),
    introCaption: document.getElementById("intro-caption"),
    introDots: Array.from(document.querySelectorAll("#intro-dots .intro-dot")),
    btnIntroSound: document.getElementById("btn-intro-sound"),
    introSoundIcon: document.getElementById("intro-sound-icon"),
    introSoundLabel: document.getElementById("intro-sound-label"),
    btnSkipIntro: document.getElementById("btn-skip-intro"),
    btnEnterHub: document.getElementById("btn-enter-hub"),
    btnReplayIntro: document.getElementById("btn-replay-intro"),

    // Case Hub & Archive
    openingScreen: document.getElementById("opening-screen"),
    btnHubSound: document.getElementById("btn-hub-sound"),
    hubSoundIcon: document.getElementById("hub-sound-icon"),
    hubSoundLabel: document.getElementById("hub-sound-label"),
    openingCaseName: document.getElementById("opening-case-name"),
    openingCaseBadge: document.getElementById("opening-case-badge"),
    openingCaseStatus: document.getElementById("opening-case-status"),
    btnStartGame: document.getElementById("btn-start-game"),
    btnStartLabel: document.getElementById("btn-start-label"),
    caseVaultGrid: document.getElementById("case-vault-grid"),
    vaultTabs: Array.from(document.querySelectorAll(".vault-tab")),
    btnOpenManual: document.getElementById("btn-open-manual"),

    // HUD & Controls
    btnHome: document.getElementById("btn-home"),
    btnSound: document.getElementById("btn-sound"),
    hudSoundIcon: document.getElementById("hud-sound-icon"),
    btnDockCases: document.getElementById("btn-dock-cases"),
    puzzleSelect: document.getElementById("puzzle-select"),
    puzzleUpload: document.getElementById("puzzle-upload"),
    btnLoad: document.getElementById("btn-load"),
    btnRestart: document.getElementById("btn-restart"),
    btnHint: document.getElementById("btn-hint"),
    btnStep: document.getElementById("btn-step"),
    btnAutoSolve: document.getElementById("btn-autosolve"),
    btnAutoSolveLabel: document.getElementById("btn-autosolve-label"),
    btnNotebook: document.getElementById("btn-notebook"),
    notebookBadge: document.getElementById("notebook-badge"),
    btnClearHighlight: document.getElementById("btn-clear-highlight"),

    // Progress & Briefing
    metaPuzzleName: document.getElementById("meta-puzzle-name"),
    metaGridSize: document.getElementById("meta-grid-size"),
    metaProgress: document.getElementById("meta-progress"),
    pillProgress: document.getElementById("pill-progress"),
    progressFill: document.getElementById("progress-fill"),
    feedbackBanner: document.getElementById("feedback-banner"),
    activeLensBar: document.getElementById("active-lens-bar"),
    activeLensText: document.getElementById("active-lens-text"),
    btnClearLens: document.getElementById("btn-clear-lens"),

    // Board, Red Yarn SVG & Notebook Drawer
    boardStage: document.getElementById("board-stage"),
    boardThreads: document.getElementById("board-threads"),
    colHeaders: document.getElementById("col-headers"),
    rowHeaders: document.getElementById("row-headers"),
    boardGrid: document.getElementById("board-grid"),
    notebookDrawer: document.getElementById("notebook-drawer"),
    notebookBackdrop: document.getElementById("notebook-backdrop"),
    btnCloseNotebook: document.getElementById("btn-close-notebook"),
    inspectorBody: document.getElementById("inspector-body"),
    traceList: document.getElementById("trace-list"),

    // Interrogation Verdict Modal
    verdictModal: document.getElementById("verdict-modal"),
    modalBackdrop: document.getElementById("modal-backdrop"),
    modalAvatar: document.getElementById("modal-avatar"),
    modalCell: document.getElementById("modal-cell"),
    modalTitle: document.getElementById("modal-title"),
    modalOccupation: document.getElementById("modal-occupation"),
    modalBtnInnocent: document.getElementById("modal-btn-innocent"),
    modalBtnCriminal: document.getElementById("modal-btn-criminal"),
    modalBtnCancel: document.getElementById("modal-btn-cancel"),
    modalBtnClose: document.getElementById("modal-btn-close"),

    // Case Closed Victory Modal
    victoryModal: document.getElementById("victory-modal"),
    victoryBackdrop: document.getElementById("victory-backdrop"),
    victoryCaseName: document.getElementById("victory-case-name"),
    victoryGridSize: document.getElementById("victory-grid-size"),
    victorySteps: document.getElementById("victory-steps"),
    btnVictoryInspect: document.getElementById("btn-victory-inspect"),
    btnVictoryReplay: document.getElementById("btn-victory-replay"),
    btnVictoryNext: document.getElementById("btn-victory-next"),

    // Detective Field Manual Modal
    manualModal: document.getElementById("manual-modal"),
    manualBackdrop: document.getElementById("manual-backdrop"),
    btnCloseManual: document.getElementById("btn-close-manual"),
    btnManualGotIt: document.getElementById("btn-manual-gotit"),
  };

  const fx = global.GriductiveFX;
  const atmosphere = fx ? fx.createAtmosphereController(ui.atmosphereCanvas) : { start() {}, stop() {} };

  const stateStore = {
    catalog: [],
    vaultFilter: "all",
    hasEnteredGame: false,
    puzzleId: null,
    puzzleName: "",
    publicState: null,
    selectedClueCell: null,
    modalTargetCell: null,
    hintInfo: null,
    justRevealedCell: null,
    shakeCell: null,
    autoSolving: false,
    autoTimer: null,
    autoRunId: 0,
    busy: false,
    introTimer: null,
    introLineIdx: 0,
    stepCounter: 0,
  };

  /**
   * Runs one server action at a time so overlapping clicks, Auto Solve ticks,
   * or file uploads never interleave out of order.
   */
  async function exclusive(task, { quiet = false } = {}) {
    if (stateStore.busy) {
      if (!quiet) {
        setFeedback("Please wait for the current action to finish.", "warn");
      }
      return undefined;
    }
    stateStore.busy = true;
    const lockableControls = [
      ui.btnLoad,
      ui.btnRestart,
      ui.btnHint,
      ui.btnStep,
      ui.puzzleUpload,
      ui.btnVictoryReplay,
      ui.btnVictoryNext,
    ];
    for (const control of lockableControls) {
      if (control) {
        control.disabled = true;
      }
    }
    try {
      return await task();
    } finally {
      stateStore.busy = false;
      for (const control of lockableControls) {
        if (control) {
          control.disabled = false;
        }
      }
    }
  }

  /** Feedback when no verdict can be proved: solved, stuck (all UNKNOWN) or inconsistent. */
  function showNoMove(data) {
    const tone =
      data.status === "SOLVED"
        ? "accepted"
        : data.status === "INCONSISTENT"
          ? "error"
          : "warn";
    setFeedback(data.reason || "No forced move found.", tone);
  }

  async function apiJson(url, options = {}) {
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  }

  function syncSoundUi() {
    if (!fx) {
      return;
    }
    const on = fx.sfx.isEnabled();
    const symbol = on ? "ui-sound-on" : "ui-sound-off";
    const href = `${global.GriductivePortraits.SPRITE_URL}#${symbol}`;
    ui.introSoundIcon.setAttribute("href", href);
    ui.hubSoundIcon.setAttribute("href", href);
    ui.hudSoundIcon.setAttribute("href", href);
    ui.introSoundLabel.textContent = on ? "AUDIO ON" : "MUTED";
    ui.hubSoundLabel.textContent = on ? "Audio On" : "Muted";
  }

  function rankForSize(size) {
    if (size <= 3) {
      return "Rookie ★☆☆";
    }
    if (size === 4) {
      return "Detective ★★☆";
    }
    return "Inspector ★★★";
  }

  function updateStageWidth(size) {
    const widthMap = { 3: "760px", 4: "900px", 5: "1060px" };
    document.documentElement.style.setProperty("--stage-max-width", widthMap[size] || "900px");
  }

  function stopIntroSequence() {
    if (stateStore.introTimer !== null) {
      clearInterval(stateStore.introTimer);
      stateStore.introTimer = null;
    }
  }

  function updateIntroDots(activeIdx) {
    ui.introDots.forEach((dot, idx) => {
      dot.classList.toggle("intro-dot--active", idx === activeIdx);
    });
  }

  function startIntroSequence() {
    stopIntroSequence();
    stateStore.introLineIdx = 0;
    ui.introCaption.textContent = INTRO_LINES[0];
    updateIntroDots(0);
    atmosphere.start();

    stateStore.introTimer = setInterval(() => {
      stateStore.introLineIdx = (stateStore.introLineIdx + 1) % INTRO_LINES.length;
      ui.introCaption.style.opacity = "0";
      setTimeout(() => {
        ui.introCaption.textContent = INTRO_LINES[stateStore.introLineIdx];
        updateIntroDots(stateStore.introLineIdx);
        ui.introCaption.style.opacity = "1";
      }, 200);
    }, 3200);
  }

  function switchScreen(screen) {
    if (fx) {
      fx.sfx.click();
    }
    if (screen === "intro") {
      stopAutoSolve();
      closeNotebook();
      document.body.dataset.screen = "intro";
      startIntroSequence();
      return;
    }
    stopIntroSequence();
    atmosphere.start();
    if (screen === "opening") {
      stopAutoSolve();
      closeNotebook();
      document.body.dataset.screen = "opening";
      renderOpeningSummary();
      renderCaseVault();
    } else {
      stateStore.hasEnteredGame = true;
      document.body.dataset.screen = "game";
      requestAnimationFrame(drawActiveYarnThreads);
    }
  }

  function setFeedback(message, tone = "neutral") {
    ui.feedbackBanner.textContent = message;
    ui.feedbackBanner.className = "feedback-banner";
    if (tone === "accepted") {
      ui.feedbackBanner.classList.add("feedback-banner--accepted");
    } else if (tone === "warn") {
      ui.feedbackBanner.classList.add("feedback-banner--warn");
    } else if (tone === "error") {
      ui.feedbackBanner.classList.add("feedback-banner--error");
    }
  }

  function updateNotebookBadge() {
    if (stateStore.stepCounter > 0) {
      ui.notebookBadge.textContent = String(stateStore.stepCounter);
      ui.notebookBadge.hidden = false;
    } else {
      ui.notebookBadge.hidden = true;
    }
  }

  function appendTrace(title, detail, variant = "neutral") {
    const item = document.createElement("li");
    item.className = `trace-item trace-item--${variant}`;

    const meta = document.createElement("div");
    meta.className = "trace-item__meta";
    const stepSpan = document.createElement("span");
    stepSpan.textContent = `#${++stateStore.stepCounter}`;
    const titleSpan = document.createElement("span");
    titleSpan.textContent = title;
    meta.append(stepSpan, titleSpan);

    const body = document.createElement("div");
    body.textContent = detail;

    item.append(meta, body);
    ui.traceList.prepend(item);
    updateNotebookBadge();
  }

  function resetTrace() {
    stateStore.stepCounter = 0;
    ui.traceList.innerHTML = "";
    updateNotebookBadge();
  }

  function stopAutoSolve() {
    stateStore.autoSolving = false;
    stateStore.autoRunId += 1;
    if (stateStore.autoTimer !== null) {
      clearTimeout(stateStore.autoTimer);
      stateStore.autoTimer = null;
    }
    ui.btnAutoSolveLabel.textContent = "Auto Solve";
    ui.btnAutoSolve.classList.remove("dock-btn--danger");
    ui.btnAutoSolve.classList.add("dock-btn--accent");
  }

  function buildCharMap(publicState) {
    const map = new Map();
    for (const ch of publicState.characters) {
      map.set(ch.cell, ch);
    }
    return map;
  }

  function renderOpeningSummary() {
    const ps = stateStore.publicState;
    if (!ps) {
      return;
    }
    const total = ps.characters.length;
    const revealed = ps.characters.filter((c) => c.status !== null).length;

    ui.openingCaseName.textContent = stateStore.puzzleName || "Case File";
    ui.openingCaseBadge.textContent = `${rankForSize(ps.size)} • ${ps.size}×${ps.size}`;

    if (ps.solved) {
      ui.openingCaseStatus.textContent = `Case Closed (${revealed}/${total} suspects resolved).`;
      ui.btnStartLabel.textContent = "Review Solved Case";
    } else if (stateStore.hasEnteredGame) {
      ui.openingCaseStatus.textContent = `Investigation active — ${revealed}/${total} suspects cleared.`;
      ui.btnStartLabel.textContent = "Resume Investigation";
    } else {
      ui.openingCaseStatus.textContent = `${revealed}/${total} initial leads open • Zero guessing allowed.`;
      ui.btnStartLabel.textContent = "Investigate Case";
    }
  }

  function renderCaseVault() {
    ui.caseVaultGrid.innerHTML = "";
    const filtered = stateStore.catalog.filter((item) => {
      if (stateStore.vaultFilter === "all") {
        return true;
      }
      return String(item.size) === stateStore.vaultFilter;
    });

    filtered.forEach((item, idx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "dossier-item";
      if (item.id === stateStore.puzzleId) {
        btn.classList.add("dossier-item--active");
      }

      const top = document.createElement("div");
      top.className = "dossier-item__top";
      const codeSpan = document.createElement("span");
      codeSpan.textContent = item.source === "fixtures" ? "SAMPLE FILE" : `CASE #${String(idx + 1).padStart(2, "0")}`;
      const sizeSpan = document.createElement("span");
      sizeSpan.textContent = `${item.size}×${item.size}`;
      top.append(codeSpan, sizeSpan);

      const name = document.createElement("div");
      name.className = "dossier-item__name";
      name.textContent = item.name;

      const bottom = document.createElement("div");
      bottom.className = "dossier-item__bottom";
      const sub = document.createElement("span");
      sub.textContent = rankForSize(item.size);
      const action = document.createElement("span");
      action.className = "dossier-item__play";
      action.textContent = item.id === stateStore.puzzleId ? "Open →" : "Select";
      bottom.append(sub, action);

      btn.append(top, name, bottom);
      btn.addEventListener("click", () => {
        if (item.id === stateStore.puzzleId) {
          switchScreen("game");
          return;
        }
        if (fx) {
          fx.sfx.cardSelect();
        }
        ui.puzzleSelect.value = item.id;
        exclusive(() => loadPuzzleById(item.id, { enterGame: false }));
      });

      ui.caseVaultGrid.appendChild(btn);
    });
  }

  function renderHeaders(size) {
    ui.colHeaders.innerHTML = "";
    ui.rowHeaders.innerHTML = "";
    document.documentElement.style.setProperty("--grid-size", String(size));
    updateStageWidth(size);

    for (let c = 0; c < size; c++) {
      const el = document.createElement("div");
      el.className = "coord-label";
      el.textContent = String.fromCharCode(65 + c);
      ui.colHeaders.appendChild(el);
    }
    for (let r = 1; r <= size; r++) {
      const el = document.createElement("div");
      el.className = "coord-label";
      el.textContent = String(r);
      ui.rowHeaders.appendChild(el);
    }
  }

  function drawActiveYarnThreads() {
    if (!fx || document.body.dataset.screen !== "game" || !stateStore.publicState) {
      if (ui.boardThreads) {
        ui.boardThreads.innerHTML = "";
      }
      return;
    }

    const ps = stateStore.publicState;
    const hint = stateStore.hintInfo;
    const selected = stateStore.selectedClueCell;

    if (hint && hint.found) {
      const support = hint.supporting_clues && hint.supporting_clues[0];
      if (support) {
        fx.renderBoardThreads({
          svgEl: ui.boardThreads,
          stageEl: ui.boardStage,
          gridEl: ui.boardGrid,
          sourceCell: support,
          targetCells: [hint.cell, ...(hint.supporting_clues.slice(1) || [])],
          mode: "hint",
        });
        return;
      }
    }

    if (selected && ps.referenced && ps.referenced[selected]) {
      fx.renderBoardThreads({
        svgEl: ui.boardThreads,
        stageEl: ui.boardStage,
        gridEl: ui.boardGrid,
        sourceCell: selected,
        targetCells: ps.referenced[selected],
        mode: "clue",
      });
      return;
    }

    ui.boardThreads.innerHTML = "";
  }

  function renderInspectorAndLens(charMap) {
    const publicState = stateStore.publicState;
    const selected = stateStore.selectedClueCell;
    const hint = stateStore.hintInfo;

    const hasHighlight = Boolean(selected || (hint && hint.found));
    ui.btnClearHighlight.hidden = !hasHighlight;
    ui.activeLensBar.hidden = !hasHighlight;
    ui.inspectorBody.innerHTML = "";
    ui.activeLensText.textContent = "";

    const lensParts = [];

    if (hint && hint.found) {
      const targetName = global.GriductiveClues.labelForCell(hint.cell, charMap);
      const clues = (hint.supporting_clues || []).join(", ") || "revealed cards";
      lensParts.push(`Mind Palace Hint: ${targetName} → ${hint.status} (via ${clues})`);

      const hintBox = document.createElement("div");
      const p = document.createElement("p");
      p.style.margin = "0 0 8px 0";
      p.textContent = `Hint: ${targetName} is provably ${hint.status}.`;
      const sub = document.createElement("p");
      sub.className = "inspector-empty";
      sub.textContent = `Supporting clues: ${clues}`;
      hintBox.append(p, sub);
      ui.inspectorBody.appendChild(hintBox);
    }

    if (selected) {
      const ch = charMap.get(selected);
      if (ch && ch.clue) {
        const statement = global.GriductiveClues.renderClue(ch.clue, charMap);
        const refs = (publicState.referenced && publicState.referenced[selected]) || [];
        lensParts.push(`${ch.name} (${ch.cell}): "${statement}" [${refs.join(", ") || "—"}]`);

        const title = document.createElement("p");
        title.style.margin = hint ? "10px 0 4px 0" : "0 0 4px 0";
        title.style.fontWeight = "700";
        title.textContent = `${ch.name} (${ch.cell}) — ${ch.status}`;

        const text = document.createElement("p");
        text.style.margin = "0";
        text.textContent = statement;

        const tags = document.createElement("div");
        tags.className = "inspector-tags";
        for (const refCell of refs) {
          const chip = document.createElement("span");
          chip.className = "cell-chip";
          chip.textContent = refCell;
          tags.appendChild(chip);
        }
        ui.inspectorBody.append(title, text, tags);
      }
    }

    if (lensParts.length > 0) {
      ui.activeLensText.textContent = lensParts.join("  •  ");
      return;
    }

    const empty = document.createElement("p");
    empty.className = "inspector-empty";
    empty.textContent =
      "Click any face-up card to trace crimson evidence yarn to every suspect referenced by its testimony.";
    ui.inspectorBody.appendChild(empty);
  }

  function createStampSvg(status) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("width", "12");
    svg.setAttribute("height", "12");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    const symbol = status === "CRIMINAL" ? "ui-criminal" : "ui-innocent";
    use.setAttribute("href", `${global.GriductivePortraits.SPRITE_URL}#${symbol}`);
    svg.appendChild(use);
    return svg;
  }

  function renderBoard() {
    const ps = stateStore.publicState;
    if (!ps) {
      return;
    }

    const charMap = buildCharMap(ps);
    renderHeaders(ps.size);

    const total = ps.characters.length;
    const revealedCount = ps.characters.filter((c) => c.status !== null).length;
    const pct = total > 0 ? Math.round((revealedCount / total) * 100) : 0;

    ui.metaPuzzleName.textContent = stateStore.puzzleName || "Case File";
    ui.metaGridSize.textContent = `${ps.size}×${ps.size}`;
    ui.metaProgress.textContent = `${revealedCount}/${total}`;
    ui.progressFill.style.width = `${pct}%`;
    ui.pillProgress.classList.toggle("pill--solved", Boolean(ps.solved));

    const selected = stateStore.selectedClueCell;
    const referencedSet = new Set(
      selected && ps.referenced && ps.referenced[selected] ? ps.referenced[selected] : []
    );
    const hintSupportSet = new Set(
      stateStore.hintInfo && stateStore.hintInfo.found
        ? stateStore.hintInfo.supporting_clues || []
        : []
    );
    const isHintTarget = (cell) =>
      Boolean(stateStore.hintInfo && stateStore.hintInfo.found && stateStore.hintInfo.cell === cell);

    ui.boardGrid.innerHTML = "";
    ui.boardGrid.className = `board-grid board-grid--size-${ps.size}`;
    if (selected || (stateStore.hintInfo && stateStore.hintInfo.found)) {
      ui.boardGrid.classList.add("board-grid--has-highlight");
    }

    for (const ch of ps.characters) {
      const isRevealed = ch.status !== null;
      const card = document.createElement("article");
      card.className = "card";
      card.dataset.cell = ch.cell;

      if (isRevealed) {
        card.classList.add("card--revealed", `card--${ch.status.toLowerCase()}`);
      } else {
        card.classList.add("card--hidden");
      }

      if (stateStore.justRevealedCell === ch.cell) {
        card.classList.add("card--just-revealed");
      }
      if (stateStore.shakeCell === ch.cell) {
        card.classList.add("card--shake");
      }
      if (selected === ch.cell) {
        card.classList.add("card--clue-source");
        if (referencedSet.has(ch.cell)) {
          card.classList.add("card--referenced");
        }
      } else if (referencedSet.has(ch.cell)) {
        card.classList.add("card--referenced");
      }
      if (hintSupportSet.has(ch.cell)) {
        card.classList.add("card--hint-support");
      }
      if (isHintTarget(ch.cell)) {
        card.classList.add("card--hint-target");
      }

      if (isHintTarget(ch.cell)) {
        const pin = document.createElement("span");
        pin.className = "card__badge-pin card__badge-pin--hint";
        pin.textContent = "HINT";
        card.appendChild(pin);
      } else if (selected === ch.cell) {
        const pin = document.createElement("span");
        pin.className = "card__badge-pin card__badge-pin--source";
        pin.textContent = "CLUE";
        card.appendChild(pin);
      } else if (referencedSet.has(ch.cell)) {
        const pin = document.createElement("span");
        pin.className = "card__badge-pin card__badge-pin--ref";
        pin.textContent = "SCOPE";
        card.appendChild(pin);
      }

      const inner = document.createElement("div");
      inner.className = "card__inner";

      const surface = document.createElement("div");
      surface.className = "card__surface";

      const header = document.createElement("div");
      header.className = "card__header";

      const identity = document.createElement("div");
      identity.className = "card__identity";
      identity.appendChild(global.GriductivePortraits.createAvatarElement(ch));

      const meta = document.createElement("div");
      meta.className = "card__meta";
      const nameEl = document.createElement("h3");
      nameEl.className = "card__name";
      nameEl.textContent = ch.name;
      nameEl.title = ch.name;
      const occEl = document.createElement("p");
      occEl.className = "card__occupation";
      occEl.textContent = ch.occupation;
      meta.append(nameEl, occEl);

      identity.appendChild(meta);

      const cellBadge = document.createElement("span");
      cellBadge.className = "card__cell";
      cellBadge.textContent = ch.cell;

      header.append(identity, cellBadge);
      surface.appendChild(header);

      if (isRevealed) {
        const stamp = document.createElement("span");
        stamp.className = `card__stamp card__stamp--${ch.status.toLowerCase()}`;
        stamp.append(createStampSvg(ch.status), document.createTextNode(ch.status));

        const clueText = document.createElement("p");
        clueText.className = "card__clue";
        clueText.textContent = global.GriductiveClues.renderClue(ch.clue, charMap);

        const footer = document.createElement("div");
        footer.className = "card__footer-hint";
        footer.textContent = selected === ch.cell ? "Click to untrace yarn" : "Click to trace red yarn";

        surface.append(stamp, clueText, footer);
        card.addEventListener("click", () => {
          if (fx) {
            fx.sfx.cardSelect();
          }
          stateStore.selectedClueCell = stateStore.selectedClueCell === ch.cell ? null : ch.cell;
          renderBoard();
        });
      } else {
        card.setAttribute("role", "button");
        card.setAttribute("tabindex", "0");
        card.setAttribute("aria-label", `Interrogate ${ch.name} at ${ch.cell}`);

        const sealedHint = document.createElement("div");
        sealedHint.className = "card__sealed-hint";
        const leftText = document.createElement("span");
        leftText.textContent = "Classified";
        const rightText = document.createElement("span");
        rightText.textContent = "Interrogate →";
        sealedHint.append(leftText, rightText);
        surface.appendChild(sealedHint);

        const openHandler = () => openVerdictModal(ch);
        card.addEventListener("click", openHandler);
        card.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openHandler();
          }
        });
      }

      inner.appendChild(surface);
      card.appendChild(inner);
      ui.boardGrid.appendChild(card);
    }

    renderInspectorAndLens(charMap);
    renderOpeningSummary();
    renderCaseVault();
    requestAnimationFrame(drawActiveYarnThreads);
    stateStore.justRevealedCell = null;
    stateStore.shakeCell = null;
  }

  function openNotebook() {
    if (fx) {
      fx.sfx.click();
    }
    ui.notebookDrawer.hidden = false;
    ui.btnNotebook.setAttribute("aria-expanded", "true");
  }

  function closeNotebook() {
    ui.notebookDrawer.hidden = true;
    ui.btnNotebook.setAttribute("aria-expanded", "false");
  }

  function toggleNotebook() {
    if (ui.notebookDrawer.hidden) {
      openNotebook();
    } else {
      closeNotebook();
    }
  }

  function openVerdictModal(character) {
    stopAutoSolve();
    if (fx) {
      fx.sfx.click();
    }
    stateStore.modalTargetCell = character.cell;
    ui.modalAvatar.innerHTML = "";
    ui.modalAvatar.appendChild(global.GriductivePortraits.createAvatarElement(character));
    ui.modalCell.textContent = character.cell;
    ui.modalTitle.textContent = character.name;
    ui.modalOccupation.textContent = character.occupation;
    ui.verdictModal.hidden = false;
    ui.modalBtnInnocent.focus();
  }

  function closeVerdictModal() {
    stateStore.modalTargetCell = null;
    ui.verdictModal.hidden = true;
  }

  function openVictoryModal() {
    const ps = stateStore.publicState;
    if (!ps) {
      return;
    }
    if (fx) {
      fx.sfx.victory();
    }
    ui.victoryCaseName.textContent = stateStore.puzzleName || "Case File";
    ui.victoryGridSize.textContent = `${ps.size}×${ps.size}`;
    ui.victorySteps.textContent = String(stateStore.stepCounter);
    ui.victoryModal.hidden = false;
  }

  function closeVictoryModal() {
    ui.victoryModal.hidden = true;
  }

  function openManualModal() {
    if (fx) {
      fx.sfx.click();
    }
    ui.manualModal.hidden = false;
  }

  function closeManualModal() {
    ui.manualModal.hidden = true;
  }

  function clearHighlights() {
    if (fx) {
      fx.sfx.click();
    }
    stateStore.selectedClueCell = null;
    stateStore.hintInfo = null;
    renderBoard();
  }

  function applyServerPayload(data, { clearTrace = false } = {}) {
    closeVerdictModal();
    closeVictoryModal();
    if (data.puzzle_id !== undefined) {
      stateStore.puzzleId = data.puzzle_id;
      ui.puzzleSelect.value = data.puzzle_id;
    }
    if (data.puzzle_name !== undefined) {
      stateStore.puzzleName = data.puzzle_name;
    }
    stateStore.publicState = data.state;
    if (clearTrace) {
      stateStore.selectedClueCell = null;
      stateStore.hintInfo = null;
      resetTrace();
    }
    renderBoard();
  }

  async function submitVerdict(cell, status) {
    stopAutoSolve();
    const wasSolved = Boolean(stateStore.publicState && stateStore.publicState.solved);
    try {
      const data = await apiJson("/api/game/verdict", {
        method: "POST",
        body: JSON.stringify({ cell, status }),
      });
      const outcome = data.result.outcome;
      stateStore.publicState = data.state;

      if (outcome === "ACCEPTED") {
        if (fx) {
          if (status === "INNOCENT") {
            fx.sfx.stampInnocent();
          } else {
            fx.sfx.stampCriminal();
          }
        }
        stateStore.justRevealedCell = cell;
        stateStore.hintInfo = null;
        stateStore.selectedClueCell = cell;
        setFeedback(`Verdict confirmed: ${cell} is ${status}. Testimony unsealed!`, "accepted");
        appendTrace(`${cell} → ${status}`, "Entailed verdict stamped and dossier unsealed.", status);
        if (data.state.solved && !wasSolved) {
          setFeedback("Case closed! Every suspect deduced with zero guessing.", "accepted");
          renderBoard();
          openVictoryModal();
          return;
        }
      } else if (outcome === "NOT_PROVABLE") {
        if (fx) {
          fx.sfx.reject();
        }
        stateStore.shakeCell = cell;
        setFeedback(`Hold it! NOT_PROVABLE: neither verdict for ${cell} is logically forced yet.`, "warn");
        appendTrace(`${cell} ? ${status}`, "Rejected (NOT_PROVABLE): insufficient public evidence.", "warn");
      } else if (outcome === "CONTRADICTED") {
        if (fx) {
          fx.sfx.reject();
        }
        stateStore.shakeCell = cell;
        setFeedback(`Objection! CONTRADICTED: public clues prove the opposite status for ${cell}!`, "error");
        appendTrace(`${cell} ≠ ${status}`, "Rejected (CONTRADICTED): opposite status is forced.", "CRIMINAL");
      } else if (outcome === "INCONSISTENT") {
        setFeedback("INCONSISTENT: current public knowledge base is unsatisfiable.", "error");
      } else if (outcome === "ALREADY_RESOLVED") {
        setFeedback(`${cell} is already revealed.`, "warn");
      }
      renderBoard();
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function runHint() {
    stopAutoSolve();
    try {
      const data = await apiJson("/api/game/hint", { method: "POST", body: "{}" });
      stateStore.hintInfo = data;
      if (data.found) {
        if (fx) {
          fx.sfx.hint();
        }
        if (data.supporting_clues && data.supporting_clues.length > 0) {
          stateStore.selectedClueCell = data.supporting_clues[0];
        }
        setFeedback(`Mind Palace Hint: ${data.cell} is provably ${data.status}.`, "accepted");
      } else {
        if (fx) {
          fx.sfx.reject();
        }
        showNoMove(data);
      }
      renderBoard();
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function runSingleStep() {
    const wasSolved = Boolean(stateStore.publicState && stateStore.publicState.solved);
    const data = await apiJson("/api/game/step", { method: "POST", body: "{}" });
    if (!data.stepped) {
      stateStore.publicState = data.state;
      showNoMove(data);
      if (data.status && data.status !== "SOLVED") {
        appendTrace(data.status, data.reason || "", data.status === "INCONSISTENT" ? "CRIMINAL" : "warn");
      }
      renderBoard();
      return false;
    }
    if (data.result && data.result.outcome !== "ACCEPTED") {
      stateStore.publicState = data.state;
      setFeedback(`Step rejected by the engine: ${data.result.outcome}.`, "error");
      renderBoard();
      return false;
    }
    const card = data.result && data.result.card;
    stateStore.publicState = data.state;
    stateStore.justRevealedCell = data.cell;
    stateStore.hintInfo = null;
    stateStore.selectedClueCell = data.cell;
    if (card) {
      if (fx) {
        if (card.status === "INNOCENT") {
          fx.sfx.stampInnocent();
        } else {
          fx.sfx.stampCriminal();
        }
      }
      appendTrace(`${card.cell} → ${card.status}`, "DPLL solver proved forced verdict.", card.status);
      setFeedback(`DPLL deduced ${card.cell} is ${card.status}.`, "accepted");
    }
    renderBoard();
    if (data.state.solved && !wasSolved) {
      setFeedback("Case closed! DPLL proved every suspect logically.", "accepted");
      openVictoryModal();
    }
    return !data.state.solved;
  }

  /** Each Auto Solve run has an id, so a loop left over from a stopped run ends itself. */
  async function runAutoSolveLoop(runId) {
    if (!stateStore.autoSolving || runId !== stateStore.autoRunId) {
      return;
    }
    if (stateStore.busy) {
      stateStore.autoTimer = setTimeout(() => runAutoSolveLoop(runId), 100);
      return;
    }
    try {
      const shouldContinue = await exclusive(runSingleStep, { quiet: true });
      if (runId !== stateStore.autoRunId) {
        return;
      }
      if (shouldContinue && stateStore.autoSolving) {
        stateStore.autoTimer = setTimeout(() => runAutoSolveLoop(runId), AUTO_SOLVE_DELAY_MS);
      } else {
        stopAutoSolve();
      }
    } catch (err) {
      stopAutoSolve();
      setFeedback(err.message, "error");
    }
  }

  function toggleAutoSolve() {
    if (stateStore.autoSolving) {
      stopAutoSolve();
      setFeedback("Auto Solve paused.", "warn");
      return;
    }
    if (stateStore.publicState && stateStore.publicState.solved) {
      setFeedback("This case is already solved!", "accepted");
      return;
    }
    if (fx) {
      fx.sfx.click();
    }
    stateStore.autoSolving = true;
    stateStore.autoRunId += 1;
    ui.btnAutoSolveLabel.textContent = "Stop";
    ui.btnAutoSolve.classList.remove("dock-btn--accent");
    ui.btnAutoSolve.classList.add("dock-btn--danger");
    runAutoSolveLoop(stateStore.autoRunId);
  }

  async function loadPuzzleById(puzzleId, { enterGame = true } = {}) {
    stopAutoSolve();
    if (!puzzleId) {
      return;
    }
    try {
      const data = await apiJson("/api/game/load", {
        method: "POST",
        body: JSON.stringify({ puzzle_id: puzzleId }),
      });
      stateStore.hasEnteredGame = enterGame;
      applyServerPayload(data, { clearTrace: true });
      setFeedback(`Opened case file "${data.puzzle_name}".`, "neutral");
      if (enterGame) {
        switchScreen("game");
      }
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function loadNextCase() {
    if (!stateStore.catalog.length) {
      closeVictoryModal();
      switchScreen("opening");
      return;
    }
    const idx = stateStore.catalog.findIndex((item) => item.id === stateStore.puzzleId);
    const nextItem = stateStore.catalog[(idx + 1) % stateStore.catalog.length];
    await loadPuzzleById(nextItem.id, { enterGame: true });
  }

  async function restartPuzzle() {
    stopAutoSolve();
    closeVictoryModal();
    if (fx) {
      fx.sfx.click();
    }
    try {
      const data = await apiJson("/api/game/restart", { method: "POST", body: "{}" });
      applyServerPayload(data, { clearTrace: true });
      setFeedback("Case reset to initial witness statements.", "neutral");
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function init() {
    if (fx && fx.initBgm) {
      fx.initBgm(ui.bgmAudio);
    }
    startIntroSequence();
    syncSoundUi();

    const handleSoundToggle = (event) => {
      event.stopPropagation();
      if (fx) {
        fx.sfx.toggle();
        syncSoundUi();
      }
    };
    ui.btnIntroSound.addEventListener("click", handleSoundToggle);
    ui.btnHubSound.addEventListener("click", handleSoundToggle);
    ui.btnSound.addEventListener("click", handleSoundToggle);

    // Cinematic Intro Controls
    ui.btnSkipIntro.addEventListener("click", () => switchScreen("opening"));
    ui.btnEnterHub.addEventListener("click", () => switchScreen("opening"));
    ui.introParallaxStage.addEventListener("click", () => switchScreen("opening"));
    ui.btnReplayIntro.addEventListener("click", () => switchScreen("intro"));

    // Hub & Screen Navigation
    ui.btnStartGame.addEventListener("click", () => switchScreen("game"));
    ui.btnHome.addEventListener("click", () => switchScreen("opening"));
    ui.btnDockCases.addEventListener("click", () => switchScreen("opening"));

    for (const tab of ui.vaultTabs) {
      tab.addEventListener("click", () => {
        if (fx) {
          fx.sfx.click();
        }
        stateStore.vaultFilter = tab.dataset.filter || "all";
        for (const t of ui.vaultTabs) {
          t.classList.toggle("vault-tab--active", t === tab);
        }
        renderCaseVault();
      });
    }

    // Manual Modal
    ui.btnOpenManual.addEventListener("click", openManualModal);
    ui.btnCloseManual.addEventListener("click", closeManualModal);
    ui.btnManualGotIt.addEventListener("click", closeManualModal);
    ui.manualBackdrop.addEventListener("click", closeManualModal);

    // Game Controls (all serialized via exclusive)
    ui.btnLoad.addEventListener("click", () =>
      exclusive(() => loadPuzzleById(ui.puzzleSelect.value, { enterGame: true }))
    );
    ui.btnRestart.addEventListener("click", () => exclusive(restartPuzzle));
    ui.btnHint.addEventListener("click", () => exclusive(runHint));
    ui.btnStep.addEventListener("click", () => {
      stopAutoSolve();
      return exclusive(async () => {
        try {
          await runSingleStep();
        } catch (err) {
          setFeedback(err.message, "error");
        }
      });
    });
    ui.btnAutoSolve.addEventListener("click", toggleAutoSolve);
    ui.btnClearHighlight.addEventListener("click", clearHighlights);
    ui.btnClearLens.addEventListener("click", clearHighlights);

    // Notebook Drawer
    ui.btnNotebook.addEventListener("click", toggleNotebook);
    ui.btnCloseNotebook.addEventListener("click", closeNotebook);
    ui.notebookBackdrop.addEventListener("click", closeNotebook);

    // Interrogation Verdict Modal
    ui.modalBtnInnocent.addEventListener("click", () => {
      const target = stateStore.modalTargetCell;
      closeVerdictModal();
      if (target) {
        exclusive(() => submitVerdict(target, "INNOCENT"));
      }
    });
    ui.modalBtnCriminal.addEventListener("click", () => {
      const target = stateStore.modalTargetCell;
      closeVerdictModal();
      if (target) {
        exclusive(() => submitVerdict(target, "CRIMINAL"));
      }
    });
    ui.modalBtnCancel.addEventListener("click", closeVerdictModal);
    ui.modalBtnClose.addEventListener("click", closeVerdictModal);
    ui.modalBackdrop.addEventListener("click", closeVerdictModal);

    // Victory Modal
    ui.btnVictoryInspect.addEventListener("click", closeVictoryModal);
    ui.victoryBackdrop.addEventListener("click", closeVictoryModal);
    ui.btnVictoryReplay.addEventListener("click", () => exclusive(restartPuzzle));
    ui.btnVictoryNext.addEventListener("click", () => exclusive(loadNextCase));

    global.addEventListener("resize", () => {
      requestAnimationFrame(drawActiveYarnThreads);
    });

    // AAA Keyboard Shortcuts & Escape Handling
    document.addEventListener("keydown", (event) => {
      const tag = (event.target && event.target.tagName) || "";
      if (tag === "SELECT" || tag === "INPUT" || tag === "TEXTAREA") {
        return;
      }

      if (document.body.dataset.screen === "intro") {
        if (event.key === "Escape" || event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          switchScreen("opening");
        }
        return;
      }

      if (event.key === "Escape") {
        if (!ui.verdictModal.hidden) {
          closeVerdictModal();
        } else if (!ui.victoryModal.hidden) {
          closeVictoryModal();
        } else if (!ui.manualModal.hidden) {
          closeManualModal();
        } else if (!ui.notebookDrawer.hidden) {
          closeNotebook();
        }
        return;
      }

      if (document.body.dataset.screen === "game" && ui.verdictModal.hidden && ui.victoryModal.hidden) {
        const k = event.key.toLowerCase();
        if (k === "h") {
          exclusive(runHint);
        } else if (k === "s") {
          stopAutoSolve();
          exclusive(async () => {
            try {
              await runSingleStep();
            } catch (err) {
              setFeedback(err.message, "error");
            }
          });
        } else if (k === "a") {
          toggleAutoSolve();
        } else if (k === "r") {
          exclusive(restartPuzzle);
        } else if (k === "l") {
          toggleNotebook();
        }
      }
    });

    ui.puzzleUpload.addEventListener("change", async (event) => {
      const file = event.target.files && event.target.files[0];
      if (!file) {
        return;
      }
      stopAutoSolve();
      await exclusive(async () => {
        try {
          const text = await file.text();
          const puzzleData = JSON.parse(text);
          const data = await apiJson("/api/game/load", {
            method: "POST",
            body: JSON.stringify({ puzzle_data: puzzleData, label: file.name }),
          });
          applyServerPayload(data, { clearTrace: true });
          switchScreen("game");
          setFeedback(`Imported custom case "${data.puzzle_name}".`, "accepted");
        } catch (err) {
          setFeedback(`Failed to load puzzle: ${err.message}`, "error");
        } finally {
          ui.puzzleUpload.value = "";
        }
      });
    });

    try {
      const [catalog, game] = await Promise.all([
        apiJson("/api/puzzles"),
        apiJson("/api/game/state"),
      ]);
      stateStore.catalog = catalog.puzzles || [];
      ui.puzzleSelect.innerHTML = "";
      for (const item of stateStore.catalog) {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent =
          item.source === "fixtures"
            ? `${item.name} (${item.size}×${item.size}) [sample]`
            : `${item.name} (${item.size}×${item.size})`;
        if (item.id === game.puzzle_id) {
          opt.selected = true;
        }
        ui.puzzleSelect.appendChild(opt);
      }
      applyServerPayload(game, { clearTrace: true });
    } catch (err) {
      setFeedback(`Initialization error: ${err.message}`, "error");
    }
  }

  init();
})(window);
