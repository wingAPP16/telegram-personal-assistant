# -*- coding: utf-8 -*-
"""Resolves file locations for both source and frozen-exe modes.

User data lives in %APPDATA%\\TelegramAssistant (not next to the exe), and
config.json is encrypted with Windows DPAPI so the keys and phone number are
unreadable to other user accounts or if the folder is copied elsewhere."""
import ctypes
import os
import shutil
import sys
from ctypes import wintypes
from pathlib import Path


def app_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


APP_DIR = app_dir()
DATA_DIR = Path(os.environ.get("APPDATA", str(APP_DIR))) / "TelegramAssistant"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_OLD_DATA_DIR = APP_DIR / "data"


def _migrate_old_data():
    """Moves files from the old "data" folder next to the program into AppData.
    Per-file and idempotent: a file locked by a still-running old bot is simply
    retried on the next start."""
    if not _OLD_DATA_DIR.is_dir() or _OLD_DATA_DIR.resolve() == DATA_DIR.resolve():
        return
    for item in list(_OLD_DATA_DIR.iterdir()):
        target = DATA_DIR / item.name
        if target.exists():
            continue
        try:
            shutil.move(str(item), str(target))
        except OSError:
            pass
    try:
        _OLD_DATA_DIR.rmdir()
    except OSError:
        pass


_migrate_old_data()


# ---------- Windows DPAPI (per-user encryption, no extra dependencies) ----------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, encrypt):
    buf = ctypes.create_string_buffer(data, len(data))
    src = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = _Blob()
    fn = (ctypes.windll.crypt32.CryptProtectData if encrypt
          else ctypes.windll.crypt32.CryptUnprotectData)
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI call failed")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)


def encrypt_bytes(data):
    return _dpapi(data, True)


def decrypt_bytes(data):
    return _dpapi(data, False)

CONFIG_FILE = DATA_DIR / "config.json"
STATE_FILE = DATA_DIR / "state.json"
SESSION = DATA_DIR / "me"
DB_FILE = DATA_DIR / "memory.db"
LOG_FILE = DATA_DIR / "bot.log"
PID_FILE = DATA_DIR / "bot.pid"
PEOPLE_DIR = DATA_DIR / "people"
README_FILE = APP_DIR / "README.txt"

DEFAULT_CONFIG = {
    "telegram_api_id": 0,
    "telegram_api_hash": "",
    "phone_number": "",
    "gemini_api_key": "",
    "gemini_api_keys_extra": [],
    "owner_name": "",
    "persona_notes": "",
    "ignored_names": [],
    "emergency_alarm_enabled": True,
    "autostart": False,
    "sleep_start_hour": 0,
    "sleep_end_hour": 0,
    "gemini_model": "gemini-3.5-flash",
    "gemini_model_fallbacks": [
        "gemini-3-flash-preview",
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash-lite",
    ],
    "thinking_budget": 512,
    "reply_mode": "all",
    "whitelist": [],
    "blacklist": [],
    "reply_in_groups": False,
    "max_examples": 24,
    "context_messages": 25,
    "min_seconds_between_gemini_calls": 3,
    "chat_cooldown_seconds": 10,
    "aggregate_seconds": 6,
    "pause_after_manual_message_minutes": 10,
    "startup_catchup": True,
    "catchup_max_age_hours": 24,
    "harvest_per_chat": 400,
    "max_reply_tokens": 400,
}

DEFAULT_STATE = {
    "enabled": False,
    "disabled_chats": [],
    "custom_instructions": [],
    "intro_sent": [],
}


def load_config():
    import json
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            raw = CONFIG_FILE.read_bytes()
            try:
                data = json.loads(raw.decode("utf-8-sig"))  # old unencrypted file
            except (ValueError, UnicodeDecodeError):
                data = json.loads(decrypt_bytes(raw).decode("utf-8"))
            cfg.update(data)
        except (ValueError, OSError):
            pass
    return cfg


def save_config(cfg):
    import json
    plain = json.dumps(cfg, ensure_ascii=False, indent=2).encode("utf-8")
    CONFIG_FILE.write_bytes(encrypt_bytes(plain))


def load_state():
    import json
    st = dict(DEFAULT_STATE)
    if STATE_FILE.exists():
        try:
            st.update(json.loads(STATE_FILE.read_text(encoding="utf-8-sig")))
        except (ValueError, OSError):
            pass
    return st


def save_state(st):
    import json
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
