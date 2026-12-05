const token = document.querySelector("meta[name=local-token]").content;
const get = (id) => document.getElementById(id);
const fields = ["ip", "mac", "width", "height"];
let running = false;
let pending = false;
let saved = null;
const side = () => document.querySelector("[name=side]:checked").value;

function values() {
  return {
    side: side(),
    edge: get("edge").checked,
    ...Object.fromEntries(fields.map((id) => [id, get(id).value.trim()])),
  };
}
function preview() {
  get("stage").dataset.side = side();
}

const macDisplay = get("mac-display");
const stage = get("stage");
let drag = null;

function dropSide(event) {
  const desktop = stage.querySelector(".desktop").getBoundingClientRect();
  const x = event.clientX - (desktop.left + desktop.width / 2);
  const y = event.clientY - (desktop.top + desktop.height / 2);
  if (Math.max(Math.abs(x), Math.abs(y)) < 20) return side();
  return Math.abs(x) >= Math.abs(y)
    ? x < 0
      ? "left"
      : "right"
    : y < 0
      ? "above"
      : "below";
}

macDisplay.addEventListener("pointerdown", (event) => {
  if (event.button !== 0 || drag) return;
  macDisplay.setPointerCapture(event.pointerId);
  drag = {
    id: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    moved: false,
  };
});

macDisplay.addEventListener("pointermove", (event) => {
  if (!drag || event.pointerId !== drag.id) return;
  const dx = event.clientX - drag.x;
  const dy = event.clientY - drag.y;
  if (!drag.moved && Math.hypot(dx, dy) < 5) return;
  drag.moved = true;
  macDisplay.dataset.dragging = "";
  macDisplay.style.transform = "translate(" + dx + "px, " + dy + "px)";
  stage.dataset.drop = dropSide(event);
});

function endDrag(event) {
  if (!drag || event.pointerId !== drag.id) return;
  if (drag.moved && event.type === "pointerup") {
    document.querySelector(
      '[name="side"][value="' + dropSide(event) + '"]',
    ).checked = true;
    preview();
    refreshControls();
  }
  drag = null;
  delete macDisplay.dataset.dragging;
  delete stage.dataset.drop;
  macDisplay.style.removeProperty("transform");
}
for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
  macDisplay.addEventListener(event, endDrag);
}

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
  get("title-drag").ondblclick = toggleMaximize;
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
  const dirty = saved !== null && JSON.stringify(values()) !== saved;
  get("save").disabled = pending || !dirty;
  get("sharing").disabled = pending || saved === null;
}
function update(state) {
  running = state.running;
  const status = state.device.status;
  get("usb-state").dataset.good = String(
    status === "Shared" || status === "Attached",
  );
  const label = running
    ? "Sharing over USB"
    : status === "Shared"
      ? "Mac connected"
      : status;
  if (get("usb-state").textContent !== label)
    get("usb-state").textContent = label;
  get("sharing").textContent = running ? "Stop sharing" : "Start sharing";
  get("sharing").dataset.running = String(running);
  if (state.error) get("feedback").textContent = state.error;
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
    if (path !== "stop" && (!config.ip || !config.mac)) {
      get("connection").open = true;
      get(config.ip ? "mac" : "ip").focus();
      throw new Error("Enter the Mac’s USB network addresses first.");
    }
    const state = await api(path, config);
    if (path !== "stop") saved = JSON.stringify(config);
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
  .forEach((input) => input.addEventListener("change", preview));
document.addEventListener("input", refreshControls);
get("sharing").onclick = () => action(running ? "stop" : "start", "");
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
    saved = JSON.stringify(values());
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
}, 3500);
