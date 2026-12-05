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
            "monitor": None, "offset": 0, "file_clipboard": False}
SECRET = secrets.token_urlsafe()
worker = None
worker_dimensions = None
last_error = ""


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
    ip = ipaddress.IPv6Address(data["ip"])
    mac = data["mac"].lower()
    if not ip.is_link_local or ip.scope_id or not re.fullmatch(r"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}", mac):
        raise ValueError("Enter the Mac’s link-local IPv6 address and Ethernet address.")
    width, height = int(data["width"]), int(data["height"])
    if not all(320 <= size <= 16384 for size in (width, height)):
        raise ValueError("Enter display dimensions between 320 and 16,384.")
    return {"edge": data["edge"], "ip": str(ip), "mac": mac, "width": width, "height": height,
            "file_clipboard": data.get("file_clipboard") is True,
            **validate_layout(data, width, height)}


def find_device():
    fallback = Path(os.environ.get("ProgramFiles", "")) / "usbipd-win" / "usbipd.exe"
    executable = shutil.which("usbipd") or (str(fallback) if fallback.is_file() else "")
    if not executable:
        return {"status": "usbipd-win required"}
    output = subprocess.check_output([executable, "list"], text=True, errors="replace",
                                     stderr=subprocess.DEVNULL, timeout=4,
                                     creationflags=subprocess.CREATE_NO_WINDOW)
    match = re.search(r"^\s*(\d+-\d+)\s+05ac:1902\s+.+?\s+(Not shared|Shared|Attached)\s*$",
                      output, re.MULTILINE | re.IGNORECASE)
    if not match:
        return {"status": "Mac not detected"}
    bus, state = match.groups()
    return {"bus": bus, "status": state}


def state():
    global last_error
    running = worker is not None and worker.poll() is None
    if worker is not None and worker.poll():
        last_error = worker_log.read_text(encoding="utf-8", errors="replace").strip().split("\n")[-1]
    return {"settings": read_settings(), "displays": displays(), "device": find_device(),
            "running": running, "error": last_error}


def start(settings):
    global worker, worker_dimensions, last_error
    if worker is not None and worker.poll() is None:
        raise ValueError("Stop sharing before changing its configuration.")
    device = find_device()
    for _ in range(8):
        if device["status"] not in ("Attached", "Mac not detected"):
            break
        time.sleep(0.2)
        device = find_device()
    if device["status"] != "Shared":
        raise ValueError("The Mac must be connected and shared with usbipd before starting.")
    entry = [sys.executable, "--sender"] if getattr(sys, "frozen", False) else [
        sys.executable, "-u", str(ROOT / "windows_sender.py")]
    args = [*entry, "--bus", device["bus"],
            "--mac-ip", settings["ip"], "--mac-address", settings["mac"], "--side", settings["side"],
            "--mac-width", str(settings["width"]), "--mac-height", str(settings["height"]),
            "--stop-file", str(stop_file), "--layout-file", str(layout_file)]
    if not settings["edge"]:
        args.append("--hotkey-only")
    if settings["file_clipboard"]:
        args.append("--file-clipboard")
    if settings["monitor"]:
        args.extend(["--monitor", settings["monitor"], "--offset", str(settings["offset"])])
    stop_file.unlink(missing_ok=True)
    layout_file.unlink(missing_ok=True)
    last_error = ""
    with worker_log.open("w", encoding="utf-8") as log:
        worker = subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT)
    worker_dimensions = (settings["width"], settings["height"])


def stop():
    if worker is not None and worker.poll() is None:
        stop_file.touch()
        try:
            worker.wait(timeout=6)
        except subprocess.TimeoutExpired:
            worker.terminate()
            worker.wait(timeout=3)
        for _ in range(10):
            if find_device()["status"] != "Attached":
                break
            time.sleep(0.15)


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
            if self.path not in ("/api/layout", "/api/settings", "/api/start"):
                self.send_error(404)
                return
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                raise ValueError("Invalid settings request.")
            data = json.loads(self.rfile.read(size))
            if self.path == "/api/layout":
                saved = read_settings()
                layout = validate_layout(data, saved["width"], saved["height"])
                active = worker is not None and worker.poll() is None
                if active and worker_dimensions != (saved["width"], saved["height"]):
                    validate_layout(layout, *worker_dimensions)
                write_json(CONFIG, saved | layout)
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
    global stop_file, layout_file, worker_log, host, origin
    stop_file = Path(temporary) / "stop"
    layout_file = Path(temporary) / "layout.json"
    worker_log = Path(temporary) / "worker.log"
    server = HTTPServer(("127.0.0.1", 0), Handler)
    host = f"127.0.0.1:{server.server_port}"
    origin = f"http://{host}"
    return server, origin
