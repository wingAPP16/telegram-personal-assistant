# -*- coding: utf-8 -*-
"""Control panel (wxPython), built to work well with the NVDA screen reader."""
import threading

import wx

import autostart
import paths
import procctl
import tg_tasks

APP_TITLE = "Telegram Personal Assistant - Control Panel"

# Visual theme. Colors only — the layout, the controls and the tab order are
# exactly the same as before, so NVDA users notice no difference at all.
CLR_BG = wx.Colour(0xF2, 0xF5, 0xFA)          # soft blue-gray window background
CLR_LABEL = wx.Colour(0x1F, 0x3A, 0x5F)       # dark navy for field labels
CLR_NOTE = wx.Colour(0x4A, 0x5A, 0x70)        # muted slate for hint paragraphs
CLR_OK = wx.Colour(0x1E, 0x7D, 0x32)          # green (running / signed in)
CLR_BAD = wx.Colour(0xB7, 0x1C, 0x1C)         # red (stopped / signed out)
CLR_BTN_PRIMARY = wx.Colour(0x15, 0x65, 0xC0)  # blue - Save
CLR_BTN_START = wx.Colour(0x2E, 0x7D, 0x32)    # green - Start
CLR_BTN_STOP = wx.Colour(0xC6, 0x28, 0x28)     # red - Stop
CLR_BTN_ACCENT = wx.Colour(0xEF, 0x6C, 0x00)   # orange - Harvest
CLR_BTN_NEUTRAL = wx.Colour(0x45, 0x5A, 0x64)  # gray-blue - Help / Sign out
CLR_LOG_BG = wx.Colour(0x1E, 0x1E, 0x2E)       # terminal-style activity log
CLR_LOG_FG = wx.Colour(0xD8, 0xE0, 0xF0)
CLR_WHITE = wx.Colour(0xFF, 0xFF, 0xFF)


def paint_button(btn, colour):
    btn.SetBackgroundColour(colour)
    btn.SetForegroundColour(CLR_WHITE)


def make_bold(ctrl):
    f = ctrl.GetFont()
    f.MakeBold()
    ctrl.SetFont(f)

# Arabic-Indic and Eastern Arabic-Indic digits mapped to ASCII digits.
_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def ascii_digits(text):
    return (text or "").translate(_DIGITS_MAP)


def normalize_phone(raw):
    """Accepts a phone typed with Arabic digits, spaces, dashes or 00 prefix and
    returns clean international format (+9665...)."""
    t = ascii_digits(raw)
    t = "".join(ch for ch in t if ch.isdigit() or ch == "+")
    if t.startswith("00"):
        t = "+" + t[2:]
    if t and not t.startswith("+"):
        t = "+" + t
    return t


def normalize_code(raw):
    return "".join(ch for ch in ascii_digits(raw) if ch.isdigit())


def add_field(parent, sizer, label_text, make_ctrl, hint=None):
    """Adds a visible label and the control it names. The label MUST be created
    before the control (make_ctrl is a factory, not a ready control): NVDA names
    an edit box after the static text created immediately before it, so creating
    the control first shifts every field's announced name by one."""
    lbl = wx.StaticText(parent, label=label_text)
    lbl.SetForegroundColour(CLR_LABEL)
    make_bold(lbl)
    ctrl = make_ctrl()
    sizer.Add(lbl, 0, wx.LEFT | wx.TOP, 8)
    ctrl.SetName(label_text)
    if hint and isinstance(ctrl, wx.TextCtrl) and not (ctrl.GetWindowStyle() & wx.TE_MULTILINE):
        ctrl.SetHint(hint)
    sizer.Add(ctrl, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
    ctrl.field_label = lbl
    return ctrl


class MainFrame(wx.Frame):
    def __init__(self):
        super().__init__(None, title=APP_TITLE, size=(760, 680))
        self.cfg = paths.load_config()
        self.state = paths.load_state()
        self._busy = False

        panel = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        self.nb = wx.Notebook(panel)
        outer.Add(self.nb, 1, wx.EXPAND | wx.ALL, 6)

        self._build_setup_tab()
        self._build_personality_tab()
        self._build_ignored_tab()
        self._build_settings_tab()
        self._build_run_tab()

        bar = wx.BoxSizer(wx.HORIZONTAL)
        self.save_btn = wx.Button(panel, label="&Save (and sign in if needed)")
        self.help_btn = wx.Button(panel, label="&Help")
        self.save_btn.Bind(wx.EVT_BUTTON, self.on_save)
        self.help_btn.Bind(wx.EVT_BUTTON, self.on_help)
        bar.Add(self.save_btn, 0, wx.ALL, 6)
        bar.Add(self.help_btn, 0, wx.ALL, 6)
        outer.Add(bar, 0, wx.ALIGN_LEFT)

        panel.SetSizer(outer)
        self._apply_theme(panel)
        self._load_into_fields()

        self.CreateStatusBar()
        self.SetStatusText("Ready")
        self.Centre()
        self._refresh_login_status()
        self._refresh_run_status()

    # ---------- theme ----------
    def _apply_theme(self, root_panel):
        """Colors only. Walks the finished window tree and paints it: panels get
        a soft background, hint paragraphs a muted slate, buttons semantic
        colors, and the activity log a terminal look. No control is added,
        removed or reordered here."""
        root_panel.SetBackgroundColour(CLR_BG)
        for i in range(self.nb.GetPageCount()):
            self.nb.GetPage(i).SetBackgroundColour(CLR_BG)

        def walk(w):
            for child in w.GetChildren():
                if isinstance(child, wx.StaticText) and \
                        child.GetForegroundColour() != CLR_LABEL:
                    child.SetForegroundColour(CLR_NOTE)
                walk(child)
        walk(root_panel)

        paint_button(self.save_btn, CLR_BTN_PRIMARY)
        paint_button(self.help_btn, CLR_BTN_NEUTRAL)
        paint_button(self.login_btn, CLR_BTN_PRIMARY)
        paint_button(self.signout_btn, CLR_BTN_NEUTRAL)
        paint_button(self.start_btn, CLR_BTN_START)
        paint_button(self.stop_btn, CLR_BTN_STOP)
        paint_button(self.harvest_btn, CLR_BTN_ACCENT)

        for status in (self.run_status, self.login_status):
            make_bold(status)
        self.activity.SetBackgroundColour(CLR_LOG_BG)
        self.activity.SetForegroundColour(CLR_LOG_FG)
        log_font = wx.Font(10, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL,
                           wx.FONTWEIGHT_NORMAL)
        self.activity.SetFont(log_font)

    # ---------- tabs ----------
    def _build_setup_tab(self):
        p = wx.Panel(self.nb)
        s = wx.BoxSizer(wx.VERTICAL)
        self.api_id = add_field(p, s, "API ID", lambda: wx.TextCtrl(p),
                                hint="numbers only, e.g. 1234567")
        self.api_hash = add_field(p, s, "API hash", lambda: wx.TextCtrl(p))
        self.phone = add_field(p, s, "Phone number (international, with country code)",
                               lambda: wx.TextCtrl(p), hint="e.g. +15551234567")
        self.gemini_keys = add_field(
            p, s, "Gemini API keys (in order, separated by commas)",
            lambda: wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 70)))
        self.setup_note = wx.StaticText(p, label=(
            "Fill the fields above, then press Save at the bottom. The first time, "
            "Telegram will send you a login code: you will be asked only for that code, "
            "then for your two-step password if your account has one."))
        s.Add(self.setup_note, 0, wx.ALL, 8)

        self.login_status = wx.StaticText(p, label="Sign-in status: unknown")
        s.Add(self.login_status, 0, wx.ALL, 8)
        self.login_btn = wx.Button(p, label="Sign in to Telegram now")
        self.login_btn.Bind(wx.EVT_BUTTON, self.on_login)
        s.Add(self.login_btn, 0, wx.ALL, 6)
        self.signout_btn = wx.Button(p, label="Sign out of Telegram")
        self.signout_btn.Bind(wx.EVT_BUTTON, self.on_signout)
        s.Add(self.signout_btn, 0, wx.ALL, 6)
        self.signout_btn.Hide()

        self._tg_fields = (self.api_id, self.api_hash, self.phone)
        self.setup_sizer = s
        p.SetSizer(s)
        self.nb.AddPage(p, "Setup")

    def _build_personality_tab(self):
        p = wx.Panel(self.nb)
        s = wx.BoxSizer(wx.VERTICAL)
        self.owner_name = add_field(
            p, s, "Your name (how your friends know you)", lambda: wx.TextCtrl(p),
            hint="e.g. Alex")
        s.Add(wx.StaticText(p, label=(
            "About you: describe who you are, your writing style, tone, and things you like or "
            "dislike. The bot uses this in every reply.")), 0, wx.LEFT | wx.TOP, 8)
        self.persona_notes = add_field(
            p, s, "About you and your personality",
            lambda: wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 170)))
        s.Add(wx.StaticText(p, label=(
            "Custom instructions: exact rules the bot must always follow, one per line "
            "(for example: always reply in English; keep replies short; never share my location).")),
            0, wx.LEFT | wx.TOP, 8)
        self.custom_instructions = add_field(
            p, s, "Custom instructions the bot always follows (one per line)",
            lambda: wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 150)))
        p.SetSizer(s)
        self.nb.AddPage(p, "Personality")

    def _build_ignored_tab(self):
        p = wx.Panel(self.nb)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=(
            "Write the name of each person you want the bot to ignore on its own line. Any chat "
            "whose name contains that text will not be answered by the bot.")), 0, wx.ALL, 8)
        self.ignored_names = add_field(
            p, s, "Ignored people (one name per line)",
            lambda: wx.TextCtrl(p, style=wx.TE_MULTILINE, size=(-1, 320)))
        p.SetSizer(s)
        self.nb.AddPage(p, "Ignored people")

    def _build_settings_tab(self):
        p = wx.Panel(self.nb)
        s = wx.BoxSizer(wx.VERTICAL)
        self.autostart_cb = wx.CheckBox(
            p, label="Start the bot automatically in the background when Windows starts")
        self.alarm_cb = wx.CheckBox(
            p, label="Allow the bot to play a sound alarm when a message is urgent")
        for cb in (self.autostart_cb, self.alarm_cb):
            s.Add(cb, 0, wx.ALL, 10)
        s.Add(wx.StaticText(p, label=(
            "Sleep hours: between the start and end hour the assistant tells people you are asleep. "
            "Set both to the same number to disable this.")), 0, wx.ALL, 8)
        self.sleep_start = add_field(
            p, s, "Sleep start hour (0 to 23)", lambda: wx.SpinCtrl(p, min=0, max=23))
        self.sleep_end = add_field(
            p, s, "Sleep end hour (0 to 23)", lambda: wx.SpinCtrl(p, min=0, max=23))
        p.SetSizer(s)
        self.nb.AddPage(p, "Settings")

    def _build_run_tab(self):
        p = wx.Panel(self.nb)
        s = wx.BoxSizer(wx.VERTICAL)
        self.run_status = wx.StaticText(p, label="Bot status: ...")
        s.Add(self.run_status, 0, wx.ALL, 10)

        row = wx.BoxSizer(wx.HORIZONTAL)
        self.start_btn = wx.Button(p, label="Start the bot now")
        self.stop_btn = wx.Button(p, label="Stop the bot")
        self.start_btn.Bind(wx.EVT_BUTTON, self.on_start)
        self.stop_btn.Bind(wx.EVT_BUTTON, self.on_stop)
        row.Add(self.start_btn, 0, wx.ALL, 6)
        row.Add(self.stop_btn, 0, wx.ALL, 6)
        s.Add(row, 0, wx.ALIGN_LEFT)

        self.harvest_btn = wx.Button(p, label="Learn my style from my old messages (harvest)")
        self.harvest_btn.Bind(wx.EVT_BUTTON, self.on_harvest)
        s.Add(self.harvest_btn, 0, wx.ALL, 6)

        s.Add(wx.StaticText(p, label="Activity log:"), 0, wx.LEFT | wx.TOP, 8)
        self.activity = wx.TextCtrl(
            p, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(-1, 240))
        self.activity.SetName("Activity log")
        s.Add(self.activity, 1, wx.EXPAND | wx.ALL, 8)
        p.SetSizer(s)
        self.nb.AddPage(p, "Run")

    # ---------- load / collect ----------
    def _load_into_fields(self):
        c = self.cfg
        self.api_id.SetValue(str(c.get("telegram_api_id") or ""))
        self.api_hash.SetValue(c.get("telegram_api_hash") or "")
        self.phone.SetValue(c.get("phone_number") or "")
        keys = [c.get("gemini_api_key") or ""] + list(c.get("gemini_api_keys_extra") or [])
        self.gemini_keys.SetValue(", ".join(k for k in keys if k))
        self.owner_name.SetValue(c.get("owner_name") or "")
        self.persona_notes.SetValue(c.get("persona_notes") or "")
        self.custom_instructions.SetValue("\n".join(self.state.get("custom_instructions") or []))
        self.ignored_names.SetValue("\n".join(c.get("ignored_names") or []))
        self.autostart_cb.SetValue(bool(c.get("autostart")))
        self.alarm_cb.SetValue(bool(c.get("emergency_alarm_enabled", True)))
        self.sleep_start.SetValue(int(c.get("sleep_start_hour") or 0))
        self.sleep_end.SetValue(int(c.get("sleep_end_hour") or 0))

    def _parse_api_id(self):
        digits = "".join(ch for ch in ascii_digits(self.api_id.GetValue())
                         if ch.isascii() and ch.isdigit())
        return int(digits) if digits else 0

    def _collect(self):
        def lines(text):
            return [x.strip() for x in text.splitlines() if x.strip()]
        api_id = self._parse_api_id()
        self.cfg["telegram_api_id"] = api_id
        self.cfg["telegram_api_hash"] = self.api_hash.GetValue().strip()
        self.cfg["phone_number"] = normalize_phone(self.phone.GetValue())
        keys = [k.strip() for k in self.gemini_keys.GetValue().replace("\n", ",").split(",")
                if k.strip()]
        self.cfg["gemini_api_key"] = keys[0] if keys else ""
        self.cfg["gemini_api_keys_extra"] = keys[1:]
        self.cfg["owner_name"] = self.owner_name.GetValue().strip()
        self.cfg["persona_notes"] = self.persona_notes.GetValue().strip()
        self.cfg["ignored_names"] = lines(self.ignored_names.GetValue())
        self.cfg["autostart"] = self.autostart_cb.GetValue()
        self.cfg["emergency_alarm_enabled"] = self.alarm_cb.GetValue()
        self.cfg["sleep_start_hour"] = self.sleep_start.GetValue()
        self.cfg["sleep_end_hour"] = self.sleep_end.GetValue()
        self.state["custom_instructions"] = lines(self.custom_instructions.GetValue())

    def _save_all(self):
        self._collect()
        paths.save_config(self.cfg)
        paths.save_state(self.state)
        try:
            autostart.apply(self.cfg["autostart"])
        except OSError as e:
            wx.MessageBox(f"Could not set auto-start: {e}", "Warning", wx.OK | wx.ICON_WARNING)

    # ---------- smart save ----------
    def on_save(self, _evt):
        if self._busy:
            return
        self._save_all()
        if procctl.is_running():
            procctl.stop()
            wx.MilliSleep(700)
            procctl.start()
            self._log("Settings saved and the bot was restarted to apply them.")
            self.SetStatusText("Saved and restarted")
            self._refresh_run_status()
            return
        if not self.cfg["telegram_api_id"] or not self.cfg["telegram_api_hash"]:
            self._log("Settings saved. Add your Telegram API ID and hash to sign in.")
            self.SetStatusText("Saved")
            return
        self._set_busy(True, "Saving and checking sign-in...")

        def worker():
            ok, _ = tg_tasks.is_logged_in(self.cfg["telegram_api_id"], self.cfg["telegram_api_hash"])
            if ok:
                wx.CallAfter(self._after_save_logged_in)
            else:
                wx.CallAfter(self._begin_login_flow, True)

        threading.Thread(target=worker, daemon=True).start()

    def _after_save_logged_in(self):
        self._set_busy(False)
        self._log("Settings saved. You are signed in.")
        self.SetStatusText("Saved")
        self._refresh_login_status()

    # ---------- sign in ----------
    def _apply_login_ui(self, signed_in, name):
        """Signed in: hide the Telegram fields and the sign-in button, show only
        the Gemini keys and a Sign out button. Signed out: show everything."""
        for ctrl in self._tg_fields:
            ctrl.field_label.Show(not signed_in)
            ctrl.Show(not signed_in)
        self.setup_note.Show(not signed_in)
        self.login_btn.Show(not signed_in)
        self.signout_btn.Show(bool(signed_in))
        self.save_btn.SetLabel("&Save" if signed_in else "&Save (and sign in if needed)")
        self.login_status.SetLabel(
            f"Sign-in status: signed in as {name}" if signed_in
            else "Sign-in status: not signed in")
        self.login_status.SetForegroundColour(CLR_OK if signed_in else CLR_BAD)
        self.login_status.Refresh()
        self.setup_sizer.Layout()

    def _refresh_login_status(self):
        api_id = self._parse_api_id()
        api_hash = self.api_hash.GetValue().strip()
        if not api_id or not api_hash:
            self._apply_login_ui(False, None)
            self.login_status.SetLabel("Sign-in status: enter your keys first")
            return
        self.login_status.SetLabel("Sign-in status: checking...")

        def worker():
            try:
                ok, name = tg_tasks.is_logged_in(api_id, api_hash)
            except Exception:
                ok, name = False, None
            wx.CallAfter(self._apply_login_ui, ok, name)

        threading.Thread(target=worker, daemon=True).start()

    def on_signout(self, _evt):
        if self._busy:
            return
        if wx.MessageBox(
                "Sign out of Telegram? The bot will stop, and next time you will need "
                "a new login code. Your saved settings are kept.",
                "Confirm sign out", wx.YES_NO | wx.ICON_QUESTION) != wx.YES:
            return
        if procctl.is_running():
            procctl.stop()
        self._set_busy(True, "Signing out...")
        api_id = self.cfg["telegram_api_id"]
        api_hash = self.cfg["telegram_api_hash"]

        def worker():
            tg_tasks.logout(api_id, api_hash)
            wx.CallAfter(self._signout_done)

        threading.Thread(target=worker, daemon=True).start()

    def _signout_done(self):
        self._set_busy(False)
        self._log("Signed out of Telegram.")
        self._apply_login_ui(False, None)
        self._refresh_run_status()

    def _ask_main(self, message, title, is_password=False):
        box = {}
        ev = threading.Event()

        def show():
            dlg = wx.PasswordEntryDialog(self, message, title) if is_password \
                else wx.TextEntryDialog(self, message, title)
            box["v"] = dlg.GetValue().strip() if dlg.ShowModal() == wx.ID_OK else ""
            dlg.Destroy()
            ev.set()

        wx.CallAfter(show)
        ev.wait()
        return box.get("v", "")

    def on_login(self, _evt):
        if self._busy:
            return
        self._save_all()
        self._begin_login_flow(False)

    def _begin_login_flow(self, already_busy):
        missing = []
        if not self.cfg["telegram_api_id"]:
            missing.append("API ID (must be a number)")
        if not self.cfg["telegram_api_hash"]:
            missing.append("API hash")
        if not self.cfg.get("phone_number"):
            missing.append("Phone number")
        if missing:
            self._set_busy(False)
            wx.MessageBox("Please fill this in the Setup tab first: " + " and ".join(missing),
                          "Note", wx.OK | wx.ICON_INFORMATION)
            self.nb.SetSelection(0)
            self.api_id.SetFocus()
            return
        if procctl.is_running():
            self._set_busy(False)
            wx.MessageBox("Stop the bot first before signing in.", "Note",
                          wx.OK | wx.ICON_INFORMATION)
            return
        if not already_busy:
            self._set_busy(True, "Signing in...")
        else:
            self.SetStatusText("Signing in...")

        api_id = self.cfg["telegram_api_id"]
        api_hash = self.cfg["telegram_api_hash"]
        phone = self.cfg["phone_number"]

        def phone_cb():
            return phone

        def code_cb():
            return normalize_code(self._ask_main("Login code:", "Login code"))

        def password_cb():
            return self._ask_main("Two-step password:", "Password", is_password=True)

        def worker():
            ok, result = tg_tasks.login(api_id, api_hash, phone_cb, code_cb, password_cb)
            wx.CallAfter(self._login_done, ok, result)

        threading.Thread(target=worker, daemon=True).start()

    def _login_done(self, ok, result):
        self._set_busy(False)
        if ok:
            self._log(f"Signed in as {result}.")
            wx.MessageBox(f"Signed in as {result}.", "Done", wx.OK)
        else:
            self._log(f"Sign-in failed: {result}")
            wx.MessageBox(f"Sign-in failed:\n{result}", "Error", wx.OK | wx.ICON_ERROR)
        self._refresh_login_status()

    # ---------- harvest ----------
    def on_harvest(self, _evt):
        if self._busy:
            return
        self._save_all()
        if procctl.is_running():
            wx.MessageBox("Stop the bot first before harvesting.", "Note",
                          wx.OK | wx.ICON_INFORMATION)
            return
        self._set_busy(True, "Harvesting from your messages...")
        api_id = self.cfg["telegram_api_id"]
        api_hash = self.cfg["telegram_api_hash"]
        per_chat = self.cfg.get("harvest_per_chat", 400)

        def progress(msg):
            wx.CallAfter(self._log, msg)

        def worker():
            ok, result = tg_tasks.harvest(api_id, api_hash, per_chat, progress)
            wx.CallAfter(self._harvest_done, ok, result)

        threading.Thread(target=worker, daemon=True).start()

    def _harvest_done(self, ok, result):
        self._set_busy(False)
        self._log(result)
        wx.MessageBox(result, "Harvest", wx.OK if ok else wx.OK | wx.ICON_ERROR)

    # ---------- start / stop ----------
    def on_start(self, _evt):
        self._save_all()
        if not self.cfg["gemini_api_key"]:
            wx.MessageBox("Enter your Gemini API key first.", "Note", wx.OK | wx.ICON_INFORMATION)
            return
        ok, _ = tg_tasks.is_logged_in(self.cfg["telegram_api_id"], self.cfg["telegram_api_hash"]) \
            if self.cfg["telegram_api_id"] else (False, None)
        if not ok:
            wx.MessageBox("Sign in to Telegram first from the Setup tab.", "Note",
                          wx.OK | wx.ICON_INFORMATION)
            return
        self.state["enabled"] = True
        paths.save_state(self.state)
        if procctl.start():
            self._log("Bot started - it is now running in the background.")
        else:
            self._log("The bot is already running.")
        self._refresh_run_status()

    def on_stop(self, _evt):
        procctl.stop()
        self._log("Bot stopped.")
        self._refresh_run_status()

    def _refresh_run_status(self):
        running = procctl.is_running()
        self.run_status.SetLabel("Bot status: running" if running else "Bot status: stopped")
        self.run_status.SetForegroundColour(CLR_OK if running else CLR_BAD)
        self.run_status.Refresh()
        self.start_btn.Enable(not running)
        self.stop_btn.Enable(running)

    # ---------- help ----------
    def on_help(self, _evt):
        try:
            text = paths.README_FILE.read_text(encoding="utf-8-sig")
        except OSError:
            text = "Could not find the README.txt help file next to the program."
        dlg = wx.Dialog(self, title="Help - How the program works", size=(700, 580))
        s = wx.BoxSizer(wx.VERTICAL)
        tc = wx.TextCtrl(dlg, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2)
        tc.SetName("Program help")
        tc.SetValue(text)
        tc.SetInsertionPoint(0)
        s.Add(tc, 1, wx.EXPAND | wx.ALL, 8)
        close = wx.Button(dlg, wx.ID_OK, "Close")
        s.Add(close, 0, wx.ALIGN_CENTER | wx.ALL, 8)
        dlg.SetSizer(s)
        tc.SetFocus()
        dlg.ShowModal()
        dlg.Destroy()

    # ---------- helpers ----------
    def _set_busy(self, busy, msg=""):
        self._busy = busy
        for b in (self.login_btn, self.signout_btn, self.harvest_btn,
                  self.start_btn, self.stop_btn, self.save_btn):
            b.Enable(not busy)
        if not busy:
            self._refresh_run_status()
        self.SetStatusText(msg or ("Busy..." if busy else "Ready"))

    def _log(self, msg):
        self.activity.AppendText(msg + "\n")
        self.SetStatusText(msg[:80])


def run():
    app = wx.App(False)
    frame = MainFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    run()
