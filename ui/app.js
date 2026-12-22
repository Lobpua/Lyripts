/* Lyripts 2.0 UI controller — talks to Python backend via window.pywebview.api */
(function () {
  "use strict";

  const hasApi = () => Boolean(window.pywebview && window.pywebview.api);

  // Clean demo state for standalone browser/Playwright visual verification
  const MOCK_STATE = {
    app: {
      name: "Lyripts",
      version: "2.1.0",
      github: "https://github.com/Lobpua/Lyripts",
      credits: "навайбкожено Lobpua, Gemini 4 Neon 99% работы взял на себя",
    },
    monitors: [
      { device: "\\\\.\\DISPLAY1", num: "1", code: "ACR0F65", primary: true, width: 2560, height: 1440, hz: 200, aspect: "16:9", native_width: 2560, native_height: 1440, max_hz: 200 },
      { device: "\\\\.\\DISPLAY2", num: "2", code: "MSI3CE1", primary: false, width: 1920, height: 1080, hz: 180, aspect: "16:9", native_width: 1920, native_height: 1080, max_hz: 180 },
    ],
    selected_device: "\\\\.\\DISPLAY1",
    active_monitor: { device: "\\\\.\\DISPLAY1", num: "1", code: "ACR0F65", primary: true, width: 2560, height: 1440, hz: 200, aspect: "16:9", native_width: 2560, native_height: 1440, max_hz: 200 },
    presets: [
      { w: 1280, h: 960, ratio: "4:3", tag: "4:3 Stretched", builtin: true, pinned: true, supported: true, max_hz: 200, active: false },
      { w: 1440, h: 1080, ratio: "4:3", tag: "4:3 Stretched", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1024, h: 768, ratio: "4:3", tag: "4:3 Classic", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 2560, h: 1440, ratio: "16:9", tag: "QHD Native", builtin: true, pinned: false, supported: true, max_hz: 200, active: true },
      { w: 1920, h: 1080, ratio: "16:9", tag: "Full HD", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1600, h: 900, ratio: "16:9", tag: "HD+", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1280, h: 720, ratio: "16:9", tag: "HD", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1680, h: 1050, ratio: "16:10", tag: "16:10 Wide", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1440, h: 900, ratio: "16:10", tag: "16:10", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
      { w: 1280, h: 1024, ratio: "5:4", tag: "5:4 Classic", builtin: true, pinned: false, supported: true, max_hz: 200, active: false },
    ],
    lock_max_hz: true,
    persist_registry: false,
    minimize_to_tray: false,
    clicker: {
      armed: false,
      clicking: false,
      trigger: "mouse4",
      trigger_label: "Mouse 4",
      button: "ЛКМ",
      mode: "Удержание",
      interval_ms: 60,
      cps: 16.7,
      randomize: true,
      emergency_key: "F8",
    },
    profiles: [
      { id: "cs2-default", name: "CS2", exe: "cs2.exe", width: 1280, height: 960, monitor: "", enabled: false },
      { id: "valorant-default", name: "Valorant", exe: "VALORANT-Win64-Shipping.exe", width: 1440, height: 1080, monitor: "", enabled: false },
    ],
    active_profile_id: null,
    hotkeys: {
      toggle_clicker: "ctrl+alt+c",
      native_reset: "ctrl+alt+0",
      quick_preset_1: "ctrl+alt+1",
      quick_preset_1_res: [1280, 960],
    },
  };

  let state = MOCK_STATE;
  let currentTab = "resolution";
  let currentFilter = "all";
  let toastTimer = null;
  let revertTimer = null;
  let revertTarget = null;
  let revertSeconds = 0;

  const $ = (id) => document.getElementById(id);

  function showToast(msg, kind = "") {
    if (!msg) return;
    const el = $("toast");
    el.textContent = msg;
    el.className = "toast show" + (kind ? " " + kind : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.classList.remove("show");
    }, 2400);
  }

  function setSwitch(btn, on) {
    btn.classList.toggle("on", Boolean(on));
    btn.setAttribute("aria-checked", String(Boolean(on)));
  }

  function switchTab(tab) {
    currentTab = tab;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const act = b.dataset.tab === tab;
      b.classList.toggle("active", act);
      b.setAttribute("aria-selected", String(act));
    });
    $("panel-resolution").hidden = tab !== "resolution";
    $("panel-clicker").hidden = tab !== "clicker";
    $("panel-profiles").hidden = tab !== "profiles";

    $("slot-resolution").hidden = tab !== "resolution";
    $("slot-clicker").hidden = tab !== "clicker";
    $("slot-profiles").hidden = tab !== "profiles";

    $("footer-resolution").hidden = tab === "clicker";
    $("footer-clicker").hidden = tab !== "clicker";

    if (tab === "profiles" && hasApi()) {
      loadProcesses();
    }
  }

  function renderMonitors() {
    const sel = $("monitor-select");
    const prev = state.selected_device;
    sel.innerHTML = "";
    (state.monitors || []).forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.device;
      opt.textContent = `Display ${m.num} · ${m.code} · ${m.hz} Hz`;
      if (m.device === prev) opt.selected = true;
      sel.appendChild(opt);
    });

    const am = state.active_monitor;
    if (am) {
      $("active-res").textContent = `${am.width} × ${am.height}`;
      $("active-ratio").textContent = am.aspect || "—";
      $("active-hz-text").textContent = state.lock_max_hz ? `${am.hz} Hz LOCKED` : `${am.hz} Hz`;
      $("active-hz").classList.toggle("unlocked", !state.lock_max_hz);
    }
  }

  async function togglePin(w, h) {
    if (hasApi()) {
      const r = await window.pywebview.api.toggle_pin_preset(w, h);
      applyState(r.state);
      showToast(r.message, r.pinned ? "success" : "");
      return;
    }
    const target = state.presets.find((x) => x.w === w && x.h === h);
    if (!target) return;
    target.pinned = !target.pinned;
    state.presets.sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
    renderPresets();
    showToast(target.pinned ? `Закреплено ${w}×${h}` : `Откреплено ${w}×${h}`);
  }

  function renderPresets() {
    const grid = $("preset-grid");
    grid.innerHTML = "";
    (state.presets || []).forEach((p) => {
      if (currentFilter !== "all" && p.ratio !== currentFilter) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "preset-tile" + (p.active ? " active" : "") + (p.pinned ? " pinned" : "");
      btn.dataset.resKey = `${p.w}x${p.h}`;
      btn.disabled = !p.supported;

      const meta = document.createElement("div");
      meta.className = "preset-meta";
      const res = document.createElement("div");
      res.className = "preset-res tabular";
      res.textContent = `${p.w} × ${p.h}`;
      const tag = document.createElement("div");
      tag.className = "preset-tag";
      tag.textContent = p.tag;
      meta.append(res, tag);

      const right = document.createElement("div");
      right.className = "preset-right";
      const badge = document.createElement("span");
      badge.className = "hz-badge tabular";
      badge.textContent = p.supported ? `${p.max_hz} Hz` : "N/A";
      right.appendChild(badge);

      const pin = document.createElement("span");
      pin.className = "preset-pin" + (p.pinned ? " pinned" : "");
      pin.title = p.pinned ? "Открепить" : "Закрепить вверху";
      pin.innerHTML = p.pinned
        ? '<svg class="icon icon-sm" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="1.5"><path d="M12 2.5l2.9 5.88 6.5.94-4.7 4.58 1.1 6.46L12 17.3l-5.8 3.06 1.1-6.46-4.7-4.58 6.5-.94z"/></svg>'
        : '<svg class="icon icon-sm" viewBox="0 0 24 24"><path d="M12 2.5l2.9 5.88 6.5.94-4.7 4.58 1.1 6.46L12 17.3l-5.8 3.06 1.1-6.46-4.7-4.58 6.5-.94z"/></svg>';
      pin.addEventListener("click", (e) => {
        e.stopPropagation();
        togglePin(p.w, p.h);
      });
      right.appendChild(pin);

      if (!p.builtin) {
        const del = document.createElement("span");
        del.className = "preset-del";
        del.title = "Удалить пресет";
        del.textContent = "×";
        del.addEventListener("click", async (e) => {
          e.stopPropagation();
          if (hasApi()) {
            const r = await window.pywebview.api.remove_custom_preset(p.w, p.h);
            applyState(r.state);
            showToast(r.message);
          }
        });
        right.appendChild(del);
      }

      btn.append(meta, right);
      btn.addEventListener("click", () => handlePresetClick(p.w, p.h));
      btn.addEventListener("contextmenu", (e) => {
        e.preventDefault();
        togglePin(p.w, p.h);
      });
      grid.appendChild(btn);
    });
  }

  function renderClicker() {
    const c = state.clicker || MOCK_STATE.clicker;
    const armed = Boolean(c.armed);

    $("master-card").classList.toggle("armed", armed);
    $("master-title").textContent = armed ? "Автокликер: Активен" : "Автокликер: Выкл";
    $("master-sub").textContent = armed
      ? "Готов к срабатыванию по триггеру без задержек Win32"
      : "Нажмите переключатель, чтобы активировать перехват триггера";
    setSwitch($("master-toggle"), armed);

    const tb = $("trigger-btn");
    if (!tb.classList.contains("listening")) {
      tb.textContent = c.trigger_label || "Mouse 4";
    }

    document.querySelectorAll("[data-click-btn]").forEach((b) => {
      b.classList.toggle("active", b.dataset.clickBtn === c.button);
    });
    document.querySelectorAll("[data-mode]").forEach((b) => {
      b.classList.toggle("active-secondary", b.dataset.mode === c.mode);
    });

    const slider = $("speed-slider");
    slider.value = c.interval_ms;
    const pct = ((c.interval_ms - 15) / (250 - 15)) * 100;
    slider.style.background = `linear-gradient(to right, #B7C4FF ${pct}%, #33343D ${pct}%)`;
    $("speed-input").value = c.interval_ms;
    const cps = (1000 / Math.max(15, c.interval_ms)).toFixed(1);
    $("cps-readout").textContent = `${cps} CPS`;

    setSwitch($("rand-toggle"), c.randomize);
    $("emergency-label").textContent = `Экстренная остановка: ${c.emergency_key || "F8"}`;

    $("binding-summary").textContent =
      `${c.trigger_label || "Mouse 4"} → ${c.button} · ${c.interval_ms} мс (${cps} CPS) · ${c.mode}` +
      (c.randomize ? " · ±15%" : "");

    const mini = $("mini-clicker-pill");
    mini.classList.toggle("armed", armed);
    $("mini-clicker-text").textContent = armed ? "Кликер: Активен" : "Кликер: Выкл";
  }

  function renderProfiles() {
    const list = $("profiles-list");
    list.innerHTML = "";
    const activeId = state.active_profile_id;
    const watcher = $("slot-profiles");
    if (activeId) {
      const pf = (state.profiles || []).find((x) => x.id === activeId);
      watcher.classList.add("active");
      $("watcher-label").textContent = `Активен: ${pf ? pf.name : "Профиль"}`;
    } else {
      watcher.classList.remove("active");
      const en = (state.profiles || []).filter((x) => x.enabled).length;
      $("watcher-label").textContent = en ? `Слежение: ${en} акт.` : "Авто-слежение: выкл";
    }

    (state.profiles || []).forEach((p) => {
      const row = document.createElement("div");
      row.className = "profile-item" + (p.id === activeId ? " running" : "");

      const info = document.createElement("div");
      info.className = "profile-info";
      const nm = document.createElement("div");
      nm.className = "profile-name";
      nm.textContent = p.name;
      const sub = document.createElement("div");
      sub.className = "profile-sub";
      sub.textContent = `${p.exe} → ${p.width}×${p.height}`;
      info.append(nm, sub);

      const act = document.createElement("div");
      act.className = "profile-actions";
      const sw = document.createElement("button");
      sw.type = "button";
      sw.className = "switch" + (p.enabled ? " on" : "");
      sw.setAttribute("role", "switch");
      sw.setAttribute("aria-checked", String(Boolean(p.enabled)));
      sw.innerHTML = '<span class="switch-thumb"></span>';
      sw.addEventListener("click", async () => {
        if (hasApi()) {
          const r = await window.pywebview.api.toggle_profile(p.id, !p.enabled);
          applyState(r.state);
        } else {
          p.enabled = !p.enabled;
          renderProfiles();
        }
      });

      const del = document.createElement("button");
      del.type = "button";
      del.className = "btn-tonal btn-icon-sq";
      del.title = "Удалить профиль";
      del.innerHTML = '<svg class="icon icon-sm" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>';
      del.addEventListener("click", async () => {
        if (hasApi()) {
          const r = await window.pywebview.api.delete_profile(p.id);
          applyState(r.state);
          showToast(r.message);
        }
      });

      act.append(sw, del);
      row.append(info, act);
      list.appendChild(row);
    });

    const hk = state.hotkeys || {};
    $("hk-clicker").value = hk.toggle_clicker || "";
    $("hk-native").value = hk.native_reset || "";
    $("hk-preset").value = hk.quick_preset_1 || "";
    setSwitch($("toggle-tray"), state.minimize_to_tray);
  }

  function applyState(next) {
    if (!next) return;
    state = next;
    if (state.app && state.app.credits) {
      $("about-credits").textContent = state.app.credits;
    }
    setSwitch($("toggle-maxhz"), state.lock_max_hz);
    setSwitch($("toggle-reg"), state.persist_registry);
    renderMonitors();
    renderPresets();
    renderClicker();
    renderProfiles();
  }

  // ---- Actions
  async function handlePresetClick(w, h) {
    if (!hasApi()) {
      state.active_monitor.width = w;
      state.active_monitor.height = h;
      state.presets.forEach((p) => (p.active = p.w === w && p.h === h));
      renderMonitors();
      renderPresets();
      showToast(`Применено ${w}×${h}`, "success");
      return;
    }
    const r = await window.pywebview.api.apply_preset(w, h);
    applyState(r.state);
    showToast(r.message, r.ok ? "success" : "error");
  }

  function openRevertModal(prevMode, newDesc) {
    revertTarget = prevMode;
    revertSeconds = 10;
    $("revert-desc").textContent = `Установлено ${newDesc}. Если экран отображается некорректно, вернём ${prevMode.width}×${prevMode.height} @ ${prevMode.hz} Hz.`;
    $("revert-countdown").textContent = `${revertSeconds} с`;
    $("modal-revert").hidden = false;
    clearInterval(revertTimer);
    revertTimer = setInterval(async () => {
      revertSeconds -= 1;
      $("revert-countdown").textContent = `${Math.max(0, revertSeconds)} с`;
      if (revertSeconds <= 0) {
        await doRevert();
      }
    }, 1000);
  }

  async function doRevert() {
    clearInterval(revertTimer);
    $("modal-revert").hidden = true;
    const t = revertTarget;
    revertTarget = null;
    if (t && hasApi()) {
      const r = await window.pywebview.api.revert_mode(t.device, t.width, t.height, t.hz);
      applyState(r.state);
      showToast(r.message);
    }
  }

  async function loadProcesses() {
    if (!hasApi()) return;
    try {
      const procs = await window.pywebview.api.get_running_processes();
      const dl = $("procs-datalist");
      dl.innerHTML = "";
      procs.forEach((name) => {
        const opt = document.createElement("option");
        opt.value = name;
        dl.appendChild(opt);
      });
    } catch (_) {}
  }

  // ---- Wire DOM events
  document.querySelectorAll(".tab-btn").forEach((b) =>
    b.addEventListener("click", () => switchTab(b.dataset.tab))
  );

  document.querySelectorAll(".filter-chip").forEach((chip) =>
    chip.addEventListener("click", () => {
      currentFilter = chip.dataset.filter;
      document.querySelectorAll(".filter-chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderPresets();
    })
  );

  $("monitor-select").addEventListener("change", async (e) => {
    if (hasApi()) {
      const st = await window.pywebview.api.select_monitor(e.target.value);
      applyState(st);
    }
  });

  $("btn-refresh").addEventListener("click", async () => {
    if (hasApi()) {
      applyState(await window.pywebview.api.refresh_monitors());
      showToast("Список мониторов обновлён");
    }
  });

  $("btn-native").addEventListener("click", async () => {
    if (hasApi()) {
      const r = await window.pywebview.api.reset_native();
      applyState(r.state);
      showToast(r.message, r.ok ? "success" : "error");
    }
  });

  $("btn-about").addEventListener("click", () => ($("modal-about").hidden = false));
  $("btn-about-close").addEventListener("click", () => ($("modal-about").hidden = true));
  $("btn-github").addEventListener("click", () => hasApi() && window.pywebview.api.open_github());

  $("win-min").addEventListener("click", () => hasApi() && window.pywebview.api.minimize());
  $("win-max").addEventListener("click", () => hasApi() && window.pywebview.api.toggle_maximize());
  $("win-close").addEventListener("click", () => hasApi() && window.pywebview.api.close_window());

  document.querySelectorAll(".pywebview-drag-region").forEach((el) => {
    el.addEventListener("dblclick", () => hasApi() && window.pywebview.api.toggle_maximize());
  });

  ["custom-w", "custom-h"].forEach((id) => {
    $(id).addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("btn-apply-custom").click();
    });
  });

  ["pf-name", "pf-exe", "pf-w", "pf-h"].forEach((id) => {
    $(id).addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("btn-add-profile").click();
    });
  });

  $("btn-apply-custom").addEventListener("click", async () => {
    const w = parseInt($("custom-w").value, 10);
    const h = parseInt($("custom-h").value, 10);
    if (!w || !h) return showToast("Введите ширину и высоту", "error");
    if (!hasApi()) return showToast(`Применено ${w}×${h}`, "success");
    const r = await window.pywebview.api.apply_custom(w, h);
    applyState(r.state);
    showToast(r.message, r.ok ? "success" : "error");
    if (r.ok && r.previous_mode) {
      openRevertModal(r.previous_mode, `${w}×${h} @ ${r.hz} Hz`);
    }
  });

  $("btn-save-preset").addEventListener("click", async () => {
    const w = parseInt($("custom-w").value, 10);
    const h = parseInt($("custom-h").value, 10);
    if (!w || !h) return showToast("Введите ширину и высоту", "error");
    if (!hasApi()) return showToast(`Сохранён пресет ${w}×${h}`, "success");
    const r = await window.pywebview.api.add_custom_preset(w, h, "");
    applyState(r.state);
    showToast(r.message, r.ok ? "success" : "error");
  });

  $("btn-revert-now").addEventListener("click", doRevert);
  $("btn-revert-keep").addEventListener("click", () => {
    clearInterval(revertTimer);
    revertTarget = null;
    $("modal-revert").hidden = true;
    showToast("Разрешение сохранено", "success");
  });

  $("toggle-maxhz").addEventListener("click", async () => {
    const next = !state.lock_max_hz;
    if (hasApi()) applyState(await window.pywebview.api.set_display_option("lock_max_hz", next));
    else { state.lock_max_hz = next; applyState(state); }
  });

  $("toggle-reg").addEventListener("click", async () => {
    const next = !state.persist_registry;
    if (hasApi()) applyState(await window.pywebview.api.set_display_option("persist_registry", next));
    else { state.persist_registry = next; applyState(state); }
  });

  $("toggle-tray").addEventListener("click", async () => {
    const next = !state.minimize_to_tray;
    if (hasApi()) applyState(await window.pywebview.api.update_general({ minimize_to_tray: next }));
    else { state.minimize_to_tray = next; applyState(state); }
  });

  async function toggleClicker() {
    if (hasApi()) {
      const r = await window.pywebview.api.toggle_clicker();
      applyState(r.state);
      showToast(r.clicker.armed ? "Автокликер активирован" : "Автокликер выключен");
    } else {
      state.clicker.armed = !state.clicker.armed;
      renderClicker();
    }
  }

  $("master-toggle").addEventListener("click", toggleClicker);
  $("mini-clicker-pill").addEventListener("click", toggleClicker);

  $("trigger-btn").addEventListener("click", async () => {
    const tb = $("trigger-btn");
    tb.classList.add("listening");
    tb.textContent = "Нажмите…";
    if (hasApi()) {
      await window.pywebview.api.start_trigger_capture();
      showToast("Нажмите кнопку мыши или клавишу (Esc — отмена)");
    }
  });

  document.querySelectorAll("[data-click-btn]").forEach((b) =>
    b.addEventListener("click", async () => {
      const btn = b.dataset.clickBtn;
      if (hasApi()) applyState((await window.pywebview.api.update_clicker({ button: btn })).state);
      else { state.clicker.button = btn; renderClicker(); }
    })
  );

  document.querySelectorAll("[data-mode]").forEach((b) =>
    b.addEventListener("click", async () => {
      const mode = b.dataset.mode;
      if (hasApi()) applyState((await window.pywebview.api.update_clicker({ mode })).state);
      else { state.clicker.mode = mode; renderClicker(); }
    })
  );

  let speedSaveTimer = null;
  function pushSpeed(ms) {
    const clamped = Math.max(15, Math.min(250, parseInt(ms, 10) || 60));
    state.clicker.interval_ms = clamped;
    renderClicker();
    clearTimeout(speedSaveTimer);
    speedSaveTimer = setTimeout(async () => {
      if (hasApi()) {
        await window.pywebview.api.update_clicker({ interval_ms: clamped });
      }
    }, 120);
  }

  $("speed-slider").addEventListener("input", (e) => pushSpeed(e.target.value));
  $("speed-input").addEventListener("change", (e) => pushSpeed(e.target.value));

  async function toggleRand() {
    const next = !state.clicker.randomize;
    if (hasApi()) applyState((await window.pywebview.api.update_clicker({ randomize: next })).state);
    else { state.clicker.randomize = next; renderClicker(); }
  }
  $("rand-toggle").addEventListener("click", (e) => { e.stopPropagation(); toggleRand(); });
  $("rand-row").addEventListener("click", toggleRand);

  $("btn-scan-procs").addEventListener("click", async () => {
    await loadProcesses();
    showToast("Список процессов обновлён");
  });

  $("btn-add-profile").addEventListener("click", async () => {
    const name = $("pf-name").value.trim();
    const exe = $("pf-exe").value.trim();
    const width = parseInt($("pf-w").value, 10);
    const height = parseInt($("pf-h").value, 10);
    if (!hasApi()) return showToast("Добавление доступно в приложении");
    const r = await window.pywebview.api.save_profile({ name, exe, width, height, enabled: true });
    applyState(r.state);
    showToast(r.message, r.ok ? "success" : "error");
    if (r.ok) {
      $("pf-name").value = "";
      $("pf-exe").value = "";
    }
  });

  $("btn-save-hk").addEventListener("click", async () => {
    if (!hasApi()) return;
    const r = await window.pywebview.api.update_hotkeys({
      toggle_clicker: $("hk-clicker").value,
      native_reset: $("hk-native").value,
      quick_preset_1: $("hk-preset").value,
    });
    applyState(r.state);
    showToast(r.message, "success");
  });

  // Backend push event bridge
  window.__lyriptsEvent = function (name, payload) {
    if (name === "display_changed") {
      applyState(payload);
    } else if (name === "clicker_changed") {
      state.clicker = payload;
      renderClicker();
    } else if (name === "trigger_captured") {
      $("trigger-btn").classList.remove("listening");
      if (payload && payload.clicker) {
        state.clicker = payload.clicker;
      }
      renderClicker();
      showToast(payload && payload.trigger ? `Триггер: ${state.clicker.trigger_label}` : "Отменено");
    } else if (name === "profile_activated" || name === "profile_restored") {
      if (hasApi()) window.pywebview.api.get_state().then(applyState);
      if (payload && payload.message) showToast(payload.message, name === "profile_activated" ? "success" : "");
    } else if (name === "toast" && payload && payload.message) {
      showToast(payload.message, payload.kind || "");
    }
  };

  // Initial render & pywebview boot
  applyState(MOCK_STATE);
  switchTab("resolution");

  window.addEventListener("pywebviewready", async () => {
    if (hasApi()) {
      applyState(await window.pywebview.api.get_state());
    }
  });
})();
