$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    python -m PyInstaller --noconfirm --clean --onefile --windowed --name Cablekin --icon ui/cablekin.ico `
        --add-data 'ui;ui' --hidden-import windows_sender --collect-submodules pynput desktop.py
    if ($LASTEXITCODE -ne 0) { throw 'Windows build failed.' }
} finally {
    Pop-Location
}
