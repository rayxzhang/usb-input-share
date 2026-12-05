import base64
import ctypes as ct
import hashlib
import hmac
from pathlib import Path
import socket
import time

core = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
foundation = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
foundation.CFStringCreateWithCString.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_uint32]
foundation.CFStringCreateWithCString.restype = ct.c_void_p
foundation.CFRelease.argtypes = [ct.c_void_p]
core.CGSSetConnectionProperty.argtypes = [ct.c_int, ct.c_int, ct.c_void_p, ct.c_void_p]
core.CGEventSourceCounterForEventType.argtypes = [ct.c_int, ct.c_uint]
core.CGEventSourceCounterForEventType.restype = ct.c_uint32


class Point(ct.Structure):
    _fields_ = [("x", ct.c_double), ("y", ct.c_double)]


core.CGWarpMouseCursorPosition.argtypes = [Point]
core.CGMainDisplayID.restype = ct.c_uint32


class Bounds(ct.Structure):
    _fields_ = [("origin", Point), ("size", Point)]


core.CGDisplayBounds.argtypes = [ct.c_uint32]
core.CGDisplayBounds.restype = Bounds
connection = core._CGSDefaultConnection()
property_name = foundation.CFStringCreateWithCString(None, b"SetsCursorInBackground", 0x08000100)
try:
    enabled = core.CGSSetConnectionProperty(
        connection, connection, property_name, ct.c_void_p.in_dll(foundation, "kCFBooleanTrue"))
finally:
    foundation.CFRelease(property_name)
if enabled:
    raise SystemExit(f"macOS refused background cursor control: {enabled}")

key = base64.b64decode((Path.home() / ".usb-input-share-key").read_text().strip(), validate=True)
if len(key) != 32:
    raise SystemExit("Invalid pairing key")
sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
sock.bind(("::", 45557))
sock.settimeout(0.025)
hidden = False
previous_motion = ()
handoff_finished_at = 0.0
seen = set()


def motion_count():
    # HID-state counters change when a local mouse or trackpad moves or drags.
    return tuple(core.CGEventSourceCounterForEventType(1, event) for event in (5, 6, 7, 27))


try:
    while True:
        try:
            packet, _ = sock.recvfrom(256)
        except socket.timeout:
            packet = b""
        if hidden:
            motion = motion_count()
            if time.monotonic() < handoff_finished_at:
                # The receiver can post the last queued shared movement after we hide.
                previous_motion = motion
            elif motion != previous_motion and not core.CGDisplayShowCursor(0):
                hidden = False
        if len(packet) <= 32:
            continue
        body, tag = packet[:-32], packet[-32:]
        if not hmac.compare_digest(hmac.digest(key, body, hashlib.sha256), tag):
            continue
        fields = body.split()
        if len(fields) != 5 or fields[2] != b"v" or fields[3] not in (b"0", b"1", b"2", b"3", b"4", b"5"):
            continue
        stamp = float(fields[0])
        if not abs(time.time() - stamp) <= 5 or fields[1] in seen:
            continue
        seen.add(fields[1])
        if len(seen) > 512:
            seen = {fields[1]}
        if fields[3] == b"0" and not hidden:
            previous_motion = motion_count()
            hidden = core.CGDisplayHideCursor(0) == 0
            handoff_finished_at = time.monotonic() + 0.12
        elif fields[3] != b"0":
            bounds = core.CGDisplayBounds(core.CGMainDisplayID()).size
            offset = int(fields[4])
            if fields[3] == b"5":
                x = min(bounds.x - 1, offset >> 16)
                y = min(bounds.y - 1, offset & 0xffff)
            elif fields[3] in (b"1", b"2"):
                x, y = (1 if fields[3] == b"1" else bounds.x - 2), offset
            else:
                x, y = offset, (1 if fields[3] == b"3" else bounds.y - 2)
            core.CGWarpMouseCursorPosition(Point(x, y))
            if hidden and not core.CGDisplayShowCursor(0):
                hidden = False
finally:
    if hidden:
        core.CGDisplayShowCursor(0)
    sock.close()
