# -*- coding: utf-8 -*-
"""Style memory: a local database of the owner's real messages, used to retrieve
the closest style examples for a given incoming message."""
import re
import sqlite3
import time

from paths import DB_FILE


def _conn():
    c = sqlite3.connect(DB_FILE)
    c.execute(
        """CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tg_id INTEGER,
            chat_id INTEGER,
            chat_name TEXT,
            is_mine INTEGER,
            text TEXT,
            reply_to TEXT,
            ts REAL,
            UNIQUE(chat_id, tg_id)
        )"""
    )
    return c


def save(chat_id, chat_name, tg_id, is_mine, text, reply_to=None, ts=None):
    if not text or not text.strip():
        return
    text = text.strip()[:3000]
    c = _conn()
    c.execute(
        "INSERT OR IGNORE INTO messages(tg_id, chat_id, chat_name, is_mine, text, reply_to, ts)"
        " VALUES(?,?,?,?,?,?,?)",
        (tg_id, chat_id, chat_name, int(is_mine), text, reply_to, ts or time.time()),
    )
    c.commit()
    c.close()


_WORD = re.compile(r"[\w؀-ۿ]+")


def _tokens(t):
    return set(_WORD.findall((t or "").lower()))


def style_examples(incoming_text, chat_id=None, k=24):
    """Returns two lists of (received_text, my_reply):
    - chat_examples: my most recent replies within this same chat.
    - general_examples: my broader style, closest to the topic then most recent."""
    c = _conn()
    rows = c.execute(
        "SELECT text, reply_to, chat_id, ts FROM messages"
        " WHERE is_mine=1 ORDER BY ts DESC LIMIT 5000"
    ).fetchall()
    c.close()
    if not rows:
        return [], []

    chat_examples = []
    if chat_id is not None:
        for text, reply_to, cid, ts in rows:
            if cid == chat_id:
                chat_examples.append((reply_to or "", text))
            if len(chat_examples) >= max(k // 2, 8):
                break

    used = set(chat_examples)
    q = _tokens(incoming_text)
    scored = []
    for text, reply_to, cid, ts in rows:
        pair = (reply_to or "", text)
        if pair in used:
            continue
        s = 0.0
        if q:
            overlap = q & _tokens((reply_to or "") + " " + text)
            s += len(overlap) / (len(q) ** 0.5 + 1.0)
        scored.append((s, pair))

    remaining = max(k - len(chat_examples), 4)
    half = max(remaining // 2, 1)
    by_score = sorted(scored, key=lambda x: -x[0])[:half]
    chosen = {p for _, p in by_score}
    recent = []
    for _, pair in scored:
        if pair not in chosen:
            recent.append((0, pair))
        if len(recent) >= remaining - len(by_score):
            break
    general_examples = [p for _, p in (by_score + recent)]
    return chat_examples, general_examples


def count_mine():
    c = _conn()
    n = c.execute("SELECT COUNT(*) FROM messages WHERE is_mine=1").fetchone()[0]
    c.close()
    return n
