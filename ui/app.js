const token = document.querySelector("meta[name=local-token]").content;
const get = (id) => document.getElementById(id);
const fields = ["ip", "mac", "width", "height"];
const side = () => document.querySelector("[name=side]:checked").value;
const stage = get("stage");
const macDisplay = get("mac-display");
const anchorDisplay = get("anchor-display");
const offsetInput = get("layout-offset");
const sides = ["left", "right", "above", "below"];
let running = false;
let requested = false;
let deviceOptions = "";
let pending = false;
let saved = null;
let monitors = [];
let placement = null;
let frame = null;
let drag = null;
let pendingLayout = null;
let savingLayout = false;

function values() {
  return {
    side: side(),
    monitor: placement?.monitor ?? null,
    offset: placement?.offset ?? 0,
    device_bus: get("mac-device").value,
    ...manualSettings(),
  };
}

function manualSettings() {
  return {
    edge: get("edge").checked,
    file_clipboard: get("file-clipboard").checked,
    manual_peer: get("manual-peer").checked,
    ...Object.fromEntries(fields.map((id) => [id, get(id).value.trim()])),
  };
}

function macSize() {
  const config = saved ? JSON.parse(saved) : manualSettings();
  return {
    width: Math.min(16384, Math.max(320, Number(config.width) || 1728)),
    height: Math.min(16384, Math.max(320, Number(config.height) || 1117)),
  };
}

function attachedRect(monitor, edge, offset) {
  const mac = macSize();
  if (edge === "left" || edge === "right") {
    const x =
      edge === "left" ? monitor.x - mac.width : monitor.x + monitor.width;
    return { ...mac, x, y: monitor.y + offset };
  }
  const y =
    edge === "above" ? monitor.y - mac.height : monitor.y + monitor.height;
  return { ...mac, x: monitor.x + offset, y };
}

function overlaps(rect, other) {
  return (
    rect.x < other.x + other.width &&
    rect.x + rect.width > other.x &&
    rect.y < other.y + other.height &&
    rect.y + rect.height > other.y
  );
}

function snap(raw, restrictSide, restrictMonitor) {
  let best = null;
  for (const monitor of monitors) {
    if (restrictMonitor && monitor.id !== restrictMonitor) continue;
    for (const edge of sides) {
      if (restrictSide && edge !== restrictSide) continue;
      const horizontal = edge === "left" || edge === "right";
      const size = horizontal ? raw.height : raw.width;
      const span = horizontal ? monitor.height : monitor.width;
      const origin = horizontal ? monitor.y : monitor.x;
      const desired = (horizontal ? raw.y : raw.x) - origin;
      const offsets = [desired, 1 - size, span - 1];
      for (const other of monitors) {
        const start = horizontal ? other.y : other.x;
        offsets.push(
          start - origin - size,
          start - origin + (horizontal ? other.height : other.width),
        );
      }
      for (const value of offsets) {
        const offset = Math.min(
          span - 1,
          Math.max(1 - size, Math.round(value)),
        );
        const rect = attachedRect(monitor, edge, offset);
        if (monitors.some((other) => overlaps(rect, other))) continue;
        const distance = Math.hypot(raw.x - rect.x, raw.y - rect.y);
        if (!best || distance < best.distance)
          best = { monitor: monitor.id, side: edge, offset, rect, distance };
      }
    }
  }
  return best;
}

function initialPlacement() {
  const desired = side();
  const monitor = monitors.find((item) => item.primary) || monitors[0];
  if (!monitor) return null;
  const preferred =
    monitors.find((item) => item.id === placement?.monitor) || monitor;
  const raw = attachedRect(preferred, desired, placement?.offset ?? 0);
  return snap(raw, desired, preferred.id) || snap(raw, desired) || snap(raw);
}

function paint(element, rect) {
  element.style.left = frame.x + rect.x * frame.scale + "px";
  element.style.top = frame.y + rect.y * frame.scale + "px";
  element.style.width = rect.width * frame.scale + "px";
  element.style.height = rect.height * frame.scale + "px";
}

function preview() {
  if (!monitors.length || drag) return;
  const plan = initialPlacement();
  if (!plan) return;
  anchorDisplay.value = plan.monitor;
  offsetInput.value = plan.offset;
  stage.dataset.side = plan.side;
  const rects = [...monitors, plan.rect];
  const left = Math.min(...rects.map((r) => r.x));
  const right = Math.max(...rects.map((r) => r.x + r.width));
  const top = Math.min(...rects.map((r) => r.y));
  const bottom = Math.max(...rects.map((r) => r.y + r.height));
  const scale = Math.min(
    (stage.clientWidth - 36) / (right - left),
    (stage.clientHeight - 36) / (bottom - top),
  );
  frame = {
    scale,
    x: (stage.clientWidth - (right + left) * scale) / 2,
    y: (stage.clientHeight - (bottom + top) * scale) / 2,
    mac: plan.rect,
  };
  stage.querySelectorAll("[data-monitor]").forEach((tile) => {
    const monitor = monitors.find((item) => item.id === tile.dataset.monitor);
    if (monitor) paint(tile, monitor);
  });
  paint(macDisplay, plan.rect);
}

function setLayout(plan) {
  if (!plan) return;
  placement = { monitor: plan.monitor, offset: plan.offset };
  document.querySelector('[name="side"][value="' + plan.side + '"]').checked =
    true;
  preview();
  pendingLayout = { ...placement, side: plan.side };
  saveLayout();
}

async function saveLayout() {
  if (savingLayout) return;
  savingLayout = true;
  refreshControls();
  try {
    while (pendingLayout) {
      const layout = pendingLayout;
      pendingLayout = null;
      await api("layout", layout);
      get("feedback").textContent = "Display position saved.";
    }
  } catch (error) {
    get("feedback").textContent = error.message;
  } finally {
    savingLayout = false;
    refreshControls();
    if (pendingLayout) saveLayout();
  }
}

function loadDisplays(list) {
  monitors = list;
  list.forEach((monitor, index) => {
    const label = "Windows " + (index + 1);
    const tile = document.createElement("div");
    tile.className = "device desktop";
    tile.dataset.monitor = monitor.id;
    tile.textContent = label;
    stage.insertBefore(tile, macDisplay);
    anchorDisplay.add(new Option(label, monitor.id));
  });
}

macDisplay.addEventListener("pointerdown", (event) => {
  if (event.button !== 0 || drag || !frame) return;
  macDisplay.setPointerCapture(event.pointerId);
  drag = {
    id: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    rect: frame.mac,
    plan: null,
  };
});

macDisplay.addEventListener("pointermove", (event) => {
  if (!drag || event.pointerId !== drag.id) return;
  const dx = event.clientX - drag.x;
  const dy = event.clientY - drag.y;
  if (!drag.plan && Math.hypot(dx, dy) < 5) return;
  const raw = {
    ...drag.rect,
    x: drag.rect.x + dx / frame.scale,
    y: drag.rect.y + dy / frame.scale,
  };
  drag.plan = snap(raw);
  macDisplay.dataset.dragging = "";
  paint(macDisplay, raw);
  stage.querySelectorAll("[data-monitor]").forEach((tile) => {
    tile.toggleAttribute(
      "data-target",
      drag.plan?.monitor === tile.dataset.monitor,
    );
  });
});

function endDrag(event) {
  if (!drag || event.pointerId !== drag.id) return;
  const plan = event.type === "pointerup" ? drag.plan : null;
  drag = null;
  delete macDisplay.dataset.dragging;
  stage
    .querySelectorAll("[data-target]")
    .forEach((tile) => tile.removeAttribute("data-target"));
  if (plan) setLayout(plan);
  else preview();
}

for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
  macDisplay.addEventListener(event, endDrag);
}
new ResizeObserver(preview).observe(stage);

function choosePosition() {
  const monitor = monitors.find((item) => item.id === anchorDisplay.value);
  if (!monitor) return;
  const raw = attachedRect(monitor, side(), Number(offsetInput.value) || 0);
  const plan = snap(raw, side(), monitor.id) || snap(raw, side()) || snap(raw);
  setLayout(plan);
}
anchorDisplay.addEventListener("change", choosePosition);
offsetInput.addEventListener("change", choosePosition);

window.addEventListener("pywebviewready", () => {
  const api = window.pywebview.api;
  const maximize = get("window-maximize");
  const resize = get("window-resize");
  get("window-controls").hidden = false;
  resize.hidden = false;
  get("window-minimize").onclick = () => api.minimize();
  get("window-close").onclick = () => api.close();
  async function toggleMaximize() {
    const maximized = await api.toggle_maximize();
    maximize.dataset.maximized = String(maximized);
    const label = maximized ? "Restore" : "Maximize";
    maximize.title = label;
    maximize.setAttribute("aria-label", label);
    resize.hidden = maximized;
  }
  maximize.onclick = toggleMaximize;
  const titleBar = get("title-drag");
  const canDragTitle = (event) => !event.target.closest("button");
  let titleDrag = null;
  titleBar.addEventListener("pointerdown", (event) => {
    if (event.button === 0 && canDragTitle(event)) {
      titleDrag = { id: event.pointerId, x: event.clientX, y: event.clientY };
      titleBar.setPointerCapture(event.pointerId);
    }
  });
  titleBar.addEventListener("pointermove", (event) => {
    if (!titleDrag || titleDrag.id !== event.pointerId) return;
    if (!(event.buttons & 1)) {
      titleDrag = null;
      return;
    }
    if (
      Math.hypot(event.clientX - titleDrag.x, event.clientY - titleDrag.y) < 4
    )
      return;
    const { x, y } = titleDrag;
    titleDrag = null;
    api.drag_window(x, y);
  });
  titleBar.addEventListener("lostpointercapture", () => {
    titleDrag = null;
  });
  titleBar.ondblclick = (event) => {
    if (canDragTitle(event)) toggleMaximize();
  };
  let sizing = null;
  let frame = 0;
  resize.onpointerdown = (event) => {
    if (event.button !== 0) return;
    resize.setPointerCapture(event.pointerId);
    sizing = {
      x: event.screenX,
      y: event.screenY,
      width: window.innerWidth,
      height: window.innerHeight,
    };
  };
  resize.onpointermove = (event) => {
    if (!sizing) return;
    const width = sizing.width + event.screenX - sizing.x;
    const height = sizing.height + event.screenY - sizing.y;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => api.resize(width, height));
  };
  resize.onlostpointercapture = () => {
    sizing = null;
  };
});
function refreshControls() {
  const dirty = saved !== null && JSON.stringify(manualSettings()) !== saved;
  get("save").disabled = pending || savingLayout || !dirty;
  get("sharing").disabled = pending || savingLayout || saved === null;
  get("mac-device").disabled = pending || saved === null;
}
function update(state) {
  running = state.running;
  requested = state.requested;
  const chooser = get("mac-device");
  const options = JSON.stringify([state.devices, state.settings.device_bus]);
  if (options !== deviceOptions) {
    deviceOptions = options;
    chooser.replaceChildren(new Option("Automatic", ""));
    for (const device of state.devices) {
      const suffix =
        device.status === "Not shared" ? " · needs USB sharing" : "";
      chooser.add(
        new Option(device.name + " · USB " + device.bus + suffix, device.bus),
      );
    }
    const selected = state.settings.device_bus;
    if (selected && !state.devices.some((device) => device.bus === selected)) {
      chooser.add(new Option("USB " + selected + " · disconnected", selected));
    }
    chooser.value = selected;
  }
  const status = state.device.status;
  get("usb-state").dataset.good = String(running);
  let label = status === "Shared" ? "Mac connected" : status;
  if (state.phase === "sharing") label = "Sharing over USB";
  else if (state.phase === "connecting") label = "Connecting to Mac…";
  else if (state.phase === "waiting" && status === "Mac not detected")
    label = "Waiting for Mac";
  else if (state.phase === "waiting" && status === "Shared")
    label = state.error || "Reconnecting…";
  if (get("usb-state").textContent !== label)
    get("usb-state").textContent = label;
  get("sharing").textContent = requested ? "Stop sharing" : "Start sharing";
  get("sharing").dataset.running = String(requested);
}
async function api(path, body) {
  const headers = {
    "X-Local-Token": token,
    "Content-Type": "application/json",
  };
  const response = await fetch(
    "/api/" + path,
    body === undefined
      ? { headers }
      : { headers, method: "POST", body: JSON.stringify(body) },
  );
  const result = await response.json();
  if (!response.ok)
    throw new Error(result.error || "Settings are unavailable.");
  return result;
}
async function action(path, message) {
  pending = true;
  refreshControls();
  try {
    const config = values();
    if (path !== "stop" && config.manual_peer && (!config.ip || !config.mac)) {
      get("connection").open = true;
      get(config.ip ? "mac" : "ip").focus();
      throw new Error("Enter the Mac’s USB network addresses first.");
    }
    const state = await api(path, config);
    if (path !== "stop") {
      saved = JSON.stringify(manualSettings());
      preview();
    }
    get("feedback").textContent = message;
    update(state);
  } catch (error) {
    get("feedback").textContent = error.message;
  } finally {
    pending = false;
    refreshControls();
  }
}
document
  .querySelectorAll("[name=side]")
  .forEach((input) => input.addEventListener("change", choosePosition));
document.addEventListener("input", refreshControls);
get("sharing").onclick = () => action(requested ? "stop" : "start", "");
get("mac-device").onchange = async (event) => {
  pending = true;
  refreshControls();
  try {
    update(await api("device", { bus: event.target.value }));
  } catch (error) {
    get("feedback").textContent = error.message;
    deviceOptions = "";
    update(await api("state"));
  } finally {
    pending = false;
    refreshControls();
  }
};
function showManualAddresses() {
  document.querySelectorAll(".manual-address").forEach((label) => {
    label.hidden = !get("manual-peer").checked;
  });
}
get("manual-peer").onchange = showManualAddresses;
get("save").onclick = () =>
  action(
    "settings",
    running ? "Saved. Restart sharing to apply." : "Settings saved.",
  );
api("state")
  .then((state) => {
    for (const id of fields) get(id).value = state.settings[id];
    document.querySelector(
      "[name=side][value=" + state.settings.side + "]",
    ).checked = true;
    get("edge").checked = state.settings.edge;
    get("file-clipboard").checked = state.settings.file_clipboard;
    get("manual-peer").checked = state.settings.manual_peer;
    showManualAddresses();
    placement = state.settings.monitor
      ? { monitor: state.settings.monitor, offset: state.settings.offset }
      : null;
    loadDisplays(state.displays);
    saved = JSON.stringify(manualSettings());
    preview();
    update(state);
    refreshControls();
  })
  .catch((error) => {
    get("feedback").textContent = error.message;
  });
setInterval(() => {
  if (!pending)
    api("state")
      .then((state) => {
        if (!pending) update(state);
      })
      .catch(() => {});
}, 1400);
