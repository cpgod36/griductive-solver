/**
 * AAA Atmospheric Visual FX, 2.5D Parallax Camera, Red Crime-Board Yarn Renderer,
 * and Procedural Noir Foley Audio for Griductive Solver.
 */
(function (global) {
  "use strict";

  const reducedMotion =
    global.matchMedia && global.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* =========================================================================
     1. LOOPING DETECTIVE BGM & PROCEDURAL NOIR FOLEY SOUND ENGINE
     ========================================================================= */
  const BGM_TARGET_VOLUME = 0.38;

  const audioState = {
    ctx: null,
    bgmEl: null,
    fadeTimer: null,
    enabled: true,
  };

  function fadeInBgm(el) {
    if (audioState.fadeTimer !== null) {
      clearInterval(audioState.fadeTimer);
      audioState.fadeTimer = null;
    }
    el.volume = Math.min(el.volume || 0.04, BGM_TARGET_VOLUME);
    audioState.fadeTimer = setInterval(() => {
      if (!audioState.enabled || el.paused) {
        clearInterval(audioState.fadeTimer);
        audioState.fadeTimer = null;
        return;
      }
      const next = Math.min(BGM_TARGET_VOLUME, el.volume + 0.04);
      el.volume = next;
      if (next >= BGM_TARGET_VOLUME) {
        clearInterval(audioState.fadeTimer);
        audioState.fadeTimer = null;
      }
    }, 55);
  }

  function tryPlayBgm() {
    const el = audioState.bgmEl;
    if (!el || !audioState.enabled) {
      return;
    }
    el.loop = true;
    el.muted = false;
    if (!el.paused) {
      return;
    }
    try {
      el.volume = 0.05;
      const playPromise = el.play();
      if (playPromise && typeof playPromise.then === "function") {
        playPromise
          .then(() => {
            if (!audioState.enabled) {
              el.pause();
              return;
            }
            fadeInBgm(el);
          })
          .catch(() => {
            // Browser autoplay policy blocked before first user gesture; unlock handlers will retry.
          });
      } else {
        fadeInBgm(el);
      }
    } catch (_err) {
      // Ignore playback errors in headless / restricted environments
    }
  }

  function pauseBgm() {
    const el = audioState.bgmEl;
    if (audioState.fadeTimer !== null) {
      clearInterval(audioState.fadeTimer);
      audioState.fadeTimer = null;
    }
    if (!el) {
      return;
    }
    try {
      el.pause();
    } catch (_err) {
      // Ignore pause errors
    }
  }

  function initBgm(audioElement) {
    if (!audioElement) {
      return;
    }
    audioState.bgmEl = audioElement;
    audioElement.loop = true;
    audioElement.volume = BGM_TARGET_VOLUME;

    // Seamless fallback loop guard in case a browser trims the loop tail
    audioElement.addEventListener("ended", () => {
      if (audioState.enabled) {
        audioElement.currentTime = 0;
        tryPlayBgm();
      }
    });

    // Unlock and start looping BGM on first interaction if autoplay was deferred
    const unlockOnGesture = (event) => {
      if (event && event.target && event.target.closest && event.target.closest("#btn-intro-sound, #btn-hub-sound, #btn-sound")) {
        return;
      }
      if (audioState.enabled) {
        ensureAudio();
        tryPlayBgm();
      }
    };
    ["pointerdown", "keydown", "touchstart"].forEach((evt) => {
      global.addEventListener(evt, unlockOnGesture, { capture: true, passive: true });
    });

    // Cleanly stop audio when exiting / unloading the page
    global.addEventListener("pagehide", pauseBgm);
    global.addEventListener("beforeunload", pauseBgm);

    tryPlayBgm();
  }

  function ensureAudio() {
    if (!audioState.enabled) {
      return null;
    }
    tryPlayBgm();
    const AudioCtx = global.AudioContext || global.webkitAudioContext;
    if (!AudioCtx) {
      return null;
    }
    if (!audioState.ctx) {
      try {
        audioState.ctx = new AudioCtx();
      } catch (_err) {
        return null;
      }
    }
    if (audioState.ctx.state === "suspended") {
      audioState.ctx.resume().catch(() => {});
    }
    return audioState.ctx;
  }

  function playTone({ freq = 440, endFreq = null, type = "sine", gain = 0.06, duration = 0.12, delay = 0 }) {
    const ctx = ensureAudio();
    if (!ctx) {
      return;
    }
    try {
      const t0 = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const amp = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, t0);
      if (endFreq !== null) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), t0 + duration);
      }
      amp.gain.setValueAtTime(0.0001, t0);
      amp.gain.linearRampToValueAtTime(gain, t0 + 0.012);
      amp.gain.exponentialRampToValueAtTime(0.0001, t0 + duration);
      osc.connect(amp);
      amp.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + duration + 0.02);
    } catch (_err) {
      // Ignore audio errors in restricted environments
    }
  }

  const sfx = {
    isEnabled() {
      return audioState.enabled;
    },
    toggle() {
      audioState.enabled = !audioState.enabled;
      if (audioState.enabled) {
        tryPlayBgm();
        sfx.click();
      } else {
        pauseBgm();
      }
      return audioState.enabled;
    },
    click() {
      playTone({ freq: 520, endFreq: 260, type: "triangle", gain: 0.045, duration: 0.055 });
    },
    cardSelect() {
      playTone({ freq: 640, endFreq: 880, type: "sine", gain: 0.04, duration: 0.09 });
    },
    stampInnocent() {
      playTone({ freq: 135, endFreq: 52, type: "triangle", gain: 0.12, duration: 0.14 });
      playTone({ freq: 523.25, type: "sine", gain: 0.055, duration: 0.24, delay: 0.05 });
      playTone({ freq: 659.25, type: "sine", gain: 0.05, duration: 0.3, delay: 0.11 });
    },
    stampCriminal() {
      playTone({ freq: 120, endFreq: 44, type: "sawtooth", gain: 0.09, duration: 0.16 });
      playTone({ freq: 220, endFreq: 196, type: "triangle", gain: 0.06, duration: 0.32, delay: 0.05 });
    },
    reject() {
      playTone({ freq: 185, endFreq: 130, type: "sawtooth", gain: 0.065, duration: 0.18 });
      playTone({ freq: 155, endFreq: 110, type: "sawtooth", gain: 0.055, duration: 0.22, delay: 0.09 });
    },
    hint() {
      playTone({ freq: 587.33, type: "sine", gain: 0.05, duration: 0.22 });
      playTone({ freq: 880, type: "sine", gain: 0.05, duration: 0.3, delay: 0.08 });
      playTone({ freq: 1174.66, type: "sine", gain: 0.035, duration: 0.36, delay: 0.16 });
    },
    victory() {
      const notes = [392.0, 493.88, 587.33, 783.99];
      notes.forEach((n, idx) => {
        playTone({ freq: n, type: "triangle", gain: 0.06, duration: 0.45, delay: idx * 0.09 });
      });
    },
  };

  /* =========================================================================
     2. REAL-TIME NOIR RAIN, VOLUMETRIC EMBERS & MIST CANVAS SHADER
     ========================================================================= */
  function createAtmosphereController(canvas) {
    if (!canvas || !canvas.getContext || reducedMotion) {
      return { start() {}, stop() {} };
    }
    const ctx = canvas.getContext("2d");
    let rafId = null;
    let running = false;
    let width = 0;
    let height = 0;

    const raindrops = [];
    const motes = [];
    const mistPuffs = [];

    function resize() {
      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      width = canvas.clientWidth || global.innerWidth || 1280;
      height = canvas.clientHeight || global.innerHeight || 720;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function seedParticles() {
      raindrops.length = 0;
      motes.length = 0;
      mistPuffs.length = 0;

      for (let i = 0; i < 72; i++) {
        raindrops.push({
          x: Math.random() * 1600,
          y: Math.random() * 960,
          len: 14 + Math.random() * 24,
          speed: 9 + Math.random() * 8,
          alpha: 0.06 + Math.random() * 0.16,
        });
      }

      for (let i = 0; i < 34; i++) {
        motes.push({
          x: Math.random() * 1400,
          y: Math.random() * 900,
          r: 1 + Math.random() * 2.4,
          vx: -0.18 + Math.random() * 0.36,
          vy: -0.22 - Math.random() * 0.38,
          phase: Math.random() * Math.PI * 2,
          warm: Math.random() > 0.25,
        });
      }

      for (let i = 0; i < 5; i++) {
        mistPuffs.push({
          x: (i / 5) * 1400,
          y: 0.72 + Math.random() * 0.22,
          rx: 220 + Math.random() * 180,
          ry: 55 + Math.random() * 45,
          vx: 0.18 + Math.random() * 0.22,
          alpha: 0.035 + Math.random() * 0.035,
        });
      }
    }

    function tick(now) {
      if (!running) {
        return;
      }
      if (width === 0 || height === 0) {
        resize();
      }
      ctx.clearRect(0, 0, width, height);

      // Subtle diagonal noir rain streaks
      ctx.lineWidth = 1.1;
      for (const drop of raindrops) {
        drop.x -= drop.speed * 0.24;
        drop.y += drop.speed;
        if (drop.y > height + 30) {
          drop.y = -30;
          drop.x = Math.random() * (width + 200);
        }
        if (drop.x < -50) {
          drop.x = width + 60;
        }
        ctx.strokeStyle = `rgba(214, 228, 245, ${drop.alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(drop.x, drop.y);
        ctx.lineTo(drop.x - drop.len * 0.24, drop.y + drop.len);
        ctx.stroke();
      }

      // Drifting low London mist banks
      for (const puff of mistPuffs) {
        puff.x += puff.vx;
        if (puff.x - puff.rx > width) {
          puff.x = -puff.rx;
        }
        const cy = height * puff.y;
        const grad = ctx.createRadialGradient(puff.x, cy, 8, puff.x, cy, puff.rx);
        grad.addColorStop(0, `rgba(232, 214, 186, ${puff.alpha.toFixed(3)})`);
        grad.addColorStop(1, "rgba(232, 214, 186, 0)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.ellipse(puff.x, cy, puff.rx, puff.ry, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      // Warm gaslamp bokeh motes & rising pipe embers
      for (const m of motes) {
        m.x += m.vx + Math.sin(now * 0.0012 + m.phase) * 0.22;
        m.y += m.vy;
        if (m.y < -12) {
          m.y = height + 12;
          m.x = Math.random() * width;
        }
        const pulse = 0.35 + 0.55 * (0.5 + 0.5 * Math.sin(now * 0.0025 + m.phase));
        ctx.fillStyle = m.warm
          ? `rgba(251, 216, 138, ${(pulse * 0.48).toFixed(3)})`
          : `rgba(148, 212, 242, ${(pulse * 0.35).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2);
        ctx.fill();
      }

      rafId = global.requestAnimationFrame(tick);
    }

    global.addEventListener("resize", () => {
      if (running) {
        resize();
      }
    });

    seedParticles();

    return {
      start() {
        if (running) {
          return;
        }
        running = true;
        resize();
        rafId = global.requestAnimationFrame(tick);
      },
      stop() {
        running = false;
        if (rafId !== null) {
          global.cancelAnimationFrame(rafId);
          rafId = null;
        }
      },
    };
  }

  /* =========================================================================
     3. 2.5D PARALLAX POINTER TRACKING
     ========================================================================= */
  function attachParallax() {
    if (reducedMotion) {
      return;
    }
    let targetX = 0;
    let targetY = 0;
    let curX = 0;
    let curY = 0;

    global.addEventListener(
      "pointermove",
      (e) => {
        const w = global.innerWidth || 1;
        const h = global.innerHeight || 1;
        targetX = ((e.clientX / w) - 0.5) * 2;
        targetY = ((e.clientY / h) - 0.5) * 2;
      },
      { passive: true }
    );

    function update() {
      curX += (targetX - curX) * 0.07;
      curY += (targetY - curY) * 0.07;
      document.documentElement.style.setProperty("--px", curX.toFixed(4));
      document.documentElement.style.setProperty("--py", curY.toFixed(4));
      global.requestAnimationFrame(update);
    }
    global.requestAnimationFrame(update);
  }

  /* =========================================================================
     4. DYNAMIC CRIME-BOARD RED YARN CONNECTIONS (Alan Wake / Sherlock Style)
     ========================================================================= */
  function renderBoardThreads({ svgEl, stageEl, gridEl, sourceCell, targetCells, mode = "clue" }) {
    if (!svgEl || !stageEl || !gridEl) {
      return;
    }
    svgEl.innerHTML = "";
    if (!sourceCell || !targetCells || targetCells.length === 0) {
      return;
    }

    const stageRect = stageEl.getBoundingClientRect();
    if (stageRect.width === 0 || stageRect.height === 0) {
      return;
    }
    svgEl.setAttribute("viewBox", `0 0 ${stageRect.width} ${stageRect.height}`);

    const pinCenter = (cellId) => {
      const card = gridEl.querySelector(`[data-cell="${cellId}"]`);
      if (!card) {
        return null;
      }
      const r = card.getBoundingClientRect();
      return {
        x: r.left - stageRect.left + r.width * 0.5,
        y: r.top - stageRect.top + 3,
      };
    };

    const origin = pinCenter(sourceCell);
    if (!origin) {
      return;
    }

    const ns = "http://www.w3.org/2000/svg";
    const strokeColor = mode === "hint" ? "#fbe09c" : "#e0483a";

    for (const targetId of targetCells) {
      if (targetId === sourceCell) {
        continue;
      }
      const dest = pinCenter(targetId);
      if (!dest) {
        continue;
      }

      const dx = dest.x - origin.x;
      const dy = dest.y - origin.y;
      const dist = Math.hypot(dx, dy);
      const sag = Math.min(38, Math.max(12, dist * 0.11));
      const mx = (origin.x + dest.x) * 0.5;
      const my = (origin.y + dest.y) * 0.5 + sag;
      const d = `M ${origin.x.toFixed(1)} ${origin.y.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)} ${dest.x.toFixed(1)} ${dest.y.toFixed(1)}`;

      // Drop shadow beneath yarn
      const shadow = document.createElementNS(ns, "path");
      shadow.setAttribute("d", d);
      shadow.setAttribute("class", "yarn-shadow");
      svgEl.appendChild(shadow);

      // Main crimson / gold detective yarn thread
      const yarn = document.createElementNS(ns, "path");
      yarn.setAttribute("d", d);
      yarn.setAttribute("stroke", strokeColor);
      yarn.setAttribute("class", mode === "hint" ? "yarn-line yarn-line--hint" : "yarn-line");
      svgEl.appendChild(yarn);

      // Pinhead ring on destination
      const ring = document.createElementNS(ns, "circle");
      ring.setAttribute("cx", dest.x.toFixed(1));
      ring.setAttribute("cy", dest.y.toFixed(1));
      ring.setAttribute("r", "5.5");
      ring.setAttribute("class", "yarn-pin-ring");
      ring.setAttribute("stroke", strokeColor);
      svgEl.appendChild(ring);
    }

    const originRing = document.createElementNS(ns, "circle");
    originRing.setAttribute("cx", origin.x.toFixed(1));
    originRing.setAttribute("cy", origin.y.toFixed(1));
    originRing.setAttribute("r", "6.5");
    originRing.setAttribute("class", "yarn-pin-ring yarn-pin-ring--origin");
    svgEl.appendChild(originRing);
  }

  attachParallax();

  global.GriductiveFX = {
    sfx,
    initBgm,
    createAtmosphereController,
    renderBoardThreads,
  };
})(window);
