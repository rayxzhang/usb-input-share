# Use Views

Start with [Set up Views over USB‑C](setup.md). Leave the Views window open on Windows while sharing.

## Switch between Windows and Mac

- **Move across a shared edge.** Push the pointer through the portion of the Windows monitor that touches the Mac tile in **Arrangement**. Move back through the Mac's matching edge to return.
- **Press F12.** F12 switches computers and returns the pointer to the last position you used there. Use it when you want to pick up where you left off.
- **Move the Mac tile.** Drag the tile against a Windows monitor and slide it to the right offset. The new position applies when you drop it. To enter an exact value, use **Windows display** and **Edge offset**.
- **Use F12 alone.** Turn off **Switch at screen edge**, select **Save settings**, then restart sharing.

## Paste a file on the other computer

1. In **Mac connection details**, enable **File clipboard sharing**. Select **Save settings**, then stop and start sharing.
2. In Explorer or Finder, select and copy the files you want to transfer.
3. Switch computers and open the destination folder.
4. Press **Ctrl+V** on the shared keyboard in the destination folder. The same shortcut works on Windows and on the Mac.

Views requests the file contents when you paste and stages them in `Downloads/Views` on the destination computer. Leave the destination folder active while the files arrive. If you switch apps during the transfer, you may need to paste again in the intended folder.

The preview supports up to eight regular files, each up to 256 MiB. It does not share plain text or folders. Paste requests from the Mac's built-in keyboard are outside this preview.

## Use PC shortcuts on the Mac

- Use **Ctrl+C**, **Ctrl+X**, **Ctrl+V**, **Ctrl+A**, **Ctrl+Z**, **Ctrl+S**, and **Ctrl+F** as you would on Windows. Views sends Command in place of Ctrl while you control the Mac.
- Press **Ctrl+Y** to redo.
- Press **Print Screen** to copy a full Mac screenshot to the Mac clipboard. Press **Win+Shift+S** to select an area and copy it there.

## Stop or resume sharing

Select **Stop sharing** to release the USB connection. To resume, keep the Mac receiver open and select **Start sharing** again. If either computer restarted, reopen Views on Windows and rerun `sh setup_mac.sh` from the project on the Mac to start its helpers.
