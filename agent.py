import os, re, json, sqlite3, datetime, secrets, httpx, gspread
from urllib.parse import quote
from bs4 import BeautifulSoup
from anthropic import Anthropic
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from crypto import encrypt, load_creds_json, migrate_plaintext_creds
from stop_handler import handle_disconnect

load_dotenv()

claude = Anthropic()

DB_PATH = os.environ.get("DB_PATH", "bot.db")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
ADMIN = os.environ["ADMIN_PHONE"]
MODEL = os.environ.get("MODEL", "claude-haiku-4-5")   # cheaper; switch to sonnet anytime
BOT_PHONE = os.environ.get("BOT_PHONE", "")   # the bot's own WhatsApp number, digits with country code

# ---------- State: SQLite ----------
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("""CREATE TABLE IF NOT EXISTS users
              (phone TEXT PRIMARY KEY, sheet_id TEXT, creds TEXT, msgs_today INT DEFAULT 0, day TEXT)""")
db.execute("CREATE TABLE IF NOT EXISTS invites (code TEXT PRIMARY KEY, used_by TEXT)")
db.execute("CREATE TABLE IF NOT EXISTS pending (token TEXT PRIMARY KEY, phone TEXT, verifier TEXT)")
DAILY_LIMIT = 5
db.execute("INSERT OR IGNORE INTO users (phone) VALUES (?)", (ADMIN,)); db.commit()
db.execute("""CREATE TABLE IF NOT EXISTS history
              (id INTEGER PRIMARY KEY, phone TEXT, role TEXT, text TEXT)""")
if os.environ.get("FERNET_KEY"):
    migrated = migrate_plaintext_creds(db)   # encrypts any leftover plaintext creds; safe to repeat
    if migrated:
        print(f"Encrypted {migrated} plaintext creds row(s)")

def get_sheet_id(phone):
    row = db.execute("SELECT sheet_id FROM users WHERE phone=?", (phone,)).fetchone()
    return row[0] if row else None

def get_history(phone, n=6):
    rows = db.execute("SELECT role, text FROM history WHERE phone=? ORDER BY id DESC LIMIT ?",
                      (phone, n)).fetchall()
    return [{"role": r, "content": t} for r, t in reversed(rows)]

def add_history(phone, role, text):
    db.execute("INSERT INTO history (phone, role, text) VALUES (?,?,?)", (phone, role, text))
    db.commit()

# ---------- Tools ----------
def fetch_page(url):
    # X / Twitter posts: use the public oEmbed endpoint instead of scraping
    m = re.search(r"(?:x|twitter)\.com/([^/]+)/status/(\d+)", url)
    if m:
        clean = f"https://x.com/{m.group(1)}/status/{m.group(2)}"   # always a clean post URL
        try:
            r = httpx.get("https://publish.twitter.com/oembed",
                          params={"url": clean, "omit_script": "true"},
                          timeout=15, follow_redirects=True)
            r.raise_for_status()
            d = r.json()
            text = BeautifulSoup(d["html"], "html.parser").get_text(" ", strip=True)
            return f"X post by {d.get('author_name')}: {text}"
        except Exception as e:
            return f"ERROR: X post unavailable ({e}). It may be deleted or private."

    # everything else: normal scrape
    try:
        html = httpx.get(url, follow_redirects=True, timeout=15,
                         headers={"User-Agent": "Mozilla/5.0"}).text
        return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)[:8000]
    except Exception as e:
        return f"ERROR: could not fetch page ({e})"

def connect_google(phone):
    token = secrets.token_urlsafe(16)
    db.execute("INSERT INTO pending (token, phone) VALUES (?,?)", (token, phone)); db.commit()
    return f"{BASE_URL}/login/{token}"

SCOPES = ["https://www.googleapis.com/auth/drive.file"]

def _ws(phone):
    row = db.execute("SELECT sheet_id, creds FROM users WHERE phone=?", (phone,)).fetchone()
    if not row or not row[1]:
        raise ValueError("NO_SHEET")
    creds = Credentials.from_authorized_user_info(json.loads(load_creds_json(row[1])), SCOPES)
    if creds.expired:
        creds.refresh(Request())
        db.execute("UPDATE users SET creds=? WHERE phone=?", (encrypt(creds.to_json()), phone)); db.commit()
    return gspread.authorize(creds).open_by_key(row[0]).sheet1

def save_to_sheet(phone, url, title, summary, tags):
    _ws(phone).append_row([datetime.date.today().isoformat(), url, title, summary, ", ".join(tags)])
    return "Saved."

def list_recent(phone, n=5):
    rows = _ws(phone).get_all_values()[1:]
    return json.dumps(rows[-n:]) if rows else "The sheet is empty."

def update_tags(phone, url, tags):
    ws = _ws(phone)
    cell = ws.find(url, in_column=2)
    if not cell:
        return "ERROR: link not found in the sheet."
    ws.update_cell(cell.row, 5, ", ".join(tags))
    return "Tags updated."

TOOLS = {"fetch_page": fetch_page, "connect_google": connect_google, "save_to_sheet": save_to_sheet,
         "list_recent": list_recent, "update_tags": update_tags}
NEEDS_PHONE = {"connect_google", "save_to_sheet", "list_recent", "update_tags"}

s = lambda **p: {"type": "object", "properties": p, "required": list(p)}
tools = [
    {"name": "fetch_page", "description": "Fetch a web page or X post and return its text.",
     "input_schema": s(url={"type": "string"})},
    {"name": "connect_google",
     "description": "Get a one-time Google sign-in link that creates the user's reading-list sheet.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "save_to_sheet", "description": "Save one link to the user's reading list.",
     "input_schema": s(url={"type": "string"}, title={"type": "string"},
                       summary={"type": "string"},
                       tags={"type": "array", "items": {"type": "string"}})},
    {"name": "list_recent", "description": "Get the user's most recently saved links (newest last).",
     "input_schema": {"type": "object", "properties": {"n": {"type": "integer"}}}},
    {"name": "update_tags", "description": "Replace the tags on a saved link, found by its exact URL.",
     "input_schema": s(url={"type": "string"},
                       tags={"type": "array", "items": {"type": "string"}})},
]

def system_prompt(phone):
    sheet = "connected" if get_sheet_id(phone) else "NOT connected"
    return f"""You manage this user's reading list on WhatsApp. Write like a friendly text message:
short, plain words, no markdown, at most one emoji. Never mention tools, APIs or errors in technical
terms; if something fails, say what happened in plain words and what the user should do next.
User: {phone}. Their Google Sheet is {sheet}.

If the sheet is NOT connected:
- Call connect_google, then reply in this spirit: "Welcome! I save the links you send me into a Google
  Sheet in your own Drive. First, connect your Google account (about 30 seconds): <link>. Then send me
  your first link." Always include the link.
- Don't save anything yet. If they sent a link, tell them to send it again after connecting.

If the sheet is connected:
- For each link: fetch it, then save it with a clear title, a one-sentence summary and 2-3 lowercase
  tags. Confirm in one or two lines, like: "Saved ✅ <title> (tags: a, b)".
- If the page couldn't be read, still save it using what the URL tells you, and say so: "I couldn't
  open that page, so I saved it using the link only."
- If several links come in one message, save each one and confirm them together.
- For "that one" / "the last link" call list_recent to find the exact URL. When asked to show their
  links, list them briefly (title only).
- If the message isn't a link or a request about their saved links, answer briefly and remind them
  what you do: send a link to save it, ask "show my last links", or ask to change tags."""

# ---------- Gatekeeper: plain code, runs before Claude ----------
def normalize_in_number(raw):
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        digits = "91" + digits   # default country code: India
    return digits if re.fullmatch(r"91[6-9]\d{9}", digits) else None

BULLETS = ("• Send me any link (article, X post, GitHub page) and I'll save it to your Google Sheet "
           "with a title, summary and tags\n"
           "• Say \"show my last links\" to see what you saved recently\n"
           "• Say \"change the tags of the last one to ai, tools\" to edit tags\n"
           "• Send \"help\" any time to see this list again\n"
           "• Send \"stop\" to disconnect and delete your data from me")
HELP = "Here's what I can do 📚\n" + BULLETS
GREETING = "Hi! 👋 I'm your reading-list bot. Here's what I can do:\n" + BULLETS
GREETING_RE = re.compile(r"(hi+|hello+|hey+|hola|namaste|yo|good\s+(morning|afternoon|evening))\W*", re.I)
ADMIN_HELP = ("\n\nAdmin:\n• /invite 9876543210 adds a friend and gives you a chat link to send them.\n"
              "• /invite alone makes a one-time invite code.")

def welcome(phone):
    msg = GREETING + (ADMIN_HELP if phone == ADMIN else "")
    if not get_sheet_id(phone):
        msg += ("\n\nFirst, connect your Google account (about 30 seconds) so I have somewhere "
                f"to save things:\n{connect_google(phone)}")
    return msg

def chat_link(text):
    return f"https://wa.me/{BOT_PHONE}?text={quote(text)}" if BOT_PHONE else None

def gate(phone, text):
    text = text.strip()
    if text.upper() in {"STOP", "DISCONNECT"}:
        reply = handle_disconnect(phone, db)
        db.execute("UPDATE invites SET used_by='removed' WHERE used_by=?", (phone,))   # don't keep the number
        if phone == ADMIN:
            db.execute("INSERT OR IGNORE INTO users (phone) VALUES (?)", (ADMIN,))
        db.commit()
        return reply
    if phone == ADMIN and text.startswith("/invite "):
        number = normalize_in_number(text[len("/invite "):])
        if not number:
            return "That doesn't look like an Indian mobile number. Send it as 10 digits, like this:\n/invite 9876543210"
        link = chat_link("Hi")
        if db.execute("SELECT 1 FROM users WHERE phone=?", (number,)).fetchone():
            if not link:
                return f"ℹ️ {number} is already added."
            return f"ℹ️ {number} is already added. Resend them this chat link if they need it:\n{link}"
        db.execute("INSERT INTO users (phone) VALUES (?)", (number,)); db.commit()
        if not link:
            return f"✅ Added {number}. Ask them to message me (just say hi) and I'll guide them from there."
        return f"✅ Added {number}. Send them this link. They tap it, press send, and I'll guide them from there:\n{link}"
    if phone == ADMIN and text == "/invite":
        code = secrets.token_hex(3).upper()
        db.execute("INSERT INTO invites VALUES (?, NULL)", (code,)); db.commit()
        link = chat_link(f"join {code}")
        if not link:
            return f"🎟️ Invite code: {code}\nIt works once. Your friend should message me: join {code}"
        return f"🎟️ Invite code: {code}\nIt works once. Send your friend this link. They tap it and press send:\n{link}"
    user = db.execute("SELECT day, msgs_today FROM users WHERE phone=?", (phone,)).fetchone()
    if not user:
        m = re.match(r"join\s+(\w+)", text, re.I)
        if m and db.execute("SELECT 1 FROM invites WHERE code=? AND used_by IS NULL",
                            (m.group(1).upper(),)).fetchone():
            db.execute("UPDATE invites SET used_by=? WHERE code=?", (phone, m.group(1).upper()))
            db.execute("INSERT INTO users (phone, day, msgs_today) VALUES (?,?,0)",
                       (phone, datetime.date.today().isoformat()))
            db.commit()
            return welcome(phone)
        if m:
            return "That invite code didn't work. It may have a typo or may already be used. Please check it, or ask for a new one."
        return ("Hi! 👋 I'm a private reading-list bot and I don't recognise this number yet.\n"
                "Ask the person who shared me to invite you. If you have an invite code, send:\njoin <code>")
    if text.lower() in ("help", "/help"):
        return HELP + (ADMIN_HELP if phone == ADMIN else "")
    if GREETING_RE.fullmatch(text):
        return welcome(phone)
    if phone == ADMIN:
        return None
    today = datetime.date.today().isoformat()
    count = (user[1] or 0) + 1 if user[0] == today else 1
    if count > DAILY_LIMIT:
        return f"You've used all {DAILY_LIMIT} of today's messages 🙂 Your limit resets tomorrow, so send the rest of your links then."
    db.execute("UPDATE users SET day=?, msgs_today=? WHERE phone=?", (today, count, phone)); db.commit()
    return None

# ---------- Agent loop ----------
def run(phone, text):
    blocked = gate(phone, text)
    if blocked:
        return blocked
    messages = get_history(phone) + [{"role": "user", "content": text}]
    while True:
        resp = claude.messages.create(model=MODEL, max_tokens=1024,
                                      system=system_prompt(phone), tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            reply = "".join(b.text for b in resp.content if b.type == "text")
            add_history(phone, "user", text)
            add_history(phone, "assistant", reply)
            return reply
        results = []
        for b in resp.content:
            if b.type != "tool_use":
                continue
            print(f"  → {b.name}({json.dumps(b.input)[:80]})")
            args = {"phone": phone, **b.input} if b.name in NEEDS_PHONE else b.input
            try:
                out = TOOLS[b.name](**args)
            except ValueError:
                out = "ERROR: no sheet connected yet."
            except Exception as e:
                out = f"ERROR: {e}"
            results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        messages.append({"role": "user", "content": results})
