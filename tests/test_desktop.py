import socket
import sys
from urllib.request import urlopen

import pytest

from business_finder import desktop

look_up, connect = socket.getaddrinfo, socket.socket.connect  # before the tests take them away


def test_the_folder_for_your_lists(monkeypatch, tmp_path):
    monkeypatch.setenv("BUSINESS_FINDER_FOLDER", str(tmp_path / "new" / "lists"))
    assert desktop.data_folder().is_dir()


def test_the_app_starts_only_once(tmp_path, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", look_up)  # a server talks to itself, but not to the internet
    monkeypatch.setattr(socket.socket, "connect", connect)
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        port = other.getsockname()[1]
    server = desktop.start_server(tmp_path, port)
    try:
        assert (tmp_path / "app.db").is_file()
        with urlopen(f"http://127.0.0.1:{port}") as page:
            assert b"Business Finder" in page.read()
        with pytest.raises(OSError):
            desktop.start_server(tmp_path, port)
    finally:
        server.close()


def test_the_icon_is_there():
    assert desktop.ICON.read_bytes()[:4] == b"\0\0\1\0"


def test_the_shortcut_is_only_for_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    with pytest.raises(SystemExit):
        desktop.add_shortcut()
