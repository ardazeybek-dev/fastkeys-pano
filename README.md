# fastkeys-pano — Prompt board for FastKeys

A Windows desktop board that shows your [FastKeys](https://www.fastkeysautomation.com/) text-expander prompts like a desk mat: every trigger in one screen, click to copy, type to filter. It can also read the FastKeys data file (`.fdb`) and write the Text Expander section back with a new tab layout. The UI is in Turkish.

## Features

- **Desk-mat layout:** each row is a trigger (`:derin Deep thinking & analysis`) with the number of menu options; hover to open them, click to copy.
- **Type anywhere to search**, Enter copies the first hit. Full keyboard navigation (arrows, Enter, Esc).
- **Plain-text prompt file** (`promptlar.txt`): edit in Notepad, the board reloads on save and points to the exact line if there is a syntax error.
- **Reads and writes FastKeys `.fdb`**: groups entries into menus, escapes `&` the way Windows expects and keeps every group under FastKeys' ~8,190-character field limit.
- **Multi-monitor and DPI aware:** remembers its position, recovers if a monitor is gone, optional always-on-top and start with Windows.
- **Portable `.exe`**, no install; user files sit next to the program (falls back to `%APPDATA%`).

## Run

Python 3.13, Windows 10/11 with WebView2 Runtime.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw FastKeysPanosu.py
.venv\Scripts\python -m pytest -q      # 42 tests
.venv\Scripts\python paketle.py         # portable exe + zip (PyInstaller)
```

## Stack

Python · pywebview (WebView2) · HTML/CSS/JS · ctypes / Win32 API · pytest · PyInstaller

## Structure

```
FastKeysPanosu.py   entry point
pano/uygulama.py    window, settings, file watching, JS bridge
pano/windows.py     single instance, monitor/DPI checks, clipboard, startup shortcut
pano/veri.py        prompt file parser
pano/fdb.py         FastKeys .fdb reader / writer
pano/gruplama.py    menu grouping plan and checks
arayuz/             HTML/CSS/JS interface
testler/            pytest
```

Detailed notes in Turkish: [README.tr.md](README.tr.md)

## License

MIT
