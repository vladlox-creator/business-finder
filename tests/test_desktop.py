import socket
import sys
import threading
from urllib.request import urlopen

import pytest
import waitress

from business_finder import desktop

look_up, connect = socket.getaddrinfo, socket.socket.connect  # before the tests take them away


def test_the_folder_for_your_lists(monkeypatch, tmp_path):
    monkeypatch.setenv("BUSINESS_FINDER_FOLDER", str(tmp_path / "new" / "lists"))
    assert desktop.data_folder().is_dir()


def test_the_app_starts_only_once(tmp_path, monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", look_up
    )  # a server talks to itself, but not to the internet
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


def test_another_program_uses_our_port(tmp_path, monkeypatch):
    """The app must not open the page of that program."""
    monkeypatch.setattr(socket, "getaddrinfo", look_up)
    monkeypatch.setattr(socket.socket, "connect", connect)

    def hello(environ, start_response):
        start_response("200 OK", [])
        return [b"Hi"]

    ours = desktop.start_server(tmp_path, 0)
    other = waitress.create_server(hello, host="127.0.0.1", port=0)
    threading.Thread(target=other.run, daemon=True).start()
    try:
        for server, found in (ours, True), (other, False):
            monkeypatch.setattr(desktop, "PORT", server.effective_port)
            assert desktop.is_open() is found
    finally:
        ours.close()
        other.close()


def test_the_icon_is_there():
    assert desktop.ICON.read_bytes()[:4] == b"\0\0\1\0"


def test_the_shortcut_is_only_for_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    with pytest.raises(SystemExit):
        desktop.add_shortcut()
