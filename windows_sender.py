import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import ipaddress
import json
from pathlib import Path
import queue
import secrets
import threading
import time
import tkinter as tk

from pynput import keyboard, mouse
from display_layout import MonitorInfo, displays, valid_placement

parser = argparse.ArgumentParser(description="Share Windows input with the Mac over USB-C.")
parser.add_argument("--bus", required=True)
parser.add_argument("--mac-address")
parser.add_argument("--mac-ip")
parser.add_argument("--discover", action="store_true")
parser.add_argument("--mac-width", type=int, default=1728)
parser.add_argument("--mac-height", type=int, default=1117)
parser.add_argument("--hotkey-only", action="store_true")
parser.add_argument("--side", choices=("left", "right", "above", "below"), default="right")
parser.add_argument("--monitor")
parser.add_argument("--offset", type=int, default=0)
parser.add_argument("--stop-file", type=Path)
parser.add_argument("--layout-file", type=Path)
parser.add_argument("--probe", action="store_true", help="Send a one-pixel cursor move.")
args = parser.parse_args()
if not args.discover:
    if not args.mac_address or not args.mac_ip:
        parser.error("--mac-address and --mac-ip are required to share input")
    key = base64.b64decode((Path.home() / ".usb-input-share-key").read_text().strip(), validate=True)
    if len(key) != 32:
        raise SystemExit("Invalid pairing key")

import socket,struct
s=socket.create_connection(("127.0.0.1",3240),4)
def read(n):
    r=bytearray()
    while len(r)<n:
        b=s.recv(n-len(r))
        if not b: raise RuntimeError("USB/IP connection closed")
        r.extend(b)
    return bytes(r)
s.sendall(struct.pack("!HHI32s",0x111,0x8003,0,args.bus.encode("ascii")))
v,c,status=struct.unpack("!HHI",read(8))
if status: raise RuntimeError(f"USB/IP import status {status}")
info=read(312)
bus,device,speed=struct.unpack_from("!III",info,288)
print("Attached:",bus,device,speed)
seq=0
def urb(ep,read_dir,payload=b"",length=0,setup=b"\0"*8):
    global seq
    seq+=1
    s.sendall(struct.pack("!10I8s",1,seq,(bus<<16)|device,read_dir,ep,0,length if read_dir else len(payload),0,0,0,setup)+payload)
    cmd,reply,_,_,_,st,actual,*_=struct.unpack("!5Ii4I8s",read(48))
    if cmd!=3 or reply!=seq: raise RuntimeError((cmd,reply,seq))
    data=read(actual) if read_dir and actual else b""
    return st,data
def ctrl(t,r,v,i,n=0,p=b""):
    return urb(0,int(bool(t&128)),p,n,struct.pack("<BBHHH",t,r,v,i,n or len(p)))

def check_control(*request):
    status, data = ctrl(*request)
    if status:
        raise OSError(f"USB control transfer failed: {status}")
    return data

check_control(0, 9, 1, 0)
check_control(0xa1, 0x80, 0, 0, 28)
check_control(1, 11, 1, 1)

if args.discover:
    print("USB interface active. Run ifconfig on the Mac. Press Enter here when done.", flush=True)
    try:
        input()
    finally:
        s.close()
    raise SystemExit(0)

source_ip = ipaddress.IPv6Address("fe80::1234").packed
target_ip = ipaddress.IPv6Address(args.mac_ip).packed
ethernet = bytes.fromhex(args.mac_address.replace(":", "") + "02000000123486dd")
sequence = secrets.randbits(62)

def checksum(raw):
    if len(raw) % 2:
        raw += b"\0"
    accumulator = sum(struct.unpack(f"!{len(raw) // 2}H", raw))
    while accumulator >> 16:
        accumulator = (accumulator & 65535) + (accumulator >> 16)
    return (~accumulator) & 65535 or 65535

def send(kind, a=0, b=0):
    global sequence
    sequence += 1
    body = f"{time.time():.3f} {sequence} {kind} {a} {b}".encode("ascii")
    payload = body + hmac.digest(key, body, hashlib.sha256)
    destination = 45557 if kind == "v" else 45555
    datagram = struct.pack("!HHHH", 45556, destination, 8 + len(payload), 0) + payload
    header = source_ip + target_ip + struct.pack("!I3xB", len(datagram), 17)
    datagram = datagram[:6] + struct.pack("!H", checksum(header + datagram)) + datagram[8:]
    frame = ethernet + struct.pack("!IHBB", 6 << 28, len(datagram), 17, 64) + source_ip + target_ip + datagram
    ntb = struct.pack("<4sHHHH", b"NCMH", 12, sequence & 65535, 28 + len(frame), 12)
    ntb += struct.pack("<4sHHHHHH", b"NCM0", 16, 0, 28, len(frame), 0, 0) + frame
    status, _ = urb(1, 0, ntb)
    if status:
        raise OSError(f"USB input transfer failed: {status}")

if args.probe:
    time.sleep(2)
    send("m", 1, 0)
    s.close()
    raise SystemExit(0)

# Windows virtual-key codes to macOS ANSI virtual key codes.
keycodes = dict(zip(range(65, 91), [
    0, 11, 8, 2, 14, 3, 5, 4, 34, 38, 40, 37, 46,
    45, 31, 35, 12, 15, 1, 17, 32, 9, 13, 7, 16, 6]))
keycodes.update(zip(range(48, 58), [29, 18, 19, 20, 21, 23, 22, 26, 28, 25]))
keycodes.update(zip(range(112, 123), [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103]))
keycodes.update({
    8: 51, 9: 48, 13: 36, 20: 57, 27: 53, 32: 49,
    33: 116, 34: 121, 35: 119, 36: 115, 37: 123, 38: 126, 39: 124, 40: 125,
    45: 114, 46: 117, 91: 55, 92: 54, 160: 56, 161: 60, 162: 59,
    163: 62, 164: 58, 165: 61, 186: 41, 187: 24, 188: 43, 189: 27,
    190: 47, 191: 44, 192: 50, 219: 33, 220: 42, 221: 30, 222: 39,
})
button_messages = {513: (0, 1), 514: (0, 0), 516: (1, 1), 517: (1, 0), 519: (2, 1), 520: (2, 0)}
events = queue.Queue(maxsize=512)
remote = False
toggle_down = False
failed = threading.Event()
cursor = mouse.Controller()
user32 = ctypes.windll.user32
user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
monitor_for_point = user32.MonitorFromPoint
monitor_for_point.argtypes = [wintypes.POINT, wintypes.DWORD]
monitor_for_point.restype = wintypes.HANDLE


user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]


def monitor_bounds(x, y):
    monitor = monitor_for_point(wintypes.POINT(x, y), 2)
    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise ctypes.WinError()
    return info.bounds


def clamp(value, maximum):
    return min(maximum - 1, max(0, value))


anchor = cursor.position
entry_monitor = None
mac_x, mac_y = 0, 0
last_mac_position = None
last_windows_position = None
edge_ready_at = 0.0
last_windows_point = anchor
held_buttons = set()
switch_lock = threading.RLock()

def apply_layout(side, monitor_id, offset):
    global horizontal, positive, entry_code, placement
    monitor = None
    if monitor_id:
        monitors = displays()
        monitor = next((item for item in monitors if item["id"] == monitor_id), None)
        if not monitor or not valid_placement(monitors, monitor, side, offset,
                                              args.mac_width, args.mac_height):
            raise ValueError("The saved Mac arrangement no longer fits the connected displays.")
    args.side, args.offset = side, offset
    horizontal = side in ("left", "right")
    positive = side in ("right", "below")
    entry_code = {"right": 1, "left": 2, "below": 3, "above": 4}[side]
    placement = monitor


apply_layout(args.side, args.monitor, args.offset)


def placement_bounds():
    x, y = placement["x"], placement["y"]
    return wintypes.RECT(x, y, x + placement["width"], y + placement["height"])


def shared_edge_contains(coordinate, mac_span, windows_span, offset):
    return max(0, offset) <= coordinate < min(windows_span, offset + mac_span)

def enqueue(kind, a=0, b=0):
    try:
        events.put_nowait((kind, a, b))
    except queue.Full:
        failed.set()


def enter_mac(x, y, monitor, *, via_hotkey=False):
    global remote, anchor, entry_monitor, mac_x, mac_y, edge_ready_at, last_windows_position
    last_windows_position = (x, y)
    entry_monitor = monitor
    mac_x = clamp(round((x - monitor.left) * args.mac_width /
                        (monitor.right - monitor.left)), args.mac_width)
    mac_y = clamp(round((y - monitor.top) * args.mac_height /
                        (monitor.bottom - monitor.top)), args.mac_height)
    if placement:
        mac_x = clamp(x - monitor.left - args.offset, args.mac_width)
        mac_y = clamp(y - monitor.top - args.offset, args.mac_height)
    if horizontal:
        mac_x = 1 if positive else args.mac_width - 2
    else:
        mac_y = 1 if positive else args.mac_height - 2
    anchor = ((monitor.left + monitor.right) // 2, (monitor.top + monitor.bottom) // 2)
    edge_ready_at = time.monotonic() + 0.2
    if via_hotkey and last_mac_position is not None:
        mac_x, mac_y = last_mac_position
        enqueue("v", 5, (mac_x << 16) | mac_y)
    else:
        enqueue("v", entry_code, mac_y if horizontal else mac_x)
    remote = True
    cursor.position = anchor
    print("Mac input active", flush=True)


def leave_mac(*, via_hotkey=False):
    global remote, edge_ready_at, last_windows_point, last_mac_position
    last_mac_position = (mac_x, mac_y)
    enqueue("v", 0)
    enqueue("r")
    held_buttons.clear()
    remote = False
    edge_ready_at = time.monotonic() + 0.2
    height = entry_monitor.bottom - entry_monitor.top
    width = entry_monitor.right - entry_monitor.left
    y = entry_monitor.top + clamp(round(mac_y * height / args.mac_height), height)
    x = entry_monitor.left + clamp(round(mac_x * width / args.mac_width), width)
    if placement:
        x = entry_monitor.left + clamp(mac_x + args.offset, width)
        y = entry_monitor.top + clamp(mac_y + args.offset, height)
    if horizontal:
        x = entry_monitor.right - 3 if positive else entry_monitor.left + 3
    else:
        y = entry_monitor.bottom - 3 if positive else entry_monitor.top + 3
    last_windows_point = last_windows_position if via_hotkey else (x, y)
    cursor.position = last_windows_point
    print("Windows input active", flush=True)


def key_filter(message, info):
    global toggle_down
    if failed.is_set():
        return False
    pressed = message in (0x100, 0x104)
    if info.vkCode == 123:
        if pressed and not toggle_down:
            with switch_lock:
                if remote:
                    leave_mac(via_hotkey=True)
                else:
                    x, y = cursor.position
                    enter_mac(x, y, placement_bounds() if placement else monitor_bounds(x, y),
                              via_hotkey=True)
        toggle_down = pressed
        keyboard_listener.suppress_event()
    if remote:
        code = keycodes.get(info.vkCode)
        if code is not None:
            enqueue("k", code, int(pressed))
        keyboard_listener.suppress_event()
    return False

def mouse_filter(message, info):
    global mac_x, mac_y, last_windows_point
    if failed.is_set():
        return False
    with switch_lock:
        x, y = info.pt.x, info.pt.y
        can_switch = not args.hotkey_only and time.monotonic() >= edge_ready_at
        if not remote:
            if message != 512:
                return False
            previous_x, previous_y = last_windows_point
            last_windows_point = (x, y)
            axis_delta = x - previous_x if horizontal else y - previous_y
            cross_delta = y - previous_y if horizontal else x - previous_x
            moving_away = axis_delta < 0 if positive else axis_delta > 0
            if not can_switch or moving_away or (axis_delta == 0 and cross_delta != 0):
                return False
            monitor = monitor_bounds(x, y)
            start = user32.GetSystemMetrics(76 if horizontal else 77)
            end = start + user32.GetSystemMetrics(78 if horizontal else 79)
            lower, upper = ((monitor.left, monitor.right) if horizontal
                            else (monitor.top, monitor.bottom))
            position = x if horizontal else y
            on_edge = (upper == end and position >= upper - 1 if positive
                       else lower == start and position <= lower)
            if placement:
                target = placement_bounds()
                matches = (monitor.left, monitor.top, monitor.right, monitor.bottom) == (
                    target.left, target.top, target.right, target.bottom)
                cross = y - target.top if horizontal else x - target.left
                windows_span = placement["height" if horizontal else "width"]
                mac_span = args.mac_height if horizontal else args.mac_width
                on_edge = (matches and (position >= upper - 1 if positive else position <= lower)
                           and shared_edge_contains(cross, mac_span, windows_span, args.offset))
            if (not on_edge or
                    any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (1, 2, 4))):
                return False
            enter_mac(x, y, monitor)
        elif message == 512:
            dx, dy = x - anchor[0], y - anchor[1]
            position, span = ((mac_x + dx, args.mac_width) if horizontal
                              else (mac_y + dy, args.mac_height))
            crossed_edge = position < 0 if positive else position >= span
            if placement:
                mac_cross, mac_span, windows_span = (
                    (mac_y + dy, args.mac_height, placement["height"]) if horizontal
                    else (mac_x + dx, args.mac_width, placement["width"]))
                crossed_edge = crossed_edge and shared_edge_contains(
                    clamp(mac_cross, mac_span) + args.offset, mac_span, windows_span, args.offset)
            if can_switch and not held_buttons and crossed_edge:
                mac_x = clamp(mac_x + dx, args.mac_width)
                mac_y = clamp(mac_y + dy, args.mac_height)
                leave_mac()
            elif dx or dy:
                mac_x = clamp(mac_x + dx, args.mac_width)
                mac_y = clamp(mac_y + dy, args.mac_height)
                enqueue("m", dx, dy)
        elif message in button_messages:
            button, down = button_messages[message]
            if down:
                held_buttons.add(button)
            else:
                held_buttons.discard(button)
            enqueue("b", button, down)
        elif message in (522, 526):
            steps = ctypes.c_int16(info.mouseData >> 16).value // 120
            enqueue("s", steps if message == 526 else 0, steps if message == 522 else 0)
    mouse_listener.suppress_event()

keyboard_listener = keyboard.Listener(win32_event_filter=key_filter)
mouse_listener = mouse.Listener(win32_event_filter=mouse_filter)
cursor_cover = tk.Tk()
cursor_cover.withdraw()
cursor_cover.overrideredirect(True)
cursor_cover.attributes("-topmost", True)
cursor_cover.attributes("-alpha", 0.01)
cursor_cover.configure(cursor="none")
cursor_cover.update_idletasks()
window_id = int(cursor_cover.wm_frame(), 0)
extended_style = -20
user32.SetWindowLongW(window_id, extended_style,
                      user32.GetWindowLongW(window_id, extended_style) | 0x08000080)
cover_visible = False
try:
    keyboard_listener.start()
    mouse_listener.start()
    print(f"Mac is on the {args.side}. F12 toggles control.", flush=True)
    heartbeat_at = 0.0
    stop_check_at = 0.0
    layout_revision = None
    while not failed.is_set():
        if time.monotonic() >= stop_check_at:
            if args.stop_file and args.stop_file.exists():
                break
            if args.layout_file and not remote and args.layout_file.exists():
                with switch_lock:
                    if not remote:
                        try:
                            revision = args.layout_file.read_text(encoding="utf-8")
                            if revision != layout_revision:
                                layout = json.loads(revision)
                                apply_layout(layout["side"], layout["monitor"], layout["offset"])
                                layout_revision = revision
                                print(f"Display position applied: {args.side}, offset {args.offset}", flush=True)
                        except (OSError, ValueError) as error:
                            print(f"Display position could not be applied: {error}", flush=True)
            stop_check_at = time.monotonic() + 0.2
        active = remote
        if active != cover_visible:
            if active:
                x, y = anchor
                cursor_cover.geometry(f"8x8{x - 4:+d}{y - 4:+d}")
                cursor_cover.deiconify()
            else:
                cursor_cover.withdraw()
            cover_visible = active
        cursor_cover.update()
        try:
            event = events.get(timeout=0.01)
        except queue.Empty:
            if active and time.monotonic() >= heartbeat_at:
                send("h")
                heartbeat_at = time.monotonic() + 0.2
        else:
            send(*event)
finally:
    failed.set()
    keyboard_listener.stop()
    mouse_listener.stop()
    cursor_cover.destroy()
    try:
        send("r")
    except OSError:
        pass
    s.close()
