<img src="ui/views.png" width="72" height="72" alt="">

# Views

Use one keyboard and mouse with a Windows PC and a Mac over USB-C. Move across a shared display edge, or press **F12** to return to the last cursor position on the other computer. Drag the Mac tile to match your desk. File clipboard sharing is available in preview.

- [Set up Views over USB-C](docs/setup.md)
- [Use display switching and file paste](docs/use.md)

This preview has been tested on a Windows 10 desktop and an Apple Silicon MacBook. The USB transport supports Apple USB device `05ac:1902` with the matching USB NCM endpoints. The Windows sender uses an ANSI keyboard mapping and targets the Mac's main display. Cursor hiding uses an undocumented macOS API and may change after a system update.

## Build the Windows executable

From the project directory, install the build dependencies and run the build script.

```powershell
python -m pip install -r requirements.txt pyinstaller
.\build_windows.ps1
```

The executable is written to `dist\Views.exe`. To run from source, use `python desktop.py`. The Windows app uses Microsoft Edge WebView2.

## License

Views uses the [MIT License](LICENSE). Install the third-party dependencies separately. [pynput](https://github.com/moses-palmer/pynput) uses LGPL-3.0. [usbipd-win](https://github.com/dorssel/usbipd-win) uses GPL-3.0.
