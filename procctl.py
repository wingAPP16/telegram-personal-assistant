# -*- coding: utf-8 -*-
"""Controls the background bot process: detect, start, stop."""
import socket
import subprocess
import sys

import paths

LOCK_PORT = 48971
_CREATE_NO_WINDOW = 0x08000000
_DETACHED = 0x00000008


def is_running():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
        s.close()
        return False
    except OSError:
        return True


def _bot_args():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--bot"]
    pythonw = sys.executable
    if pythonw.lower().endswith("python.exe"):
        pythonw = pythonw[:-len("python.exe")] + "pythonw.exe"
    return [pythonw, str(paths.APP_DIR / "run.py"), "--bot"]


def start():
    if is_running():
        return False
    subprocess.Popen(
        _bot_args(),
        cwd=str(paths.APP_DIR),
        creationflags=_CREATE_NO_WINDOW | _DETACHED,
        close_fds=True,
    )
    return True


def stop():
    pid = None
    if paths.PID_FILE.exists():
        try:
            pid = int(paths.PID_FILE.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            pid = None
    if pid:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       creationflags=_CREATE_NO_WINDOW,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        paths.PID_FILE.unlink()
    except OSError:
        pass
