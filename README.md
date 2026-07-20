# Telegram Personal Assistant 🤖💬

![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-green)
![Accessibility](https://img.shields.io/badge/accessibility-NVDA%20friendly-8A2BE2)

An AI assistant that signs into **your own personal Telegram account** (not a separate bot) and replies to people on your behalf — in *your* style. It introduces itself as your assistant, passes important messages to you, and can wake you up with a sound alarm when something is truly urgent.

Everything is managed from one accessible control panel with tabs. **You never edit any code.**

> 🦯 **Built accessibility-first:** the whole interface was designed to work flawlessly with the NVDA screen reader — every field is properly labeled and everything is reachable by keyboard — while still looking good for sighted users.

---

## ✨ What it does

- 🗣️ **Talks like you** — learns your writing style from your real message history ("harvest"), then imitates your tone, language and dialect per contact.
- 🤝 **Assistant mode** — introduces itself honestly as your personal assistant, answers questions about you, and takes messages.
- 📩 **Message relay** — when someone needs *you*, it sends a summary to your Saved Messages.
- 🚨 **Emergency alarm** — a real, repeating sound alarm on your PC for true emergencies (optional).
- 😴 **Sleep mode** — during your sleep hours it tells people you're asleep and offers to notify you when you wake up.
- 🌐 **Speaks every language** — replies in whatever language and dialect each person writes in.
- 🔑 **Smart quota handling** — accepts multiple free Gemini API keys and rotates keys *and* models automatically when a daily quota runs out.
- 🧠 **Per-person memory** — keeps a small editable text file of facts about each contact.
- 💬 **Natural-language remote control** — command it from your own Saved Messages in plain language: `.c i'm going to sleep`, `.c don't reply to john`, `.c stop the alarm`…

## 🖥️ The control panel

Five tabs, zero code:

| Tab | What you do there |
|---|---|
| ⚙️ **Setup** | Telegram API keys, phone number, Gemini keys, sign in/out |
| 🎭 **Personality** | Your name, who you are, and hard rules the bot must follow |
| 🙈 **Ignored people** | People the bot must never answer |
| 🔧 **Settings** | Auto-start with Windows, alarm on/off, sleep hours |
| ▶️ **Run** | Learn your style, start/stop the bot, live activity log |

Color-coded for sighted users (green = running, red = stopped, semantic button colors) and fully labeled for screen-reader users — the same window works for both.

## 🚀 Getting started

**Option A — no installation:** grab `TelegramAssistant.exe` from the [Releases](../../releases) page and run it.

**Option B — from source:**

```bat
py -3 -m pip install -r requirements.txt
start.bat
```

Requires Python 3.10+ on Windows.

Then, inside the app:

1. **Setup tab** — paste your Telegram **API ID** and **API hash** (from [my.telegram.org](https://my.telegram.org) → *API development tools*), your phone number, and one or more free **Gemini API keys** (from [aistudio.google.com/apikey](https://aistudio.google.com/apikey)).
2. Press **Save** — Telegram sends you a login code, the app asks for it (and your two-step password if you have one).
3. **Run tab** — press **Learn my style (harvest)** once, then **Start the bot**.

Full step-by-step instructions live in [README.txt](README.txt), which is also the in-app **Help** button.

## 🔒 Privacy

All your data stays **on your machine**, in `%AppData%\TelegramAssistant`: your settings, Telegram session, style memory and logs. Nothing is uploaded anywhere except the API calls to Telegram and Google Gemini. Never share that folder — especially `me.session` — with anyone.

## ⚠️ Fair-use note

This is a *userbot*: it automates your personal account. Telegram tolerates quiet, human-like personal auto-replies, but spam gets accounts banned. This program is deliberately quiet: private chats only, one reply per burst of messages, cooldowns, and it goes silent the moment you type in a chat yourself.

## 📄 License

[MIT](LICENSE) — do whatever you want, just keep the notice.
