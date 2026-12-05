"""Windows desktop entry point and packaged sender dispatch."""

import runpy
import sys
import tempfile
import threading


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
        runpy.run_module("windows_sender", run_name="__main__")
        return

    import webview
    import settings

    with tempfile.TemporaryDirectory(prefix="usb-input-share-") as temporary:
        server, url = settings.create_server(temporary)
        with server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                webview.create_window("USB Input Share", url, width=1000, height=850,
                                      min_size=(460, 560), background_color="#17161d")
                webview.start(gui="edgechromium")
            finally:
                server.shutdown()
                settings.stop()


if __name__ == "__main__":
    main()
