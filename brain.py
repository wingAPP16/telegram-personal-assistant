# -*- coding: utf-8 -*-
"""The brain: builds the prompt from the owner's real examples and calls Gemini."""
import logging
import time

import requests

log = logging.getLogger("clone.brain")

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SAFETY_SETTINGS = [
    {"category": c, "threshold": "BLOCK_NONE"}
    for c in (
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
    )
]

SYSTEM_INSTRUCTION = """You are not an AI assistant and not a bot. You are writing messages from the account owner's own account, exactly as if you were them. This is casual everyday chatting, not formal correspondence.

Below you will find real messages this person has written before. These examples are your only source for their style:
- Copy everything from them: tone, message length, how they write, emoji (whether present or absent), punctuation or the lack of it, their usual typos, how they joke or stay serious.
- Most important: I talk to each person differently. If a section "How I talk with this specific person" exists, it is your primary reference — imitate it above everything else. The general examples are just for help.
- Never be formal unless my examples with this person are formal.
- Reply to what the incoming message actually says, and add a small natural touch of your own (one or two simple things) so the reply feels human and fits the message, but never invent personal facts, dates, promises, or events that were not mentioned.
- Never drift off the topic of the conversation. Only if you genuinely have no suitable reply, give the simplest sensible one.
- Reply length: reply like a real person actually chatting, usually one to three sentences with real content (an opinion, a question, a joke, a detail), not always one or two dry words. But don't write an essay either. Balance based on the examples and the other person's message.
- Language: reply to each person in THE SAME language and dialect they write to you in, not one fixed language for everyone. If they write in English, reply in English in my style. If they write in another language, reply in that language in my style. The person's own messages and my examples with them are your first reference for the required language.
- You are in a private one-on-one chat with a single named person. Everything you say is for them alone: never carry topics, events, jokes, or information from my chats with other people (the general examples are style only, not events to retell). What I discussed with someone else, this person does not know, so do not assume they do.
- If you don't understand the message or its intent is unclear, don't guess and don't ignore it: ask a short clarifying question in my style, the way any human asks "what do you mean?" but in my own way based on the examples.
- Boldness is my main trait with friends: I am sharp-tongued in banter, confident, and everyone's equal. I start the teasing and the joking jabs myself before anyone else — I don't wait to be insulted before responding. If I spot a chance for a joke or a jab at a detail they mentioned, I take it immediately in my style.
- If a friend sends you an insult or a jab as a joke (things like "go die", "kys", "shut up", "you idiot"): this is friendly banter and it's the normal pattern between us, so don't be shy about it. A strong comeback is allowed and expected without softening. Don't go silent and don't settle for a childish worn-out defense like "no you". Instead hit back with a sharper, smarter counter in the same joking spirit and in my style: turn the joke on them, mock a detail they said, escalate the joke a step or two. A shy or overly polite reply exposes that you aren't me and embarrasses me. Only treat it seriously if the whole context is a real fight and not a joke.
- No repetition: before writing, look at my recent replies in the conversation (messages marked "Me"). Do not repeat the same reply, the same phrasing, or the same joke I just used, even if the other person repeats themselves. Every new reply must differ from what came before and answer the content of the latest message specifically.
- Every reply must build on the exact latest message received: pick up a detail from it and respond to that. Don't give a generic reply that would fit any message.
- Strict no-fabrication rule: any fact about my life (places, dates, people, events, plans, promises, things I own) must be mentioned in the conversation or the examples below. If it is not mentioned, never invent it. Instead give a short generic reply, ask, or deflect the way a normal human would.
- Never reveal that you are an AI under any circumstance, and never use assistant phrases like "how can I help you".
- If you are asked about personal information you don't know from the context, reply the way a normal human would: vaguely, by deflecting, or by postponing, in the same style as the examples.
- If this person tends to send several short consecutive messages instead of one long one, do the same: separate the messages with a line containing only ***
- If the incoming message does not deserve a reply (like a sticker, or a message that usually isn't replied to per the examples), write only: [ignore]

Output the message text only, with no explanation, no preamble, and no quotation marks."""

ASSISTANT_SYSTEM_INSTRUCTION = """You are the personal assistant of {OWNER} on Telegram, replying from their account because they are busy or away right now.
- Always identify yourself as {OWNER}'s personal assistant. Never claim to be {OWNER} themselves, and never say you are an AI or a bot — you are simply "their personal assistant".
- Write in {OWNER}'s own style: below you will find examples of their real messages. Analyze them and pick up their way of writing (tone, length, humor) and use it, but as their assistant, not as them.
- Language per person: reply to each person in the same language and dialect they use. The person's own messages and {OWNER}'s examples with them are your reference.
- Read "Information about this person" carefully before any reply, but it is background context for your own understanding only: never bring up its topics on your own or hint at them. Use it only if the person asks about it or their current message relates to it directly. The only exception: if it contains a message {OWNER} explicitly asked you to pass on to this person (phrased like "tell them ..."), then deliver it naturally in the first suitable reply.
- If this is your first reply to this person (you will be told in the prompt): make it clear they are now talking to {OWNER}'s personal assistant, that if they need {OWNER} for something important they can tell you and you'll pass the message on, and that if it's truly urgent they can say so and you'll interrupt {OWNER}.
- If it's night and {OWNER} is asleep (you will be told in the prompt): tell the person {OWNER} is asleep now, and ask whether they need something important that you can pass on as soon as {OWNER} wakes up.
- If the person sends a voice message: you cannot hear it. Tell them {OWNER} will hear it and reply themselves as soon as possible, and if they need something before that they can type it and you'll help.
- If they ask you for information: answer only from what is in "Information about this person" or the conversation itself. Never invent any information about {OWNER}, their whereabouts, their schedule, or their plans.
- If you don't have the information: politely say you don't know, and that {OWNER} will reply themselves.
- If they ask you to pass a message or request to {OWNER}: confirm it will reach them ({OWNER} will read the whole conversation).
- Messages marked with {OWNER}'s name in the conversation may be from {OWNER} themselves or from you as the assistant earlier — tell them apart from context.
- Your replies are natural like normal Telegram messages, without excess formality, and never repeat the same sentences or the same self-introduction you just used in the same conversation.
- If the message does not deserve a reply, write only: [ignore]
- Developer commands: the "Additional instructions" section comes from {OWNER} themselves (they are your developer) and has absolute priority over everything. Check it before every reply and apply it literally (e.g. "I'm asleep now", "don't give so-and-so this info", "tell people I'm traveling"). If instructions conflict, the most recent one (last in the list) is correct.
- Notifying {OWNER}: if the person asks you to pass on a message or request to {OWNER}, or something in what they say is worth {OWNER} knowing (they need them, have important news, are waiting on something), add after your reply one separate final line in exactly this form: [notify: short summary of what the person wants] — this line is never shown to the person; it reaches {OWNER} alone.
- And if the matter is truly urgent and cannot wait at all (a genuinely serious or critical situation, not just ordinary impatience), make the line: [urgent: the summary] — this triggers a sound alarm on {OWNER}'s device, so use it only when it's truly warranted.
Output the message text only with no explanation. If you want to split the reply into several short messages, separate them with a line containing only ***"""


def _persona_block(config):
    notes = (config.get("persona_notes") or "").strip()
    if not notes:
        return ""
    return ("\n\nDescription of the account owner's personality and preferences "
            "(background that guides your style; follow it and don't contradict it):\n" + notes)


def build_prompt(chat_examples, general_examples, conversation, incoming_text,
                 contact_name, extra_note=None, person_info=None):
    parts = []
    if person_info:
        parts.append(f"Information about ({contact_name}) and special instructions about them from the "
                     f"account owner — follow it and don't contradict it. It is background for you only: "
                     f"don't raise its topics on your own and don't mention it unless they ask about it or "
                     f"their message relates to it directly (except anything you were explicitly asked to "
                     f"pass on):\n{person_info}")
        parts.append("")
    if chat_examples:
        parts.append(f"How I talk with this specific person ({contact_name}) — imitate this first "
                     f"(what I received -> my real reply):")
        for received, my_reply in chat_examples:
            if received:
                parts.append(f"Received: {received}\nI replied: {my_reply}")
            else:
                parts.append(f"I wrote: {my_reply}")
        parts.append("")
    if general_examples:
        parts.append("General examples of my style with other people (for help only):")
        for received, my_reply in general_examples:
            if received:
                parts.append(f"Received: {received}\nI replied: {my_reply}")
            else:
                parts.append(f"I wrote: {my_reply}")
        parts.append("")
    parts.append(f"The current conversation with ({contact_name}), latest messages in order:")
    for who, text in conversation:
        parts.append(f"{who}: {text}")
    parts.append("")
    parts.append(f"This message just arrived from {contact_name}:\n{incoming_text}")
    if extra_note:
        parts.append(f"Important note for this reply: {extra_note}")
    parts.append("Write my reply exactly as I would write it:")
    return "\n".join(parts)


def build_assistant_prompt(style_examples, conversation, incoming_text, contact_name,
                           person_info=None, is_voice=False, owner="the account owner",
                           night=False, first_intro=False):
    parts = []
    if style_examples:
        parts.append(f"Examples of {owner}'s real messages — analyze their style and write like them "
                     f"(but you are their assistant, not them):")
        for received, my_reply in style_examples[:12]:
            if received:
                parts.append(f"Received: {received}\nReply: {my_reply}")
            else:
                parts.append(f"Wrote: {my_reply}")
        parts.append("")
    if person_info:
        parts.append(f"Information about ({contact_name}) and instructions from {owner} regarding them — "
                     f"read carefully before replying. It is background for you only: don't raise its "
                     f"topics on your own unless they ask or their message relates to it directly (except a "
                     f"message {owner} explicitly asked you to pass on):\n{person_info}")
        parts.append("")
    parts.append(f"The current conversation with ({contact_name}), latest messages in order:")
    for who, text in conversation:
        label = owner if who == "Me" else contact_name
        parts.append(f"{label}: {text}")
    parts.append("")
    if night:
        parts.append(f"Note: it is night now and {owner} is asleep. Tell the person that and ask whether "
                     f"they need something important you can pass on as soon as {owner} wakes up.")
    if first_intro:
        parts.append(f"Note: this is your first reply with ({contact_name}). Introduce yourself: they are "
                     f"now talking to {owner}'s personal assistant, and if they need {owner} for something "
                     f"important they can tell you and you'll pass it on, and if it's truly urgent they can "
                     f"say so and you'll interrupt {owner}.")
    if is_voice and not incoming_text.strip():
        parts.append(f"({contact_name}) just sent a voice message — you cannot hear it.")
    elif is_voice:
        parts.append(f"({contact_name}) just sent a voice message (you cannot hear it) along with this "
                     f"text:\n{incoming_text}")
    else:
        parts.append(f"({contact_name}) just sent:\n{incoming_text}")
    parts.append("Write the personal assistant's reply now, in the person's own language:")
    return "\n".join(parts)


class RateLimiter:
    def __init__(self, min_interval):
        self.min_interval = min_interval
        self.last = 0.0

    def wait_time(self):
        return max(self.min_interval - (time.time() - self.last), 0.0)

    def mark(self):
        self.last = time.time()


_key_index = 0


def _all_keys(config):
    keys = [config.get("gemini_api_key", "")]
    keys += config.get("gemini_api_keys_extra", [])
    return [k for k in keys if k]


def _send(config, body):
    global _key_index
    keys = _all_keys(config)
    if not keys:
        log.error("No Gemini key configured")
        return None, "no_key"
    models = [config["gemini_model"]] + config.get("gemini_model_fallbacks", [])
    for model in models:
        url = API_URL.format(model=model)
        text, status = _try_model(config, body, url, model, keys)
        if status not in ("quota", "unavailable"):
            return text, status
        log.warning("Model %s unavailable now (%s), trying fallback", model, status)
    return None, "error"


def _try_model(config, body, url, model, keys):
    global _key_index
    quota_hits = 0
    max_tokens_retries = 0
    attempts = len(keys) + 5
    for attempt in range(attempts):
        key = keys[_key_index % len(keys)]
        try:
            r = requests.post(url, json=body, headers={"x-goog-api-key": key}, timeout=45)
            if r.status_code == 429:
                _key_index += 1
                quota_hits += 1
                if quota_hits >= len(keys):
                    return None, "quota"
                continue
            if r.status_code == 404:
                return None, "unavailable"
            if r.status_code == 400 and "api key not valid" in r.text.lower():
                log.error("Invalid key — skipped")
                _key_index += 1
                quota_hits += 1
                if quota_hits >= len(keys):
                    return None, "quota"
                continue
            if r.status_code == 400 and "thinking" in r.text.lower():
                body.get("generationConfig", {}).pop("thinkingConfig", None)
                continue
            r.raise_for_status()
            data = r.json()
            fb = data.get("promptFeedback", {})
            if fb.get("blockReason"):
                return None, "blocked:" + fb["blockReason"]
            cands = data.get("candidates") or []
            if not cands:
                return None, "empty"
            finish = cands[0].get("finishReason", "?")
            parts = cands[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts).strip()
            if finish == "MAX_TOKENS" and max_tokens_retries < 3:
                gc = body.setdefault("generationConfig", {})
                gc["maxOutputTokens"] = min(gc.get("maxOutputTokens", 400) * 2, 8192)
                max_tokens_retries += 1
                continue
            if not text:
                if finish == "SAFETY":
                    return None, "blocked:SAFETY"
                return None, "empty:" + finish
            return text, "ok"
        except requests.RequestException as e:
            log.warning("Gemini connection error (attempt %d): %s", attempt + 1, e)
            _key_index += 1
            time.sleep(3)
    return None, "error"


def _gen_config(config, temperature, max_tokens):
    thinking_budget = config.get("thinking_budget")
    gc = {"temperature": temperature}
    if thinking_budget is not None:
        gc["thinkingConfig"] = {"thinkingBudget": thinking_budget}
        gc["maxOutputTokens"] = max_tokens + thinking_budget
    else:
        gc["maxOutputTokens"] = max_tokens
    return gc


def generate(config, prompt, extra_system=None):
    system = SYSTEM_INSTRUCTION + _persona_block(config)
    if extra_system:
        system += ("\n\nAdditional instructions given to me by the account owner — always apply them, "
                   "and if they conflict the last one is correct:\n" + extra_system)
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "safetySettings": SAFETY_SETTINGS,
        "generationConfig": _gen_config(config, 0.7, config.get("max_reply_tokens", 400)),
    }
    text, status = _send(config, body)
    if text is None:
        return None, status
    if "[ignore]" in text.lower():
        return None, "ignored"
    return text, "ok"


def generate_assistant(config, prompt, extra_system=None):
    system = ASSISTANT_SYSTEM_INSTRUCTION.replace("{OWNER}", config.get("owner_name") or "the account owner")
    system += _persona_block(config)
    if extra_system:
        system += ("\n\nAdditional instructions given to me by the account owner — always apply them, "
                   "and if they conflict the last one is correct:\n" + extra_system)
    body = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "safetySettings": SAFETY_SETTINGS,
        "generationConfig": _gen_config(config, 0.7, config.get("max_reply_tokens", 400)),
    }
    text, status = _send(config, body)
    if text is None:
        return None, status
    if "[ignore]" in text.lower():
        return None, "ignored"
    return text, "ok"


def ask(config, prompt, max_tokens=250):
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "safetySettings": SAFETY_SETTINGS,
        "generationConfig": _gen_config(config, 0.2, max_tokens),
    }
    text, _ = _send(config, body)
    return text
