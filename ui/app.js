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
