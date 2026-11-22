/**
 * Client-side controller for the Griductive Solver web interface.
 * Renders only `PublicState` returned by the server and never holds secrets.
 */
(function (global) {
  "use strict";

  const AUTO_SOLVE_DELAY_MS = 550;

  const ui = {
    puzzleSelect: document.getElementById("puzzle-select"),
    puzzleUpload: document.getElementById("puzzle-upload"),
    btnLoad: document.getElementById("btn-load"),
    btnRestart: document.getElementById("btn-restart"),
    btnHint: document.getElementById("btn-hint"),
    btnStep: document.getElementById("btn-step"),
    btnAutoSolve: document.getElementById("btn-autosolve"),
    btnClearHighlight: document.getElementById("btn-clear-highlight"),
    metaPuzzleName: document.getElementById("meta-puzzle-name"),
    metaGridSize: document.getElementById("meta-grid-size"),
    metaProgress: document.getElementById("meta-progress"),
    pillProgress: document.getElementById("pill-progress"),
    feedbackBanner: document.getElementById("feedback-banner"),
    colHeaders: document.getElementById("col-headers"),
    rowHeaders: document.getElementById("row-headers"),
    boardGrid: document.getElementById("board-grid"),
    inspectorBody: document.getElementById("inspector-body"),
    traceList: document.getElementById("trace-list"),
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
  };

  const stateStore = {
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
    stepCounter: 0,
  };

  /**
   * Runs one server action at a time. Overlapping requests (double clicks, Step
   * during Auto Solve, Load during a step) could otherwise apply out of order.
   */
  async function exclusive(task, { quiet = false } = {}) {
    if (stateStore.busy) {
      if (!quiet) {
        setFeedback("Please wait for the current action to finish.", "warn");
      }
      return undefined;
    }
    stateStore.busy = true;
    for (const control of [ui.btnLoad, ui.btnRestart, ui.btnHint, ui.btnStep, ui.puzzleUpload]) {
      control.disabled = true;
    }
    try {
      return await task();
    } finally {
      stateStore.busy = false;
      for (const control of [ui.btnLoad, ui.btnRestart, ui.btnHint, ui.btnStep, ui.puzzleUpload]) {
        control.disabled = false;
      }
    }
  }

  /** Feedback when no verdict can be proved: solved, stuck (all UNKNOWN) or inconsistent. */
  function showNoMove(data) {
    const tone = data.status === "SOLVED" ? "accepted" : data.status === "INCONSISTENT" ? "error" : "warn";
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
  }

  function resetTrace() {
    stateStore.stepCounter = 0;
    ui.traceList.innerHTML = "";
  }

  function stopAutoSolve() {
    stateStore.autoSolving = false;
    if (stateStore.autoTimer !== null) {
      clearTimeout(stateStore.autoTimer);
      stateStore.autoTimer = null;
    }
    ui.btnAutoSolve.textContent = "Auto Solve";
    ui.btnAutoSolve.classList.remove("btn--danger");
    ui.btnAutoSolve.classList.add("btn--accent");
  }

  function buildCharMap(publicState) {
    const map = new Map();
    for (const ch of publicState.characters) {
      map.set(ch.cell, ch);
    }
    return map;
  }

  function renderHeaders(size) {
    ui.colHeaders.innerHTML = "";
    ui.rowHeaders.innerHTML = "";
    document.documentElement.style.setProperty("--grid-size", String(size));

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

  function renderInspector(charMap) {
    const publicState = stateStore.publicState;
    const selected = stateStore.selectedClueCell;
    const hint = stateStore.hintInfo;

    ui.btnClearHighlight.hidden = !selected && !hint;
    ui.inspectorBody.innerHTML = "";

    if (hint && hint.found) {
      const hintBox = document.createElement("div");
      const targetName = global.GriductiveClues.labelForCell(hint.cell, charMap);
      const clues = (hint.supporting_clues || []).join(", ") || "revealed cards";
      hintBox.innerHTML = "";
      const p = document.createElement("p");
      p.style.margin = "0 0 8px 0";
      p.textContent = `Hint: ${targetName} is provably ${hint.status}.`;
      const sub = document.createElement("p");
      sub.className = "inspector-empty";
      sub.textContent = `Relevant revealed clues: ${clues}`;
      hintBox.append(p, sub);
      ui.inspectorBody.appendChild(hintBox);
    }

    if (selected) {
      const ch = charMap.get(selected);
      if (ch && ch.clue) {
        const title = document.createElement("p");
        title.style.margin = hint ? "10px 0 4px 0" : "0 0 4px 0";
        title.style.fontWeight = "700";
        title.textContent = `${ch.name} (${ch.cell}) — ${ch.status}`;

        const text = document.createElement("p");
        text.style.margin = "0";
        text.textContent = global.GriductiveClues.renderClue(ch.clue, charMap);

        const tags = document.createElement("div");
        tags.className = "inspector-tags";
        const refs = (publicState.referenced && publicState.referenced[selected]) || [];
        for (const refCell of refs) {
          const chip = document.createElement("span");
          chip.className = "cell-chip";
          chip.textContent = refCell;
          tags.appendChild(chip);
        }
        ui.inspectorBody.append(title, text, tags);
        return;
      }
    }

    if (!hint) {
      const empty = document.createElement("p");
      empty.className = "inspector-empty";
      empty.textContent =
        "Click any face-up card to inspect its clue and highlight every cell it references on the grid.";
      ui.inspectorBody.appendChild(empty);
    }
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
    ui.metaPuzzleName.textContent = stateStore.puzzleName || "Puzzle";
    ui.metaGridSize.textContent = `${ps.size} × ${ps.size}`;
    ui.metaProgress.textContent = `${revealedCount}/${total}`;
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
        // The clue's own card can be counted by its clue (e.g. "row 1" on A1).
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
        pin.textContent = "REF";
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
        footer.textContent = selected === ch.cell ? "Click to unselect clue" : "Click to highlight scope";

        surface.append(stamp, clueText, footer);
        card.addEventListener("click", () => {
          stateStore.selectedClueCell = stateStore.selectedClueCell === ch.cell ? null : ch.cell;
          renderBoard();
        });
      } else {
        card.setAttribute("role", "button");
        card.setAttribute("tabindex", "0");
        card.setAttribute("aria-label", `Judge ${ch.name} at ${ch.cell}`);

        const sealedHint = document.createElement("div");
        sealedHint.className = "card__sealed-hint";
        const leftText = document.createElement("span");
        leftText.textContent = "Sealed dossier";
        const rightText = document.createElement("span");
        rightText.textContent = "Click to judge";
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

    renderInspector(charMap);
    stateStore.justRevealedCell = null;
    stateStore.shakeCell = null;
  }

  function openVerdictModal(character) {
    stopAutoSolve();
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

  function applyServerPayload(data, { clearTrace = false } = {}) {
    closeVerdictModal();
    if (data.puzzle_id !== undefined) {
      stateStore.puzzleId = data.puzzle_id;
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
    try {
      const data = await apiJson("/api/game/verdict", {
        method: "POST",
        body: JSON.stringify({ cell, status }),
      });
      const outcome = data.result.outcome;
      stateStore.publicState = data.state;

      if (outcome === "ACCEPTED") {
        stateStore.justRevealedCell = cell;
        stateStore.hintInfo = null;
        stateStore.selectedClueCell = cell;
        setFeedback(`Accepted: ${cell} is ${status}. Clue revealed!`, "accepted");
        appendTrace(`${cell} → ${status}`, "Provable verdict accepted and card flipped.", status);
        if (data.state.solved) {
          setFeedback("Case closed! All characters deduced without guessing.", "accepted");
        }
      } else if (outcome === "NOT_PROVABLE") {
        stateStore.shakeCell = cell;
        setFeedback(`NOT_PROVABLE: neither verdict for ${cell} is forced yet.`, "warn");
        appendTrace(`${cell} ? ${status}`, "Rejected (NOT_PROVABLE): insufficient public evidence.", "warn");
      } else if (outcome === "CONTRADICTED") {
        stateStore.shakeCell = cell;
        setFeedback(`CONTRADICTED: public clues prove ${cell} is the opposite status!`, "error");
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
        if (data.supporting_clues && data.supporting_clues.length > 0) {
          stateStore.selectedClueCell = data.supporting_clues[0];
        }
        setFeedback(`Hint: ${data.cell} can be proved ${data.status} from revealed clues.`, "accepted");
      } else {
        showNoMove(data);
      }
      renderBoard();
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function runSingleStep() {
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
      appendTrace(`${card.cell} → ${card.status}`, "Auto-deduced from public KB.", card.status);
      setFeedback(`Deduced ${card.cell} is ${card.status}.`, "accepted");
    }
    if (data.state.solved) {
      setFeedback("Auto Solve complete! Every character proved logically.", "accepted");
    }
    renderBoard();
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
      setFeedback("Puzzle is already solved.", "accepted");
      return;
    }
    stateStore.autoSolving = true;
    stateStore.autoRunId += 1;
    ui.btnAutoSolve.textContent = "Stop";
    ui.btnAutoSolve.classList.remove("btn--accent");
    ui.btnAutoSolve.classList.add("btn--danger");
    runAutoSolveLoop(stateStore.autoRunId);
  }

  async function loadSelectedPuzzle() {
    stopAutoSolve();
    const puzzleId = ui.puzzleSelect.value;
    if (!puzzleId) {
      return;
    }
    try {
      const data = await apiJson("/api/game/load", {
        method: "POST",
        body: JSON.stringify({ puzzle_id: puzzleId }),
      });
      applyServerPayload(data, { clearTrace: true });
      setFeedback(`Loaded "${data.puzzle_name}".`, "neutral");
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function restartPuzzle() {
    stopAutoSolve();
    try {
      const data = await apiJson("/api/game/restart", { method: "POST", body: "{}" });
      applyServerPayload(data, { clearTrace: true });
      setFeedback("Game restarted to initial face-up cards.", "neutral");
    } catch (err) {
      setFeedback(err.message, "error");
    }
  }

  async function init() {
    ui.btnLoad.addEventListener("click", () => exclusive(loadSelectedPuzzle));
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
    ui.btnClearHighlight.addEventListener("click", () => {
      stateStore.selectedClueCell = null;
      stateStore.hintInfo = null;
      renderBoard();
    });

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
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !ui.verdictModal.hidden) {
        closeVerdictModal();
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
          setFeedback(`Loaded custom puzzle "${data.puzzle_name}".`, "accepted");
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
      ui.puzzleSelect.innerHTML = "";
      for (const item of catalog.puzzles || []) {
        const opt = document.createElement("option");
        opt.value = item.id;
        opt.textContent =
          item.source === "fixtures"
            ? `${item.name} (${item.size}×${item.size}) [fixture]`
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
