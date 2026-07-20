Telegram Personal Assistant - Source Code Version
=================================================

What is this?
-------------
This program signs into your own personal Telegram account (the same account,
not a separate bot) and replies to people on your behalf, in your own style. It
acts as a "personal assistant": it introduces itself as your assistant, writes
the way you write, passes important messages to you, and can alert you with a
sound if someone needs you urgently. The more you chat yourself, the better it
learns your style.

Everything is managed from one window with tabs. You never edit any code.


Requirements (source version)
------------------------------
This version needs Python installed (Python 3.10 or newer).
1. Install Python from python.org (tick "Add Python to PATH" during install).
2. Open a command prompt inside the program folder and run this once:
       py -3 -m pip install -r requirements.txt
   (installs wxPython, Telethon and requests.)

If you prefer a version that needs no installation, use the "program" folder
(the ready-made .exe).


How to run it
-------------
Run the file: start.bat   (or run: py run.py)
The control panel window opens with five tabs. Move between tabs with Ctrl+Tab.


First-time steps (in order)
---------------------------
Setup tab:
  1. API ID and API hash:
     - Open my.telegram.org and log in with your phone number.
     - Choose "API development tools" and create an app with any name.
     - You get a number (API ID) and a long text (API hash). Put them in the
       two fields.
  2. Phone number: your own Telegram phone number in international format,
     for example +15551234567. You can type it with Arabic digits or with
     spaces - the program cleans it up automatically.
  3. Gemini API keys:
     - Open aistudio.google.com/apikey and sign in with a Google account.
     - Press "Create API key", copy it, and paste it into the "Gemini API keys"
       field. You can put several keys separated by commas, in the order you
       want them used: when one key runs out of its daily quota, the bot moves
       to the next one automatically (same idea as the model list going from
       best to cheapest).
  4. Press "Save (and sign in if needed)" at the bottom.
     - If you are not signed in yet, Telegram sends a login code to your
       Telegram app (or by SMS). A small box asks you for that code only, and
       then for your two-step password if your account has one. It never asks
       for your phone number - that is already taken from the Setup tab. When
       done, the status shows "signed in as ...".
     - After you are signed in, the Setup tab hides the API ID, API hash and
       phone number, and shows a "Sign out of Telegram" button instead. The
       only thing left to edit there is the Gemini keys. Press "Sign out" to
       end the session; your saved settings are kept and the fields come back
       so you can sign in again.

Personality tab:
  - "Your name": how your friends know you.
  - "About you": describe who you are, your style, tone, and likes/dislikes. The
    bot uses this in every reply.
  - "Custom instructions": exact rules the bot must always follow, one per line
    (for example: "always reply in English", "keep replies short", "never share
    my location"). Press Save to apply them.

Ignored people tab:
  - Write the name of each person you do not want the bot to reply to, one name
    per line. Any chat whose name contains that text is skipped.

Settings tab:
  - "Start automatically when Windows starts": if you enable this and save, the
    bot runs silently in the background every time your computer starts. If you
    disable it and save, it stops and will only run when you start it yourself.
  - "Allow a sound alarm when urgent": if enabled and the bot decides someone
    needs you urgently, it plays a repeating alert on your device until you stop
    it.
  - Sleep hours: between the start and end hour the assistant tells people you
    are asleep. Set both numbers equal to disable this.

Run tab:
  - "Learn my style (harvest)": run this once, first thing after signing in. It
    reads your old chats and learns your style. More messages means a better
    imitation.
  - "Start the bot now": starts auto-reply in the background.
  - "Stop the bot": stops auto-reply.
  - "Activity log": shows what recently happened.


How the bot behaves
-------------------
- It replies to private chats only (not groups, not bots).
- First reply to each person: it introduces itself as your personal assistant
  and tells them they can leave a message for you, or flag something urgent.
- If you type in a chat yourself, it stays quiet there for a while (you're here).
- If someone needs you, it sends you a short summary in "Saved Messages". For an
  urgent case it sends an alert plus a sound (if that setting is on).
- Replies match the language the other person writes in.


Control from inside Telegram (optional)
---------------------------------------
While the bot is running you can control it by sending commands to your own
"Saved Messages":
  .on            enable auto-reply
  .off           disable auto-reply completely
  .status        show status
  .test <text>   test how the bot would reply to you
  .c <plain text> free commands it understands in plain language, such as:
       .c i'm going to sleep
       .c i'm awake
       .c don't reply to john
       .c note that sarah is my coworker
       .c stop the alarm
Inside a specific chat: send .off to stop replies there only (your command is
deleted automatically), and .on to resume.

You can also edit each person's info by hand: every person has a text file
inside the data\people folder, named with the chat id then their name. Write in
it anything you want the bot to know.


Where your data lives
----------------------
All your data is local, in a private folder inside your Windows profile:
  C:\Users\<your name>\AppData\Roaming\TelegramAssistant
It holds: config.json (your settings and keys - stored encrypted, only your
Windows account can read it), me.session (Telegram session), memory.db (your
style memory), people (per-person files), bot.log (log), state.json (run
state). If an older version kept a "data" folder next to the program, its
contents are moved to this new place automatically on the first run.

Important: never share that folder or the me.session file with anyone -
whoever gets it can access your account. This version ships with no data at
all; everything created stays only on your machine.


Notes
-----
- Don't run two copies of the bot at the same time (one Telegram session).
- Telegram tolerates quiet personal auto-replies, but spam can get an account
  banned. This program is designed to be quiet and human.
- The "Help" button inside the program opens this same guide any time.
