# -*- coding: utf-8 -*-
"""Telegram tasks the GUI runs on a worker thread: sign-in and harvest."""
import asyncio

from telethon import TelegramClient
from telethon.tl.types import User

import memory
import paths


def _fresh_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    return loop


def login(api_id, api_hash, phone_cb, code_cb, password_cb):
    """Signs in and creates the session file. Returns (ok, name_or_error).
    phone_cb / code_cb / password_cb are called when needed and return the user's text."""
    loop = _fresh_loop()
    client = TelegramClient(str(paths.SESSION), api_id, api_hash)

    async def _do():
        await client.start(phone=phone_cb, code_callback=code_cb, password=password_cb)
        me = await client.get_me()
        name = me.first_name or me.username or "?"
        await client.disconnect()
        return name

    try:
        return True, loop.run_until_complete(_do())
    except Exception as e:
        try:
            loop.run_until_complete(client.disconnect())
        except Exception:
            pass
        return False, str(e)
    finally:
        loop.close()


def logout(api_id, api_hash):
    """Ends the Telegram session server-side and removes the local session file."""
    loop = _fresh_loop()
    client = TelegramClient(str(paths.SESSION), api_id, api_hash)

    async def _do():
        await client.connect()
        if await client.is_user_authorized():
            await client.log_out()
        await client.disconnect()

    try:
        loop.run_until_complete(_do())
    except Exception:
        pass
    finally:
        loop.close()
    try:
        paths.SESSION.with_suffix(".session").unlink()
    except OSError:
        pass
    return True


def is_logged_in(api_id, api_hash):
    if not (paths.SESSION.with_suffix(".session")).exists():
        return False, None
    loop = _fresh_loop()
    client = TelegramClient(str(paths.SESSION), api_id, api_hash)

    async def _do():
        await client.connect()
        ok = await client.is_user_authorized()
        name = None
        if ok:
            me = await client.get_me()
            name = me.first_name or me.username or "?"
        await client.disconnect()
        return ok, name

    try:
        return loop.run_until_complete(_do())
    except Exception:
        return False, None
    finally:
        loop.close()


def harvest(api_id, api_hash, per_chat, progress_cb):
    """Reads old private chats and fills the style memory. Returns (ok, message)."""
    loop = _fresh_loop()
    client = TelegramClient(str(paths.SESSION), api_id, api_hash)

    async def _do():
        await client.connect()
        if not await client.is_user_authorized():
            return False, "Not signed in - sign in first."
        me = await client.get_me()
        total = 0
        async for dialog in client.iter_dialogs():
            entity = dialog.entity
            if not isinstance(entity, User) or entity.bot or entity.id == me.id:
                continue
            name = entity.first_name or "?"
            msgs = []
            try:
                async for m in client.iter_messages(dialog.id, limit=per_chat):
                    if m.text:
                        msgs.append(m)
            except Exception:
                continue
            msgs.reverse()
            last_incoming = None
            count = 0
            for m in msgs:
                if m.out:
                    memory.save(dialog.id, name, m.id, True, m.text, last_incoming,
                                m.date.timestamp() if m.date else None)
                    count += 1
                else:
                    memory.save(dialog.id, name, m.id, False, m.text, None,
                                m.date.timestamp() if m.date else None)
                    last_incoming = m.text[:600]
            total += count
            if count:
                progress_cb(f"{name}: saved {count} messages")
        await client.disconnect()
        return True, f"Harvest done. Total of your messages in memory: {memory.count_mine()}"

    try:
        return loop.run_until_complete(_do())
    except Exception as e:
        return False, f"Error during harvest: {e}"
    finally:
        loop.close()
