"""Windows display geometry in physical pixels."""

import ctypes
from ctypes import wintypes


class MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("bounds", wintypes.RECT), ("work", wintypes.RECT),
        ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32),
    ]


def displays():
    user32 = ctypes.windll.user32
    user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
    previous = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                       ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    result = []

    @callback_type
    def add(handle, _dc, _rect, _data):
        info = MonitorInfo()
        info.size = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(wintypes.HANDLE(handle), ctypes.byref(info)):
            rect = info.bounds
            result.append({"id": info.device, "x": rect.left, "y": rect.top,
                           "width": rect.right - rect.left, "height": rect.bottom - rect.top,
                           "primary": bool(info.flags & 1)})
        return True

    try:
        if not user32.EnumDisplayMonitors(None, None, add, 0):
            raise ctypes.WinError()
    finally:
        if previous:
            user32.SetThreadDpiAwarenessContext(previous)
    return result


def mac_rect(monitor, side, offset, width, height):
    x, y = monitor["x"], monitor["y"]
    if side in ("left", "right"):
        return (x - width if side == "left" else x + monitor["width"], y + offset, width, height)
    return (x + offset, y - height if side == "above" else y + monitor["height"], width, height)


def valid_placement(monitors, monitor, side, offset, width, height):
    horizontal = side in ("left", "right")
    span = monitor["height" if horizontal else "width"]
    mac_span = height if horizontal else width
    if not -mac_span < offset < span:
        return False
    x, y, w, h = mac_rect(monitor, side, offset, width, height)
    return not any(
        x < other["x"] + other["width"] and x + w > other["x"] and
        y < other["y"] + other["height"] and y + h > other["y"]
        for other in monitors
    )
