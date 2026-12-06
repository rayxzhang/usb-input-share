# Set up Views over USB‑C

This guide sets up a Windows desktop as the keyboard and mouse host and a Mac as the second computer. Complete the setup once on both computers. For daily controls and file paste, see [Use Views](use.md).

## Before you start

- Get a USB‑C cable that carries data and connect the computers directly.
- On Windows, install Python 3.10 or later with Tk, Microsoft Edge WebView2 Runtime, and [usbipd-win](https://github.com/dorssel/usbipd-win). To install usbipd-win with Windows Package Manager, run `winget install --id dorssel.usbipd-win --exact`.
- On the Mac, install the Xcode command-line tools with `xcode-select --install` if needed. Check that `swiftc --version` and `python3 --version` run.
- Clone or download the [Views source](https://github.com/rayxzhang/views) onto both computers. Run the following project commands from the source directory.

Views has been tested on a Windows 10 desktop and an Apple Silicon MacBook. This preview expects USB device `05ac:1902` with the matching USB NCM interfaces. Cable and hardware compatibility can vary.

## Share the Mac's USB device on Windows

1. In PowerShell, list the devices.

   ```powershell
   usbipd list
   ```

2. Find `05ac:1902` and note its bus ID. If it shows **Not shared**, open PowerShell as administrator and bind it. Replace `BUSID` with the value in your list.

   ```powershell
   usbipd bind --busid BUSID
   ```

3. Run `usbipd list` again. The device should show **Shared**. Views connects to usbipd on Windows loopback. If you use usbipd only with Views, you can disable its inbound firewall rule in Windows Defender Firewall.

## Pair the computers and start the Mac receiver

1. On the Mac, create a key in your home directory. Keep the key private.

   ```sh
   umask 077
   openssl rand -base64 32 > ~/.usb-input-share-key
   ```

2. Securely copy the same key file to your Windows home directory as `%USERPROFILE%\.usb-input-share-key`. The filename starts with a dot and has no `.txt` extension.
3. From the project directory on the Mac, install the receiver and helpers.

   ```sh
   sh setup_mac.sh
   ```

4. In **System Settings → Privacy & Security → Accessibility**, enable **USB Input Share**. If the app exited while waiting for permission, reopen it.

   ```sh
   open "$HOME/Applications/USB Input Share.app"
   ```

## Start sharing

1. Open `Views.exe` if you have a build. To run from source, install the dependencies with `python -m pip install -r requirements.txt`, then run `python desktop.py`. To build the executable, follow the [Windows build instructions](../README.md#build-the-windows-executable).
2. In **Connection**, choose the Mac from the list. Leave it on **Automatic** if you connect one Mac, including when you move its cable to a different USB port.
3. In **Mac connection details**, set the Mac's logical display width and height. On the Mac, the following command prints width first.

   ```sh
   swift -e 'import CoreGraphics; let r = CGDisplayBounds(CGMainDisplayID()); print(Int(r.width), Int(r.height))'
   ```

4. Drag the **Mac** tile against the edge of the Windows monitor you want to use. Views saves the position when you drop it.
5. Select **Start sharing**. Views checks the USB address with the Mac companion. When the toolbar shows **Sharing over USB**, press **F12** to test the switch. Press it again to return.

## Enter USB addresses manually

Use this option if you run an older Mac companion without automatic discovery.

1. On Windows, install the Python dependencies. Start discovery using the Mac's bus ID.

   ```powershell
   python -m pip install -r requirements.txt
   python windows_sender.py --bus BUSID --discover
   ```

2. While discovery is running, run `ifconfig` on the Mac. Look for the Ethernet interface that became **active** when discovery started. Record the `ether` value and the `inet6` address beginning with `fe80::`. Leave off the trailing `%enN` interface suffix. Use the USB interface's values rather than the Wi-Fi interface's values.
3. Press Enter in the Windows discovery terminal to release the device. In Views, open **Mac connection details**, enable **Enter USB addresses manually**, and enter both addresses. Select **Start sharing**.

## If sharing does not start

- **Mac not detected** — Reconnect the cable and run `usbipd list`. Check that it lists `05ac:1902`.
- **Not shared** — Run the bind command from an elevated terminal, using the current bus ID.
- **The device is already attached** — Exit discovery or close the other Views instance. Wait for `usbipd list` to show **Shared** before starting again.
- **Waiting for Mac** — Reconnect the cable. Views resumes sharing when it finds the selected Mac. If the Mac moved to another USB port, use **Automatic** or choose the new port from the list.
- **Open the Views receiver on the Mac** — Verify that the receiver is open, Accessibility is enabled, and both computers have the same key. If you use an older companion, rerun `sh setup_mac.sh` with the current source.
- **File paste falls back to local paste** — See the file clipboard settings and shortcut instructions in [Use Views](use.md).
