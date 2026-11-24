import os, re, json, sqlite3, datetime, secrets, httpx, gspread
from bs4 import BeautifulSoup
from anthropic import Anthropic
from dotenv import load_dotenv
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request

load_dotenv()

claude = Anthropic()

DB_PATH = os.environ.get("DB_PATH", "bot.db")
BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
ADMIN = os.environ["ADMIN_PHONE"]
MODEL = os.environ.get("MODEL", "claude-haiku-4-5")   # cheaper; switch to sonnet anytime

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
    creds = Credentials.from_authorized_user_info(json.loads(row[1]), SCOPES)
    if creds.expired:
        creds.refresh(Request())
        db.execute("UPDATE users SET creds=? WHERE phone=?", (creds.to_json(), phone)); db.commit()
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
    return f"""You manage this user's reading list on WhatsApp. Keep replies short, like a text.
User: {phone}. Their Google Sheet is {sheet}.
- If no sheet is connected, call connect_google and send them the link. Don't save links until it's connected.
- For each link: fetch it, then save it with a clear title, one-sentence summary, 2-3 lowercase tags.
  If fetching fails, still save it using what the URL tells you.
- For "that one" / "the last link", call list_recent to find the exact URL."""

# ---------- Gatekeeper: plain code, runs before Claude ----------
def gate(phone, text):
    if phone == ADMIN and text == "/invite":
        code = secrets.token_hex(3).upper()
        db.execute("INSERT INTO invites VALUES (?, NULL)", (code,)); db.commit()
        return f"Invite code: {code}"
    user = db.execute("SELECT day, msgs_today FROM users WHERE phone=?", (phone,)).fetchone()
    if not user:
        m = re.match(r"join\s+(\w+)", text, re.I)
        if m and db.execute("SELECT 1 FROM invites WHERE code=? AND used_by IS NULL",
                            (m.group(1).upper(),)).fetchone():
            db.execute("UPDATE invites SET used_by=? WHERE code=?", (phone, m.group(1).upper()))
            db.execute("INSERT INTO users (phone, day, msgs_today) VALUES (?,?,0)",
                       (phone, datetime.date.today().isoformat()))
            db.commit()
            return None   # let Claude welcome them and send the sign-in link
        return "This bot is invite-only. Send 'join <code>' if you have one."
    if phone == ADMIN:
        return None
    today = datetime.date.today().isoformat()
    count = (user[1] or 0) + 1 if user[0] == today else 1
    if count > DAILY_LIMIT:
        return "You've hit today's limit. Try again tomorrow 🙂"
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
