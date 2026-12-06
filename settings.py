"""Run the local Windows settings panel."""

import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from display_layout import displays, valid_placement

ROOT = Path(__file__).resolve().parent
CONFIG = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "USB Input Share" / "settings.json"
DEFAULTS = {"side": "right", "edge": True, "ip": "", "mac": "", "width": 1728, "height": 1117,
            "monitor": None, "offset": 0, "file_clipboard": False, "device_bus": "", "manual_peer": False}
SECRET = secrets.token_urlsafe()
worker = None
worker_dimensions = None
requested = None
retry_at = 0.0
connected_bus = ""
known_devices = {}


def read_settings():
    if CONFIG.exists():
        return DEFAULTS | json.loads(CONFIG.read_text(encoding="utf-8"))
    return DEFAULTS.copy()


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, indent=2), encoding="utf-8")
    pending.replace(path)


def validate_layout(data, width, height):
    side = data["side"]
    if side not in ("left", "right", "above", "below"):
        raise ValueError("Choose a display side.")
    monitor_id = data.get("monitor")
    offset = int(data.get("offset", 0))
    if monitor_id is not None:
        monitors = displays()
        monitor = next((item for item in monitors if item["id"] == monitor_id), None)
        if not monitor or not valid_placement(monitors, monitor, side, offset, width, height):
            raise ValueError("Place the Mac against an exposed Windows display edge.")
    return {"side": side, "monitor": monitor_id, "offset": offset}


def validate(data):
    if not isinstance(data["edge"], bool):
        raise ValueError("Choose a handoff mode.")
    ip, mac = data.get("ip", ""), data.get("mac", "").lower()
    manual_peer = data.get("manual_peer") is True
    if manual_peer:
        address = ipaddress.IPv6Address(ip)
        if not address.is_link_local or address.scope_id or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
            raise ValueError("Enter the Mac’s link-local IPv6 address and Ethernet address.")
        ip = str(address)
    width, height = int(data["width"]), int(data["height"])
    if not all(320 <= size <= 16384 for size in (width, height)):
        raise ValueError("Enter display dimensions between 320 and 16,384.")
    return {"edge": data["edge"], "ip": ip, "mac": mac, "width": width, "height": height,
            "file_clipboard": data.get("file_clipboard") is True,
            "manual_peer": manual_peer, "device_bus": valid_bus(data.get("device_bus", "")),
            **validate_layout(data, width, height)}


def valid_bus(bus):
    if not isinstance(bus, str) or (bus and not re.fullmatch(r"\d+-\d+(?:\.\d+)*", bus)):
        raise ValueError("Select a connected Mac.")
    return bus


def find_devices():
    fallback = Path(os.environ.get("ProgramFiles", "")) / "usbipd-win" / "usbipd.exe"
    executable = shutil.which("usbipd") or (str(fallback) if fallback.is_file() else "")
    if not executable:
        return None
    output = subprocess.check_output([executable, "list"], text=True, errors="replace",
                                     stderr=subprocess.DEVNULL, timeout=4,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
    matches = re.findall(r"^\s*(\d+-\d+(?:\.\d+)*)\s+05ac:1902\s+.+?\s+(Not shared|Shared|Attached)\s*$",
                         output, re.MULTILINE | re.IGNORECASE)
    return [{"bus": bus, "status": status, "name": known_devices.get(bus, "Mac")}
            for bus, status in matches]


def selected_device(devices, bus):
    if devices is None:
        return {"status": "usbipd-win required"}
    for device in devices:
        if device["bus"] == bus or (not bus and len(devices) == 1):
            return device
    if bus or not devices:
        return {"status": "Mac not detected"}
    return {"status": "Select a Mac"}


def state():
    settings = read_settings()
    alive = worker is not None and worker.poll() is None
    ready = alive and ready_file.exists()
    if ready:
        known_devices[connected_bus] = json.loads(ready_file.read_text(encoding="utf-8"))["name"]
    devices = find_devices()
    device = selected_device(devices, (requested or settings)["device_bus"])
    phase = ("sharing" if ready else "connecting" if alive else
             "waiting" if requested else "stopped")
    error = ""
    if phase == "waiting" and device["status"] == "Shared" and worker and worker.poll() == 2:
        error = "Open the Views receiver on the Mac"
    return {"settings": settings, "displays": displays(), "device": device, "devices": devices or [],
            "running": ready, "requested": requested is not None, "phase": phase, "error": error}


def start(settings):
    global requested, retry_at
    if worker is not None and worker.poll() is None:
        raise ValueError("Stop sharing before changing its configuration.")
    requested = settings
    retry_at = 0
    reconnect()


def reconnect():
    global worker, worker_dimensions, retry_at, connected_bus
    if requested is None or (worker is not None and worker.poll() is None) or time.monotonic() < retry_at:
        return
    retry_at = time.monotonic() + 2
    settings = requested
    device = selected_device(find_devices(), settings["device_bus"])
    if device["status"] != "Shared":
        return
    entry = [sys.executable, "--sender"] if getattr(sys, "frozen", False) else [
        sys.executable, "-u", str(ROOT / "windows_sender.py")]
    args = [*entry, "--bus", device["bus"], "--side", settings["side"],
            "--mac-width", str(settings["width"]), "--mac-height", str(settings["height"]),
            "--stop-file", str(stop_file), "--layout-file", str(layout_file),
            "--ready-file", str(ready_file)]
    if settings["manual_peer"]:
        args.extend(["--mac-ip", settings["ip"], "--mac-address", settings["mac"]])
    else:
        args.append("--auto-peer")
    if not settings["edge"]:
        args.append("--hotkey-only")
    if settings["file_clipboard"]:
        args.append("--file-clipboard")
    if settings["monitor"]:
        args.extend(["--monitor", settings["monitor"], "--offset", str(settings["offset"])])
    stop_file.unlink(missing_ok=True)
    layout_file.unlink(missing_ok=True)
    ready_file.unlink(missing_ok=True)
    connected_bus = device["bus"]
    with worker_log.open("w", encoding="utf-8") as log:
        worker = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
    worker_dimensions = (settings["width"], settings["height"])


def stop():
    global requested
    requested = None
    if worker is not None and worker.poll() is None:
        stop_file.touch()
        try:
            worker.wait(timeout=6)
        except subprocess.TimeoutExpired:
            worker.terminate()
            worker.wait(timeout=3)
        ready_file.unlink(missing_ok=True)


class SettingsServer(HTTPServer):
    def service_actions(self):
        try:
            reconnect()
        except (OSError, subprocess.SubprocessError):
            pass


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def reply(self, payload, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def json(self, data, status=200):
        self.reply(json.dumps(data).encode(), status=status)

    def do_GET(self):
        if self.headers.get("Host") != host:
            self.send_error(403)
            return
        if self.path == "/":
            html = (ROOT / "ui/index.html").read_text(encoding="utf-8").replace("SESSION_TOKEN", SECRET)
            self.reply(html.encode(), "text/html; charset=utf-8")
        elif self.path in ("/style.css", "/app.js", "/views.png"):
            kind = {"/style.css": "text/css", "/app.js": "text/javascript",
                    "/views.png": "image/png"}[self.path]
            self.reply((ROOT / "ui" / self.path[1:]).read_bytes(), kind)
        elif self.path == "/api/state" and self.headers.get("X-Local-Token") == SECRET:
            try:
                self.json(state())
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                self.json({"error": str(error)}, 503)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.headers.get("Host") != host or self.headers.get("Origin") != origin or self.headers.get("X-Local-Token") != SECRET:
            self.send_error(403)
            return
        try:
            if self.path == "/api/stop":
                stop()
                self.json(state())
                return
            if self.path not in ("/api/device", "/api/layout", "/api/settings", "/api/start"):
                self.send_error(404)
                return
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                raise ValueError("Invalid settings request.")
            data = json.loads(self.rfile.read(size))
            if self.path == "/api/device":
                bus = valid_bus(data["bus"])
                saved = read_settings() | {"device_bus": bus}
                active_settings = requested | {"device_bus": bus} if requested else None
                write_json(CONFIG, saved)
                if active_settings:
                    stop()
                    start(active_settings)
                self.json(state())
                return
            if self.path == "/api/layout":
                saved = read_settings()
                layout = validate_layout(data, saved["width"], saved["height"])
                active = worker is not None and worker.poll() is None
                if active and worker_dimensions != (saved["width"], saved["height"]):
                    validate_layout(layout, *worker_dimensions)
                write_json(CONFIG, saved | layout)
                if requested is not None:
                    requested.update(layout)
                if active:
                    write_json(layout_file, layout)
                self.json({"layout": layout})
                return
            settings = validate(data)
            write_json(CONFIG, settings)
            if self.path == "/api/start":
                start(settings)
            self.json(state())
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as error:
            self.json({"error": str(error)}, 400)


def create_server(temporary):
    global stop_file, layout_file, worker_log, ready_file, host, origin
    stop_file = Path(temporary) / "stop"
    layout_file = Path(temporary) / "layout.json"
    worker_log = Path(temporary) / "worker.log"
    ready_file = Path(temporary) / "ready.json"
    server = SettingsServer(("127.0.0.1", 0), Handler)
    host = f"127.0.0.1:{server.server_port}"
    origin = f"http://{host}"
    return server, origin
