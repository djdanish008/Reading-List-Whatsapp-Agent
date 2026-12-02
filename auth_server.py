import os, json, logging, sqlite3, gspread
from fastapi import FastAPI
from fastapi.responses import RedirectResponse, HTMLResponse
from google_auth_oauthlib.flow import Flow
from crypto import encrypt

log = logging.getLogger("bot")
SCOPES = ["https://www.googleapis.com/auth/drive.file"]
REDIRECT = os.environ["BASE_URL"] + "/oauth/callback"
db = sqlite3.connect(os.environ.get("DB_PATH") or "bot.db", check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS used_tokens (token TEXT PRIMARY KEY)"); db.commit()
app = FastAPI()

def page(headline, body, status=200):
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Reading List bot</title>
<style>body{{font-family:system-ui,sans-serif;max-width:30rem;margin:12vh auto;padding:0 1.25rem;
line-height:1.5;color:#222}}h1{{font-size:1.4rem}}a{{color:#0b6bcb;word-break:break-all}}</style></head>
<body><h1>{headline}</h1><p>{body}</p></body></html>""", status)

def already_connected():
    return page("✅ You're already connected",
                "Go back to WhatsApp and send me a link to save. You can close this page.")

def link_expired():
    return page("This sign-in link has expired",
                "Go back to WhatsApp and send me any message. I'll give you a fresh link.", 400)

def was_used(token):
    return bool(db.execute("SELECT 1 FROM used_tokens WHERE token=?", (token,)).fetchone())

def flow():
    cfg = json.loads(os.environ["GOOGLE_CLIENT_JSON"])
    return Flow.from_client_config(cfg, scopes=SCOPES, redirect_uri=REDIRECT)

@app.get("/login/{token}")
def login(token: str):
    if not db.execute("SELECT 1 FROM pending WHERE token=?", (token,)).fetchone():
        return already_connected() if was_used(token) else link_expired()
    f = flow()
    url, _ = f.authorization_url(access_type="offline", prompt="consent", state=token)
    db.execute("UPDATE pending SET verifier=? WHERE token=?", (f.code_verifier, token)); db.commit()
    return RedirectResponse(url)

@app.get("/oauth/callback")
def callback(state: str, code: str = "", error: str = ""):
    row = db.execute("SELECT phone, verifier FROM pending WHERE token=?", (state,)).fetchone()
    if not row:
        return already_connected() if was_used(state) else link_expired()
    if error or not code:
        return page("Sign-in cancelled",
                    "No problem. Whenever you're ready, go back to WhatsApp and tap the same link again, "
                    "or send me a message for a new one.")
    phone, verifier = row
    try:
        f = flow(); f.code_verifier = verifier
        f.fetch_token(code=code)
        creds = f.credentials
        creds_json = encrypt(creds.to_json())
        client = gspread.authorize(creds)
        ss, reused = None, False
        previous = db.execute("SELECT sheet_id FROM users WHERE phone=?", (phone,)).fetchone()
        if previous and previous[0]:                                   # signing in again: keep their sheet if we can
            try:
                ss = client.open_by_key(previous[0]); ss.sheet1; reused = True
            except Exception:
                log.info("the previous sheet is not reachable; creating a new one"); ss = None
        if ss is None:
            ss = client.create("Reading List")                         # created in THEIR Drive
            ss.sheet1.append_row(["Date", "Link", "Title", "Summary", "Tags"])
    except Exception:
        log.exception("google sign-in failed")
        return page("Something went wrong",
                    "I couldn't finish connecting your Google account. Go back to WhatsApp and tap the "
                    "link again, or send me a message for a new one.", 500)
    db.execute("UPDATE users SET sheet_id=?, creds=? WHERE phone=?", (ss.id, creds_json, phone))
    db.execute("INSERT OR IGNORE INTO used_tokens (token) VALUES (?)", (state,))
    db.execute("DELETE FROM pending WHERE token=?", (state,)); db.commit()
    if reused:
        return page("✅ You're reconnected!",
                    f"I'm using your existing <b>Reading List</b> sheet again: "
                    f"<a href='{ss.url}'>open it</a>. Your saved links are all still there.<br><br>"
                    f"Go back to WhatsApp and send me any link.")
    return page("✅ You're all set!",
                f"I created a sheet called <b>Reading List</b> in your Google Drive: "
                f"<a href='{ss.url}'>open it</a>.<br><br>Now go back to WhatsApp and send me any link. "
                f"I'll save it there.")
