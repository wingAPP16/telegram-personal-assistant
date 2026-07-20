# -*- coding: utf-8 -*-
"""Run the bot automatically at Windows startup (silently, in the background)."""
import sys
import winreg

import paths

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "MyCloneAssistant"


def bot_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --bot'
    pythonw = sys.executable
    if pythonw.lower().endswith("python.exe"):
        pythonw = pythonw[:-len("python.exe")] + "pythonw.exe"
    entry = paths.APP_DIR / "run.py"
    return f'"{pythonw}" "{entry}" --bot'


def enable():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, bot_command())


def disable():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
    except FileNotFoundError:
        pass


def is_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, VALUE_NAME)
        return True
    except FileNotFoundError:
        return False


def apply(enabled):
    if enabled:
        enable()
    else:
        disable()
