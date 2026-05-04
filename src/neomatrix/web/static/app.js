// neomatrix dashboard — vanilla JS, no build step.
//
// State model: an array of items. Whenever the user mutates an item, we update
// it locally and PUT the whole playlist (cheap — usually < 20 items, the daemon
// reloads in 250 ms). Avoids per-field PATCH chatter.

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const state = {
  items: [],
  brightness: 100,
  dirty: false,
  saving: false,
};

const KIND_DEFAULTS = {
  marquee: () => ({
    kind: "marquee",
    duration_ms: 8000,
    enabled: true,
    config: {
      text: "HELLO WORLD",
      color: "#ff8800",
      bg: "#000000",
      speed_px_per_s: 18,
      font: "6x10",
      scale: 2,
    },
  }),
  clock: () => ({
    kind: "clock",
    duration_ms: 5000,
    enabled: true,
    config: { format: "HH:MM", color: "#00ffaa", blink_colon: true, font: "6x10", scale: 2 },
  }),
  static: () => ({
    kind: "static",
    duration_ms: 4000,
    enabled: true,
    config: {
      text: "OPEN",
      color: "#ff0000",
      bg: "#000000",
      align: "center",
      blink: false,
      font: "6x10",
      scale: 2,
    },
  }),
  gif: () => ({
    kind: "gif",
    duration_ms: 6000,
    enabled: true,
    config: { gif_path: "", loop: true, fps_cap: 15 },
  }),
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    credentials: "same-origin",
    ...opts,
  });
  if (res.status === 401) {
    window.location = "/login";
    throw new Error("unauthorized");
  }
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

function setStatus(msg, kind = "") {
  const el = $("#status");
  el.textContent = msg;
  el.className = "status" + (kind ? " " + kind : "");
}

async function loadState() {
  const s = await api("/api/state");
  state.items = s.items || [];
  state.brightness = s.brightness ?? 100;
  $("#brightness").value = state.brightness;
  $("#brightness-val").textContent = state.brightness;
  render();
}

async function saveAll() {
  if (state.saving) return;
  state.saving = true;
  setStatus("Saving…");
  try {
    await api("/api/playlist", {
      method: "PUT",
      body: JSON.stringify({ items: state.items }),
    });
    state.dirty = false;
    setStatus("Saved.", "ok");
    setTimeout(() => setStatus(""), 1500);
  } catch (e) {
    setStatus("Save failed: " + e.message, "error");
  } finally {
    state.saving = false;
  }
}

function markDirty() {
  state.dirty = true;
  setStatus("Unsaved changes — autosaving…");
  scheduleSave();
}

let saveTimer = null;
function scheduleSave() {
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = setTimeout(saveAll, 600);
}

function render() {
  const list = $("#items");
  list.innerHTML = "";
  state.items.forEach((item, idx) => list.appendChild(renderItem(item, idx)));
}

function renderItem(item, idx) {
  const tpl = $("#tpl-item").content.cloneNode(true);
  const li = tpl.querySelector(".item");
  li.dataset.idx = idx;
  li.querySelector(".kind").textContent = item.kind;

  const enabled = li.querySelector(".enabled");
  enabled.checked = !!item.enabled;
  enabled.addEventListener("change", () => {
    item.enabled = enabled.checked;
    markDirty();
  });

  const dur = li.querySelector(".duration");
  dur.value = item.duration_ms;
  dur.addEventListener("change", () => {
    const v = parseInt(dur.value, 10);
    if (Number.isFinite(v) && v >= 200) {
      item.duration_ms = v;
      markDirty();
    }
  });

  li.querySelector(".delete").addEventListener("click", () => {
    state.items.splice(idx, 1);
    render();
    markDirty();
  });

  renderConfig(li.querySelector(".config"), item);

  // drag-and-drop reorder
  li.addEventListener("dragstart", (e) => {
    e.dataTransfer.setData("text/plain", String(idx));
    li.classList.add("dragging");
  });
  li.addEventListener("dragend", () => li.classList.remove("dragging"));
  li.addEventListener("dragover", (e) => {
    e.preventDefault();
    li.classList.add("drop-target");
  });
  li.addEventListener("dragleave", () => li.classList.remove("drop-target"));
  li.addEventListener("drop", (e) => {
    e.preventDefault();
    li.classList.remove("drop-target");
    const from = parseInt(e.dataTransfer.getData("text/plain"), 10);
    if (!Number.isFinite(from) || from === idx) return;
    const [moved] = state.items.splice(from, 1);
    state.items.splice(idx, 0, moved);
    render();
    markDirty();
  });

  return tpl;
}

function field(label, child) {
  const wrap = document.createElement("label");
  wrap.append(label + " ", child);
  return wrap;
}

function input(type, value, oninput) {
  const el = document.createElement("input");
  el.type = type;
  el.value = value ?? "";
  el.addEventListener(type === "checkbox" ? "change" : "input", () =>
    oninput(type === "checkbox" ? el.checked : el.value),
  );
  if (type === "checkbox") el.checked = !!value;
  return el;
}

function select(opts, value, onchange) {
  const sel = document.createElement("select");
  for (const o of opts) {
    const opt = document.createElement("option");
    opt.value = o;
    opt.textContent = o;
    if (o === value) opt.selected = true;
    sel.appendChild(opt);
  }
  sel.addEventListener("change", () => onchange(sel.value));
  return sel;
}

function renderConfig(root, item) {
  root.innerHTML = "";
  const c = item.config;
  const scaleField = () =>
    field("Scale", select(["1", "2", "3", "4"], String(c.scale ?? 2), (v) => {
      c.scale = parseInt(v, 10); markDirty();
    }));

  if (item.kind === "marquee") {
    root.append(
      field("Text", input("text", c.text, (v) => { c.text = v; markDirty(); })),
      field("Color", input("color", c.color, (v) => { c.color = v; markDirty(); })),
      field("Background", input("color", c.bg, (v) => { c.bg = v; markDirty(); })),
      field("Speed (px/s)", input("number", c.speed_px_per_s, (v) => {
        const n = parseFloat(v); if (Number.isFinite(n) && n > 0) { c.speed_px_per_s = n; markDirty(); }
      })),
      scaleField(),
    );
  } else if (item.kind === "clock") {
    root.append(
      field("Format", select(["HH:MM", "HH:MM:SS", "hh:MM"], c.format, (v) => { c.format = v; markDirty(); })),
      field("Color", input("color", c.color, (v) => { c.color = v; markDirty(); })),
      field("Blink colon", input("checkbox", c.blink_colon, (v) => { c.blink_colon = v; markDirty(); })),
      scaleField(),
    );
  } else if (item.kind === "static") {
    root.append(
      field("Text", input("text", c.text, (v) => { c.text = v; markDirty(); })),
      field("Color", input("color", c.color, (v) => { c.color = v; markDirty(); })),
      field("Background", input("color", c.bg, (v) => { c.bg = v; markDirty(); })),
      field("Align", select(["left", "center", "right"], c.align, (v) => { c.align = v; markDirty(); })),
      field("Blink", input("checkbox", c.blink, (v) => { c.blink = v; markDirty(); })),
      scaleField(),
    );
  } else if (item.kind === "gif") {
    const file = document.createElement("input");
    file.type = "file";
    file.accept = "image/gif";
    file.addEventListener("change", async () => {
      const f = file.files[0];
      if (!f) return;
      const fd = new FormData();
      fd.append("file", f);
      try {
        setStatus("Uploading GIF…");
        const res = await fetch("/api/uploads/gif", {
          method: "POST",
          body: fd,
          credentials: "same-origin",
        });
        const body = await res.json();
        if (!res.ok) throw new Error(body.error || "upload failed");
        c.gif_path = body.gif_path;
        render();
        markDirty();
      } catch (e) {
        setStatus("Upload failed: " + e.message, "error");
      }
    });
    const pathLabel = document.createElement("span");
    pathLabel.textContent = c.gif_path || "(none)";
    pathLabel.className = "muted";

    const preview = document.createElement("img");
    preview.alt = "";
    preview.style.imageRendering = "pixelated";
    preview.style.height = "32px";
    preview.style.border = "1px solid var(--border)";
    if (c.gif_path && c.gif_path.startsWith("gifs/")) {
      preview.src = "/api/uploads/gif/" + c.gif_path.slice("gifs/".length);
    } else {
      preview.style.display = "none";
    }

    root.append(
      field("File", file),
      field("Path", pathLabel),
      preview,
      field("Loop", input("checkbox", c.loop, (v) => { c.loop = v; markDirty(); })),
      field("FPS cap", input("number", c.fps_cap, (v) => {
        const n = parseInt(v, 10); if (Number.isFinite(n) && n >= 1 && n <= 30) { c.fps_cap = n; markDirty(); }
      })),
    );
  }
}

function bindToolbar() {
  for (const k of ["marquee", "clock", "static", "gif"]) {
    $("#add-" + k).addEventListener("click", () => {
      state.items.push(KIND_DEFAULTS[k]());
      render();
      markDirty();
    });
  }
  const slider = $("#brightness");
  slider.addEventListener("input", () => {
    $("#brightness-val").textContent = slider.value;
  });
  slider.addEventListener("change", async () => {
    const b = parseInt(slider.value, 10);
    try {
      await api("/api/settings", { method: "POST", body: JSON.stringify({ brightness: b }) });
      state.brightness = b;
      setStatus("Brightness saved.", "ok");
      setTimeout(() => setStatus(""), 1000);
    } catch (e) {
      setStatus("Brightness save failed: " + e.message, "error");
    }
  });
}

bindToolbar();
loadState().catch((e) => setStatus("Load failed: " + e.message, "error"));
