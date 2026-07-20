# -*- coding: utf-8 -*-
"""Bot engine: a Telegram userbot that replies from the owner's account, either
in their style or as their personal assistant."""
import asyncio
import atexit
import json
import logging
import os
import random
import re
import socket
import time
import winsound

from telethon import TelegramClient, events
from telethon.tl.types import User

import brain
import memory
import paths

CONFIG = paths.load_config()

logging.basicConfig(
    filename=str(paths.LOG_FILE),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger("clone")

LOCK_PORT = 48971

state = paths.load_state()
client = TelegramClient(str(paths.SESSION), CONFIG["telegram_api_id"], CONFIG["telegram_api_hash"])
limiter = brain.RateLimiter(CONFIG.get("min_seconds_between_gemini_calls", 3))

last_reply_at = {}
paused_until = {}
bot_sent_ids = set()
my_id = None

VOICE_ASSISTANT_MSG = (
    "Hi, I'm the account owner's personal assistant. They're not around right now and won't hear the "
    "voice message yet — they'll listen to it and reply themselves as soon as they're back. "
    "If it's urgent, please type it out."
)
voice_notice_at = {}
assistant_until = {}

paths.PEOPLE_DIR.mkdir(exist_ok=True)


def save_state(st):
    paths.save_state(st)


def _safe_name(name):
    return "".join(c for c in (name or "") if c.isalnum() or c in " _-").strip() or "unknown"


def person_file(chat_id):
    hits = list(paths.PEOPLE_DIR.glob(f"{chat_id} - *.txt"))
    return hits[0] if hits else None


def ensure_person_file(chat_id, name, username=None):
    if person_file(chat_id) is not None:
        return
    path = paths.PEOPLE_DIR / f"{chat_id} - {_safe_name(name)}.txt"
    header = f"# Info file: {name}"
    if username:
        header += f" (@{username})"
    header += f" - chat id {chat_id}\n"
    header += ("# Write below this line anything about this person, or things you want the bot to know "
               "or pass on to them (one item per line).\n")
    try:
        path.write_text(header, encoding="utf-8")
        log.info("Created info file for %s", name)
    except OSError as e:
        log.error("Failed to create info file for %s: %s", name, e)


def load_person_info(chat_id):
    path = person_file(chat_id)
    if path is None:
        return None
    try:
        lines = [l for l in path.read_text(encoding="utf-8-sig").splitlines()
                 if l.strip() and not l.strip().startswith("#")]
    except OSError:
        return None
    return "\n".join(lines) if lines else None


def append_person_note(chat_id, name, text):
    ensure_person_file(chat_id, name)
    path = person_file(chat_id)
    with path.open("a", encoding="utf-8") as f:
        f.write(f"- {text}\n")


def is_ignored_name(name):
    name_l = (name or "").lower()
    for ig in CONFIG.get("ignored_names", []):
        ig = (ig or "").strip().lower()
        if ig and ig in name_l:
            return True
    return False


alarm_on = False


def start_alarm():
    global alarm_on
    if alarm_on or not CONFIG.get("emergency_alarm_enabled", True):
        return
    alarm_on = True
    asyncio.create_task(_alarm_loop())
    log.info("Started emergency alarm sound")


async def _alarm_loop():
    while alarm_on:
        try:
            await asyncio.to_thread(winsound.Beep, 1500, 700)
        except Exception:
            pass
        await asyncio.sleep(0.4)


def stop_alarm():
    global alarm_on
    alarm_on = False


async def notify_owner(kind, chat_name, summary):
    try:
        if kind == "urgent":
            await client.send_message("me", f"URGENT from ({chat_name}): {summary}\nTo stop the sound: .c stop alarm")
            start_alarm()
        else:
            await client.send_message("me", f"({chat_name}) needs you: {summary}")
        log.info("Sent %s notification about %s", kind, chat_name)
    except Exception:
        log.exception("Failed to send notification to Saved Messages")


def chat_allowed(chat_id):
    mode = CONFIG.get("reply_mode", "all")
    if chat_id in CONFIG.get("blacklist", []):
        return False
    if mode == "whitelist":
        return chat_id in CONFIG.get("whitelist", [])
    return True


def extra_instructions():
    ins = state.get("custom_instructions", [])
    return "\n".join(f"- {i}" for i in ins) if ins else None


async def get_conversation(chat_id, limit):
    convo = []
    async for msg in client.iter_messages(chat_id, limit=limit):
        if not msg.text:
            continue
        who = "Me" if msg.out else "Them"
        convo.append((who, msg.text[:600]))
    convo.reverse()
    return convo


async def produce_and_send(chat_id, chat_name, incoming_text, is_voice=False,
                           persona="assistant"):
    now = time.time()
    assistant_mode = persona != "clone" or is_voice
    h = time.localtime().tm_hour
    start, end = CONFIG.get("sleep_start_hour", 0), CONFIG.get("sleep_end_hour", 0)
    if start == end:
        night = False
    else:
        night = (start <= h < end) if start <= end else (h >= start or h < end)
    first_intro = chat_id not in state.get("intro_sent", [])

    wait = limiter.wait_time()
    if wait > 0:
        await asyncio.sleep(wait)
    limiter.mark()

    try:
        await client.send_read_acknowledge(chat_id)
    except Exception:
        pass

    shown_text = incoming_text
    convo = await get_conversation(chat_id, CONFIG.get("context_messages", 25))
    chat_ex, gen_ex = memory.style_examples(shown_text, chat_id, CONFIG.get("max_examples", 24))
    person_info = load_person_info(chat_id)

    if assistant_mode:
        prompt = brain.build_assistant_prompt(
            chat_ex + gen_ex, convo, shown_text, chat_name, person_info, is_voice,
            owner=CONFIG.get("owner_name") or "the account owner",
            night=night, first_intro=first_intro)
        gen_fn = brain.generate_assistant
    else:
        prompt = brain.build_prompt(chat_ex, gen_ex, convo, shown_text, chat_name,
                                    None, person_info)
        gen_fn = brain.generate

    reply, status = await asyncio.to_thread(gen_fn, CONFIG, prompt, extra_instructions())
    if reply is None and status not in ("ignored",) and not status.startswith("blocked"):
        log.warning("Generation failed for %s (%s), retrying", chat_name, status)
        await asyncio.sleep(8)
        limiter.mark()
        reply, status = await asyncio.to_thread(gen_fn, CONFIG, prompt, extra_instructions())

    if reply is None and is_voice and status != "ignored":
        if now - voice_notice_at.get(chat_id, 0) > 3600:
            try:
                sent = await client.send_message(chat_id, VOICE_ASSISTANT_MSG)
                bot_sent_ids.add(sent.id)
                voice_notice_at[chat_id] = now
                log.info("Sent fallback voice notice to %s", chat_name)
                return True
            except Exception as e:
                log.error("Failed to send voice notice to %s: %s", chat_name, e)
        return False

    if reply is None:
        if status == "ignored":
            log.info("Deliberately ignored a message from %s (model decision)", chat_name)
        else:
            log.warning("Could not reply to %s - reason: %s", chat_name, status)
        return False

    recent_mine = {t.strip() for w, t in convo if w == "Me"}
    first_piece = reply.split("***")[0].strip()
    if reply.strip() in recent_mine or first_piece in recent_mine:
        log.info("Reply to %s was a verbatim repeat, regenerating", chat_name)
        limiter.mark()
        prompt2 = prompt + ("\n\nStrict note: you already wrote the following exact reply earlier in this "
                            "conversation, so do not repeat it or anything close to it: " + first_piece)
        reply2, _ = await asyncio.to_thread(gen_fn, CONFIG, prompt2, extra_instructions())
        if reply2 and reply2.split("***")[0].strip() not in recent_mine:
            reply = reply2

    notices = re.findall(r"\[(notify|urgent)\s*:\s*(.*?)\]", reply, flags=re.S | re.I)
    if notices:
        reply = re.sub(r"\[(?:notify|urgent)\s*:\s*.*?\]", "", reply, flags=re.S | re.I).strip()
        for kind, summary in notices:
            await notify_owner(kind.lower(), chat_name, summary.strip())
        if not reply:
            return True

    pieces = [p.strip() for p in reply.split("***") if p.strip()]
    for piece in pieces[:4]:
        delay = min(0.8 + len(piece) / 45.0, 2.5) + random.uniform(0.0, 0.5)
        try:
            async with client.action(chat_id, "typing"):
                await asyncio.sleep(delay)
            sent = await client.send_message(chat_id, piece)
            bot_sent_ids.add(sent.id)
            if len(bot_sent_ids) > 2000:
                bot_sent_ids.clear()
        except Exception as e:
            log.error("Failed to send to %s: %s", chat_name, e)
            return False
    if assistant_mode and first_intro:
        state["intro_sent"].append(chat_id)
        save_state(state)
    log.info("Replied to %s (%s): %s", chat_name,
             "assistant" if assistant_mode else "clone", pieces[0][:60])
    return True


ON_WORDS = {".on"}
OFF_WORDS = {".off"}
STATUS_WORDS = {".status"}
TEST_WORDS = (".test", ".t")
CONTROL_WORDS = (".c",)

HELP_TEXT = (
    "Available commands here:\n"
    ".test <message> - I reply as if the message came to me from someone (for testing)\n"
    ".c <plain words> - understands your intent: a command or a normal question it answers\n"
    ".on - enable auto-reply\n"
    ".off - disable auto-reply\n"
    ".status - show status"
)

CONTROL_PROMPT = """You interpret messages from the owner of an auto-reply Telegram bot. Understand their intent from context in any wording and any language, and convert it into JSON only, with no explanation and no formatting.
Possible actions:
- "block": they want to stop replying to a specific person. Put the name in "person".
- "unblock": they want to resume replying to a specific person. Put the name in "person".
- "instruction": any statement about their state (asleep, awake, traveling, busy...) or any general directive for reply behavior (keep replies short, don't joke, reply in English...). Put a clear phrasing the bot can apply before every reply in "text".
- "clear_instructions": clear previous instructions/state.
- "takeover": they want the bot to immediately continue a conversation in their place. If they name a person put it in "person", otherwise leave it empty (means the last conversation).
- "note": they want to save info about a specific person, or something to tell that person if they message. Put the person's name in "person" and a clear phrasing in "text".
- "stop_alarm": they are back and want to stop the emergency alarm sound.
- "status": they are asking about the bot's own status.
- "answer": the message is a question or chat, not a command - answer it yourself and put the full answer in "text".
Rules:
- There is no "unknown": if the message is a directive or a statement about their state it is "instruction"; if it is a question or normal talk it is "answer".
- When unsure between instruction and answer: does this message change how the bot replies to people? Yes = instruction, No = answer.
Examples:
"don't reply to ahmed" -> {"action": "block", "person": "ahmed"}
"you can reply to vivek" -> {"action": "unblock", "person": "vivek"}
"keep your replies shorter" -> {"action": "instruction", "text": "Make replies shorter"}
"i'm going to sleep now" -> {"action": "instruction", "text": "The owner is asleep now - tell anyone who messages that they're asleep and you'll notify them when they wake up"}
"i woke up" -> {"action": "instruction", "text": "The owner is awake now and available (ignore any previous instruction about them sleeping)"}
"delete previous instructions" -> {"action": "clear_instructions"}
"take over for me" -> {"action": "takeover", "person": ""}
"continue for me with vivek" -> {"action": "takeover", "person": "vivek"}
"note that ahmed is my classmate" -> {"action": "note", "person": "ahmed", "text": "my classmate at university"}
"i'm back, stop the alarm" -> {"action": "stop_alarm"}
"what's your status" -> {"action": "status"}
"what's the population of japan" -> {"action": "answer", "text": "Japan's population is about 124 million."}
The message: """


def status_text():
    n = memory.count_mine()
    status = "running" if state["enabled"] else "stopped"
    disabled = len(state.get("disabled_chats", []))
    ins = state.get("custom_instructions", [])
    msg = (f"Status: {status}\nMy saved messages in memory: {n}\n"
           f"Paused chats: {disabled}\nAdditional instructions: {len(ins)}")
    if ins:
        msg += "\n" + "\n".join(f"- {i}" for i in ins)
    return msg


async def find_chat_by_name(name):
    name_l = name.strip().lower()
    async for d in client.iter_dialogs(limit=200):
        ent = d.entity
        if not isinstance(ent, User) or ent.bot or ent.id == my_id:
            continue
        full = ((ent.first_name or "") + " " + (ent.last_name or "")).strip().lower()
        uname = (ent.username or "").lower()
        if name_l in full or (uname and name_l in uname):
            return d.id, (ent.first_name or ent.username or name)
    return None, None


async def run_control(event, payload):
    try:
        raw = await asyncio.to_thread(brain.ask, CONFIG, CONTROL_PROMPT + payload, 600)
    except Exception:
        log.exception("Failed to call the model for a control command")
        raw = None
    if not raw:
        await event.reply("Couldn't reach the model right now (probably out of quota) - check bot.log.")
        return
    cmd = None
    try:
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            cmd = json.loads(m.group(0))
    except Exception:
        log.warning("Model reply was not JSON, treating as a direct answer")
    if not isinstance(cmd, dict):
        await event.reply(raw.strip())
        return

    action = cmd.get("action")
    if action in ("block", "unblock"):
        person = cmd.get("person") or ""
        chat_id, found_name = await find_chat_by_name(person)
        if chat_id is None:
            await event.reply(f"Couldn't find any chat named ({person}). Check the name.")
            return
        if action == "block":
            if chat_id not in state["disabled_chats"]:
                state["disabled_chats"].append(chat_id)
            save_state(state)
            await event.reply(f"Done. I won't reply to ({found_name}) until you tell me to.")
        else:
            if chat_id in state["disabled_chats"]:
                state["disabled_chats"].remove(chat_id)
            paused_until.pop(chat_id, None)
            save_state(state)
            await event.reply(f"Done. I'll reply to ({found_name}) again.")
    elif action == "takeover":
        person = (cmd.get("person") or "").strip()
        if person:
            chat_id, found_name = await find_chat_by_name(person)
        else:
            chat_id, found_name = None, None
            async for d in client.iter_dialogs(limit=50):
                ent = d.entity
                if not isinstance(ent, User) or ent.bot or ent.id == my_id:
                    continue
                chat_id, found_name = d.id, (ent.first_name or ent.username or "?")
                break
        if chat_id is None:
            await event.reply(f"Couldn't find the chat ({person}). Check the name.")
            return
        paused_until.pop(chat_id, None)
        assistant_until.pop(chat_id, None)
        if chat_id in state["disabled_chats"]:
            state["disabled_chats"].remove(chat_id)
            save_state(state)
        incoming = ""
        async for m in client.iter_messages(chat_id, limit=20):
            if not m.out and m.text:
                incoming = m.text[:600]
                break
        await event.reply(f"OK, continuing the conversation with ({found_name}) in your place now...")
        ok = await produce_and_send(chat_id, found_name, incoming, persona="clone")
        if ok:
            last_reply_at[chat_id] = time.time()
            await event.reply(f"Replied in your place to ({found_name}).")
        else:
            await event.reply("Couldn't generate a reply - check bot.log for the reason.")
    elif action == "note":
        person = (cmd.get("person") or "").strip()
        text = (cmd.get("text") or "").strip()
        if not person or not text:
            await event.reply("Give the name and the info, e.g.: .c note that ahmed is my classmate")
            return
        chat_id, found_name = await find_chat_by_name(person)
        if chat_id is None:
            await event.reply(f"Couldn't find any chat named ({person}). Check the name.")
            return
        append_person_note(chat_id, found_name, text)
        await event.reply(f"Saved it in ({found_name})'s file:\n{text}")
    elif action == "instruction":
        text = (cmd.get("text") or payload).strip()
        state["custom_instructions"].append(text)
        save_state(state)
        await event.reply(f"Done, saved it and I'll apply it to all replies:\n{text}")
    elif action == "stop_alarm":
        stop_alarm()
        await event.reply("Done, stopped the alarm sound. Welcome back.")
    elif action == "clear_instructions":
        state["custom_instructions"] = []
        save_state(state)
        await event.reply("Cleared all additional instructions.")
    elif action == "status":
        await event.reply(status_text())
    elif action == "answer":
        await event.reply((cmd.get("text") or "").strip() or "I don't have an answer.")
    else:
        text = (cmd.get("text") or payload).strip()
        state["custom_instructions"].append(text)
        save_state(state)
        await event.reply(f"Saved it as a reply instruction:\n{text}\n(If that's not what you meant: .c clear instructions)")


async def run_test(event, payload):
    try:
        wait = limiter.wait_time()
        if wait > 0:
            await asyncio.sleep(wait)
        limiter.mark()
        chat_ex, gen_ex = memory.style_examples(payload, None, CONFIG.get("max_examples", 24))
        prompt = brain.build_prompt(chat_ex, gen_ex, [("Them", payload)], payload, "a friend")
        log.info("test: %s", payload[:60])
        reply, status = await asyncio.to_thread(brain.generate, CONFIG, prompt, extra_instructions())
        if reply:
            pieces = [p.strip() for p in reply.split("***") if p.strip()]
            await event.reply("\n".join(pieces))
        elif status == "ignored":
            await event.reply("(I'd ignore this message, like you would)")
        else:
            await event.reply(f"(Reply generation failed - reason: {status})")
    except Exception as e:
        log.exception("Test failed")
        await event.reply(f"Error during test: {e}")


async def handle_command(event, text):
    global state
    raw = text.strip()
    if raw.startswith(". "):
        raw = "." + raw[2:].lstrip()
    text = raw.lower()
    is_saved = event.chat_id == my_id
    log.info("Command received (saved=%s): %s", is_saved, raw[:60])

    if is_saved:
        for w in CONTROL_WORDS:
            if text == w or text.startswith(w + " "):
                payload = raw[len(w):].strip()
                if payload:
                    await run_control(event, payload)
                else:
                    await event.reply("Type the command after .c, e.g.: .c don't reply to john")
                return True
        for w in TEST_WORDS:
            if text == w or text.startswith(w + " "):
                payload = raw[len(w):].strip()
                if payload:
                    await run_test(event, payload)
                else:
                    await event.reply("Type the message after the command, e.g.: .test hey what's up")
                return True
        if text in ON_WORDS:
            state["enabled"] = True
            save_state(state)
            await event.reply("Auto-reply is now ON for all allowed chats.")
        elif text in OFF_WORDS:
            state["enabled"] = False
            save_state(state)
            await event.reply("Auto-reply is fully OFF.")
        elif text in STATUS_WORDS:
            await event.reply(status_text())
        else:
            await event.reply("I don't know that command.\n" + HELP_TEXT)
        return True

    if text in OFF_WORDS:
        if event.chat_id not in state["disabled_chats"]:
            state["disabled_chats"].append(event.chat_id)
            save_state(state)
        await event.delete()
        return True
    if text in ON_WORDS:
        if event.chat_id in state["disabled_chats"]:
            state["disabled_chats"].remove(event.chat_id)
            save_state(state)
        paused_until.pop(event.chat_id, None)
        await event.delete()
        return True
    return False


@client.on(events.NewMessage(outgoing=True))
async def on_outgoing(event):
    text = event.raw_text or ""
    if text.strip().startswith("."):
        if await handle_command(event, text):
            return
    if event.id in bot_sent_ids:
        return
    if not text.strip():
        return
    reply_to = None
    try:
        async for m in client.iter_messages(event.chat_id, limit=6, max_id=event.id):
            if not m.out and m.text:
                reply_to = m.text[:600]
                break
    except Exception:
        pass
    chat = await event.get_chat()
    chat_name = getattr(chat, "first_name", None) or getattr(chat, "title", "") or ""
    memory.save(event.chat_id, chat_name, event.id, True, text, reply_to)
    pause_min = CONFIG.get("pause_after_manual_message_minutes", 10)
    if event.chat_id != my_id:
        paused_until[event.chat_id] = time.time() + pause_min * 60
        assistant_until.pop(event.chat_id, None)


pending = {}


async def flush_pending(chat_id, delay):
    try:
        await asyncio.sleep(delay)
    except asyncio.CancelledError:
        return
    info = pending.pop(chat_id, None)
    if info is None:
        return
    if not state["enabled"] or chat_id in state.get("disabled_chats", []):
        return
    if time.time() < paused_until.get(chat_id, 0):
        return
    combined = "\n".join(info["texts"])
    ok = await produce_and_send(chat_id, info["name"], combined, info["voice"])
    if ok:
        last_reply_at[chat_id] = time.time()


@client.on(events.NewMessage(incoming=True))
async def on_incoming(event):
    text = event.raw_text or ""
    is_voice = bool(getattr(event.message, "voice", None)
                    or getattr(event.message, "video_note", None))
    sender = await event.get_sender()
    chat_name = getattr(sender, "first_name", None) or getattr(sender, "title", "") or "?"

    if text.strip():
        memory.save(event.chat_id, chat_name, event.id, False, text)

    if event.is_private and isinstance(sender, User) and not sender.bot \
            and event.chat_id != 777000:
        ensure_person_file(event.chat_id, chat_name, getattr(sender, "username", None))

    if not state["enabled"]:
        return
    if event.chat_id in state.get("disabled_chats", []):
        return
    if is_ignored_name(chat_name):
        return
    if not event.is_private and not CONFIG.get("reply_in_groups", False):
        return
    if isinstance(sender, User) and sender.bot:
        return
    if not chat_allowed(event.chat_id):
        return
    if not text.strip() and not is_voice:
        return
    now = time.time()
    if now < paused_until.get(event.chat_id, 0):
        return

    info = pending.get(event.chat_id)
    if info is not None:
        if text.strip():
            info["texts"].append(text)
        info["voice"] = info["voice"] or is_voice
        info["task"].cancel()
    else:
        info = {"texts": [text] if text.strip() else [],
                "name": chat_name, "voice": is_voice}
        pending[event.chat_id] = info

    base = CONFIG.get("aggregate_seconds", 6)
    cooldown = CONFIG.get("chat_cooldown_seconds", 10)
    remaining = cooldown - (now - last_reply_at.get(event.chat_id, 0))
    delay = max(base, remaining)
    info["task"] = asyncio.create_task(flush_pending(event.chat_id, delay))


async def ensure_all_people_files():
    created = 0
    try:
        async for d in client.iter_dialogs(limit=500):
            ent = d.entity
            if not isinstance(ent, User) or ent.bot or ent.id in (my_id, 777000):
                continue
            if person_file(d.id) is None:
                name = ent.first_name or ent.username or "?"
                ensure_person_file(d.id, name, getattr(ent, "username", None))
                created += 1
    except Exception:
        log.exception("Failed to create people files at startup")
        return
    if created:
        log.info("Created %d new info files in people", created)


async def catchup():
    if not state["enabled"] or not CONFIG.get("startup_catchup", True):
        return
    max_age = CONFIG.get("catchup_max_age_hours", 24) * 3600
    async for d in client.iter_dialogs(limit=80):
        ent = d.entity
        if not isinstance(ent, User) or ent.bot or ent.id == my_id:
            continue
        if d.id in state.get("disabled_chats", []) or not chat_allowed(d.id):
            continue
        msg = d.message
        if msg is None or msg.out:
            continue
        if d.unread_count <= 0:
            continue
        if not msg.date or time.time() - msg.date.timestamp() > max_age:
            continue
        name = ent.first_name or "?"
        if is_ignored_name(name):
            continue
        text = msg.text or ""
        is_voice = bool(getattr(msg, "voice", None) or getattr(msg, "video_note", None))
        if not text.strip() and not is_voice:
            continue
        log.info("Replying to a missed message from %s", name)
        if text.strip():
            memory.save(d.id, name, msg.id, False, text)
        ok = await produce_and_send(d.id, name, text, is_voice)
        if ok:
            last_reply_at[d.id] = time.time()


async def main():
    global my_id
    await client.start()
    me = await client.get_me()
    my_id = me.id
    log.info("Signed in: %s | memory messages: %d | auto-reply: %s",
             me.first_name, memory.count_mine(), state["enabled"])
    asyncio.create_task(ensure_all_people_files())
    asyncio.create_task(catchup())
    await client.run_until_disconnected()


def acquire_single_instance_lock():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        log.warning("Bot already running - not starting a second instance")
        raise SystemExit(1)
    return s


def _write_pid():
    try:
        paths.PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass


def _clear_pid():
    try:
        paths.PID_FILE.unlink()
    except OSError:
        pass


def run():
    _lock = acquire_single_instance_lock()
    _write_pid()
    atexit.register(_clear_pid)
    try:
        client.loop.run_until_complete(main())
    finally:
        _clear_pid()


if __name__ == "__main__":
    run()
