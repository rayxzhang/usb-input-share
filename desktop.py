"""Windows desktop entry point and packaged sender dispatch."""

import runpy
import sys
import tempfile
import threading


class WindowChrome:
    def drag_window(self, offset_x, offset_y):
        import ctypes
        from ctypes import wintypes
        from System.Windows.Forms import Timer

        form = self._window.native
        user32 = ctypes.windll.user32

        def start():
            if str(form.WindowState) != "Normal" or getattr(self, "_drag_timer", None):
                return
            timer = Timer()
            timer.Interval = 15
            self._drag_timer = timer

            def move(*_):
                if form.IsDisposed or not user32.GetAsyncKeyState(1) & 0x8000:
                    timer.Stop()
                    timer.Dispose()
                    self._drag_timer = None
                    return
                pointer = wintypes.POINT()
                if user32.GetCursorPos(ctypes.byref(pointer)):
                    handle = form.Handle.ToInt32()
                    scale = user32.GetDpiForWindow(handle) / 96
                    x = pointer.x - round(offset_x * scale)
                    y = pointer.y - round(offset_y * scale)
                    user32.SetWindowPos(handle, None, x, y, 0, 0, 0x0015)

            timer.Tick += move
            timer.Start()

        self._invoke(start)

    def minimize(self):
        self._window.minimize()

    def toggle_maximize(self):
        from System.Windows.Forms import Screen

        form = self._window.native
        if str(form.WindowState) == "Maximized":
            self._window.restore()
        else:
            self._invoke(lambda: setattr(form, "MaximizedBounds", Screen.FromControl(form).WorkingArea))
            self._window.maximize()
        return str(form.WindowState) == "Maximized"

    def close(self):
        self._window.destroy()

    def resize(self, width, height):
        self._window.resize(max(460, int(width)), max(520, int(height)))

    def _invoke(self, action):
        from System import Action

        self._window.native.Invoke(Action(action))

    def _round_window(self):
        import ctypes
        from ctypes import wintypes

        form = self._window.native
        user32 = ctypes.windll.user32
        gdi = ctypes.windll.gdi32
        dwm = ctypes.windll.dwmapi
        user32.SetWindowRgn.argtypes = (wintypes.HWND, wintypes.HANDLE, wintypes.BOOL)
        gdi.CreateRoundRectRgn.restype = wintypes.HANDLE
        gdi.DeleteObject.argtypes = (wintypes.HANDLE,)

        def update_region(*_):
            handle = form.Handle.ToInt32()
            state = str(form.WindowState)
            if state == "Maximized":
                user32.SetWindowRgn(handle, None, True)
            elif state == "Normal":
                diameter = round(28 * user32.GetDpiForWindow(handle) / 96)
                region = gdi.CreateRoundRectRgn(0, 0, form.Width + 1, form.Height + 1, diameter, diameter)
                if region and not user32.SetWindowRgn(handle, region, True):
                    gdi.DeleteObject(region)

        def attach():
            # The native square outline can remain visible outside a custom region.
            rendering_disabled = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(
                form.Handle.ToInt32(), 2, ctypes.byref(rendering_disabled),
                ctypes.sizeof(rendering_disabled),
            )
            form.Resize += update_region
            update_region()

        self._invoke(attach)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--sender":
        del sys.argv[1]
        if sys.stdout is None:
            # Windowed executables do not automatically wrap inherited handles.
            import ctypes
            import msvcrt
            import os

            get_handle = ctypes.windll.kernel32.GetStdHandle
            get_handle.restype = ctypes.c_void_p
            handle = get_handle(-11)
            if handle and handle != ctypes.c_void_p(-1).value:
                sys.stdout = os.fdopen(msvcrt.open_osfhandle(handle, os.O_WRONLY), "w", buffering=1)
                sys.stderr = sys.stdout
        try:
            runpy.run_module("windows_sender", run_name="__main__")
        except Exception:
            import traceback

            if sys.stderr is not None:
                traceback.print_exc()
            raise SystemExit(1) from None
        return

    import webview
    import settings

    with tempfile.TemporaryDirectory(prefix="usb-input-share-") as temporary:
        server, url = settings.create_server(temporary)
        with server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                chrome = WindowChrome()
                chrome._window = webview.create_window(
                    "Views", url, width=790, height=830, min_size=(460, 520),
                    background_color="#f4f5f7", frameless=True, shadow=False,
                    easy_drag=False, js_api=chrome,
                )
                chrome._window.events.shown += chrome._round_window
                webview.start(gui="edgechromium", icon=str(settings.ROOT / "ui/views.ico"))
            finally:
                server.shutdown()
                settings.stop()


if __name__ == "__main__":
    main()
