"""Business Finder in its own window: python -m business_finder.desktop

With --shortcut, it puts an icon on the desktop of Windows instead.

The lists and notes are in the folder "Business Finder" in your home folder.
"""

import ctypes
import logging
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from logging.handlers import RotatingFileHandler
from pathlib import Path

import waitress
from waitress.server import BaseWSGIServer

from business_finder.app import create_app
from business_finder.appdata import open_app_db

TITLE = "Business Finder"
PORT = 5117  # always the same one, so a second start notices the first
ICON = Path(__file__).with_name("static") / "icon.ico"


def data_folder() -> Path:
    folder = Path(os.environ.get("BUSINESS_FINDER_FOLDER") or Path.home() / TITLE)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def start_server(folder: Path, port: int = PORT) -> BaseWSGIServer:
    """Start the app in the background. Raise OSError if it is already running."""
    with closing(open_app_db(folder / "app.db")):
        pass  # a clear error now is better than one in the window
    place = socket.socket()
    # Windows lets two programs share an address if one of them does not say no
    place.setsockopt(
        socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", socket.SO_REUSEADDR), 1
    )
    try:
        place.bind(("127.0.0.1", port))
    except OSError:
        place.close()
        raise
    server = waitress.create_server(create_app(folder), sockets=[place])
    threading.Thread(target=server.run, daemon=True).start()
    return server


def is_open() -> bool:
    """Is it Business Finder that uses our port, or another program?"""
    with closing(HTTPConnection("127.0.0.1", PORT, timeout=5)) as connection:
        try:
            connection.request("GET", "/")
            return f"<title>{TITLE}".encode() in connection.getresponse().read(5000)
        except (OSError, HTTPException):
            return False


def show_open_window() -> None:
    """Bring the window that is already open to the front."""
    if sys.platform == "win32" and (window := ctypes.windll.user32.FindWindowW(None, TITLE)):
        ctypes.windll.user32.ShowWindow(window, 9)  # 9 means: also if it is minimized
        ctypes.windll.user32.SetForegroundWindow(window)
    else:
        webbrowser.open(f"http://127.0.0.1:{PORT}")


def main() -> None:
    folder = data_folder()
    if sys.stderr is None:  # without a black window, nobody would see what went wrong
        file = RotatingFileHandler(
            folder / "log.txt", maxBytes=500_000, backupCount=1, encoding="utf-8"
        )
        logging.basicConfig(handlers=[file], format="%(asctime)s %(message)s", level=logging.ERROR)
    try:
        server = start_server(folder)
    except OSError:
        if is_open():
            return show_open_window()
        server = start_server(folder, port=0)  # another program is there, so take any free port
    address = f"http://127.0.0.1:{server.effective_port}"
    try:
        import webview
    except (
        ImportError
    ):  # on Linux the window needs more programs, so there the browser is the window
        print(f"Open {address} in your browser. Press Ctrl+C here to close the app.")
        webbrowser.open(address)
        while True:
            time.sleep(3600)
    if sys.platform == "win32":  # without its own name, the taskbar shows the icon of Python
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "vladlox-creator.business-finder"
        )
    webview.settings["ALLOW_DOWNLOADS"] = True  # for the Excel file
    webview.create_window(
        TITLE, address, width=1280, height=860, min_size=(380, 500), text_select=True
    )
    webview.start(icon=str(ICON), private_mode=False, storage_path=str(folder / "window"))


SHORTCUT = """$ErrorActionPreference = 'Stop'
# This tool cannot write to a folder with letters of another language, so the finished file moves there
$file = Join-Path ([IO.Path]::GetTempPath()) 'Business Finder.lnk'
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($file)
$link.TargetPath = $env:FINDER_PYTHON
$link.Arguments = '-m business_finder.desktop'
$link.WorkingDirectory = $env:USERPROFILE
$link.IconLocation = $env:FINDER_ICON
$link.Save()
Move-Item -LiteralPath $file -Destination ([Environment]::GetFolderPath('Desktop')) -Force"""


def add_shortcut() -> None:
    """Put an icon on the desktop that starts the app without a black window."""
    python = Path(sys.executable).with_name("pythonw.exe")
    if not python.is_file():
        sys.exit("This works only on Windows. Start the app with: business-finder-app")
    made = subprocess.run(
        ["powershell", "-NoProfile", "-Command", SHORTCUT],
        capture_output=True,
        text=True,
        env={**os.environ, "FINDER_PYTHON": str(python), "FINDER_ICON": str(ICON)},
    )
    if made.returncode:
        sys.exit(f"The shortcut did not work: {made.stderr.strip()[:300]}")
    print("Done: the icon is on your desktop")


if __name__ == "__main__":
    add_shortcut() if "--shortcut" in sys.argv else main()
