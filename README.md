<img src="ui/views.png" width="72" height="72" alt="">

# Views

Share a Windows keyboard and mouse with a Mac over a USB-C cable. Move across a shared display edge or press F12 to switch back to your last cursor position. The arrangement shows each connected Windows monitor. Drag the Mac tile against a monitor and slide it along the edge, or use the Windows display and edge offset controls. Position changes save automatically. The pointer crosses along the part of the edge the two displays share. Use **Save settings** for the other controls.

This experimental release has been tested on one Windows 10 desktop and one Apple Silicon MacBook. The transport supports Apple USB device `05ac:1902` with the matching USB NCM endpoints.

## Setup

1. On Windows, install Python 3.10 or newer with Tk and [usbipd-win](https://github.com/dorssel/usbipd-win). From the cloned directory, run `python -m pip install -r requirements.txt`.
2. Connect the computers with a data-capable USB-C cable. Run `usbipd list`. In an elevated terminal, run `usbipd bind --busid BUSID` for the Apple device. The app connects to usbipd on loopback. Disable the inbound usbipd firewall rule if you don't need remote USB sharing.
3. Generate a 32-byte pairing key, Base64 encode it, and place the same file at `~/.usb-input-share-key` on each computer. On the Mac, you can generate it with `umask 077; openssl rand -base64 32 > ~/.usb-input-share-key`. Transfer it securely and keep it outside the repository.
4. On the Mac, install the Xcode command-line tools if needed, then run `sh setup_mac.sh`. Grant **USB Input Share** access in **System Settings → Privacy & Security → Accessibility**. Reopen the app if it exited while waiting for permission.
5. Run `python windows_sender.py --bus BUSID --discover` on Windows. While it waits, run `ifconfig` on the Mac and find the USB Ethernet interface with status active. Copy its Ethernet address and link-local IPv6 address. Omit the interface suffix, such as `%en5`. Press Enter on Windows to end discovery.
6. Open `Views.exe` on Windows, or run `python desktop.py` from source. The app uses Microsoft Edge WebView2. Enter the Mac's addresses and logical display dimensions, choose the Mac's position, and start sharing.

## Build the Windows executable

Install the dependencies with `python -m pip install -r requirements.txt pyinstaller`, then run `.\build_windows.ps1`. The executable is written to `dist\Views.exe`.

The Windows sender uses the ANSI keyboard layout and targets the Mac's main display. Cursor hiding uses an undocumented macOS API and may change after a system update.

## Copy and paste files

Enable **File clipboard sharing** under **Mac connection details**, save, and restart sharing. Copy regular files in Explorer or Finder, switch computers, then paste in a folder using the shared keyboard. Use **Ctrl+V** on Windows and **Windows key+V** on the Mac, where the Windows key acts as Command.

The clipboard feature supports up to eight regular files, each up to 256 MiB. Views stages the received files in `Downloads/Views` so the destination can paste them. Plain text, directories, and paste requests from the Mac's built-in keyboard are outside this preview.

## License

The project code uses the [MIT License](LICENSE). Install the third-party dependencies separately. [pynput](https://github.com/moses-palmer/pynput) uses LGPL-3.0 and [usbipd-win](https://github.com/dorssel/usbipd-win) uses GPL-3.0.
