"""Send a message (or a report file) to Telegram via the Bot API.

Credentials are read from environment variables TELEGRAM_BOT_TOKEN and
TELEGRAM_CHAT_ID, or from a `.env` file next to this skill (../.env).

Usage:
  python send_telegram.py --check                 # verify credentials
  python send_telegram.py --get-chat-id           # list chat ids that messaged the bot
  python send_telegram.py --file report.html --html
  python send_telegram.py --text "hello"
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MAX_LEN = 4000  # Telegram limit is 4096; keep a margin
SKILL_DIR = Path(__file__).resolve().parent.parent

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def load_env():
    env_file = SKILL_DIR / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")


def api(token, method, params=None):
    url = f"https://api.telegram.org/bot{token}/{method}"
    data = urllib.parse.urlencode(params).encode() if params else None
    try:
        with urllib.request.urlopen(url, data=data, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"ok": False, "description": f"HTTP {e.code}"}
    except urllib.error.URLError as e:
        return {"ok": False, "description": f"network error: {e.reason}"}


def split_message(text, limit=MAX_LEN):
    """Split on paragraph boundaries, then lines, so each chunk fits."""
    chunks, cur = [], ""
    for para in text.split("\n\n"):
        piece = para if not cur else "\n\n" + para
        if len(cur) + len(piece) <= limit:
            cur += piece
            continue
        if cur:
            chunks.append(cur)
            cur = ""
        while len(para) > limit:
            cut = para.rfind("\n", 0, limit)
            cut = cut if cut > 0 else limit
            chunks.append(para[:cut])
            para = para[cut:].lstrip("\n")
        cur = para
    if cur:
        chunks.append(cur)
    return chunks


def strip_html(text):
    text = re.sub(r'<a\s+href="([^"]*)"\s*>(.*?)</a>', r"\2 (\1)", text, flags=re.S)
    text = re.sub(r"<[^>]+>", "", text)
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def send(token, chat_id, text, html):
    sent = 0
    for chunk in split_message(text):
        params = {"chat_id": chat_id, "text": chunk, "disable_web_page_preview": "true"}
        if html:
            params["parse_mode"] = "HTML"
        res = api(token, "sendMessage", params)
        if not res.get("ok") and html and "parse" in res.get("description", "").lower():
            print(f"HTML parse failed ({res.get('description')}); resending as plain text", file=sys.stderr)
            params.pop("parse_mode")
            params["text"] = strip_html(chunk)
            res = api(token, "sendMessage", params)
        if not res.get("ok"):
            print(f"ERROR: {res.get('description')}", file=sys.stderr)
            return False
        sent += 1
    print(f"OK: sent {sent} message(s)")
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--file")
    p.add_argument("--text")
    p.add_argument("--html", action="store_true")
    p.add_argument("--check", action="store_true")
    p.add_argument("--get-chat-id", action="store_true")
    a = p.parse_args()

    token, chat_id = load_env()
    if not token:
        print(f"MISSING: TELEGRAM_BOT_TOKEN (set env var or write {SKILL_DIR / '.env'})", file=sys.stderr)
        sys.exit(2)

    if a.get_chat_id:
        res = api(token, "getUpdates")
        if not res.get("ok"):
            print(f"ERROR: {res.get('description')}", file=sys.stderr)
            sys.exit(1)
        seen = {}
        for u in res["result"]:
            msg = u.get("message") or u.get("channel_post") or {}
            chat = msg.get("chat")
            if chat:
                seen[chat["id"]] = chat.get("username") or chat.get("title") or chat.get("first_name")
        if not seen:
            print("No chats found. Send /start to your bot in Telegram, then run this again.")
        for cid, name in seen.items():
            print(f"chat_id={cid}  ({name})")
        return

    if a.check:
        me = api(token, "getMe")
        if not me.get("ok"):
            print(f"ERROR: invalid token: {me.get('description')}", file=sys.stderr)
            sys.exit(1)
        if not chat_id:
            print(f"MISSING: TELEGRAM_CHAT_ID (bot @{me['result']['username']} is valid; run --get-chat-id)", file=sys.stderr)
            sys.exit(2)
        print(f"OK: bot @{me['result']['username']}, chat_id {chat_id}")
        return

    if not chat_id:
        print("MISSING: TELEGRAM_CHAT_ID", file=sys.stderr)
        sys.exit(2)
    if a.file:
        text = Path(a.file).read_text(encoding="utf-8")
    elif a.text:
        text = a.text
    else:
        text = sys.stdin.read()
    if not text.strip():
        print("ERROR: empty message", file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if send(token, chat_id, text.strip(), a.html) else 1)


if __name__ == "__main__":
    main()
