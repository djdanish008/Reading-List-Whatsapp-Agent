import os, json, sqlite3, gspread
from fastapi import FastAPI
from fastapi.responses import RedirectResponse, HTMLResponse
from google_auth_oauthlib.flow import Flow

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
REDIRECT = os.environ["BASE_URL"] + "/oauth/callback"
db = sqlite3.connect(os.environ.get("DB_PATH", "bot.db"), check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS used_tokens (token TEXT PRIMARY KEY)"); db.commit()
app = FastAPI()

ALREADY_CONNECTED = "✅ You're already connected. Go back to WhatsApp and send me links to save."

def was_used(token):
    return bool(db.execute("SELECT 1 FROM used_tokens WHERE token=?", (token,)).fetchone())

def flow():
    cfg = json.loads(os.environ["GOOGLE_CLIENT_JSON"])
    return Flow.from_client_config(cfg, scopes=SCOPES, redirect_uri=REDIRECT)

@app.get("/login/{token}")
def login(token: str):
    if not db.execute("SELECT 1 FROM pending WHERE token=?", (token,)).fetchone():
        if was_used(token):
            return HTMLResponse(ALREADY_CONNECTED)
        return HTMLResponse("This link has expired. Ask the bot for a new one.", 400)
    f = flow()
    url, _ = f.authorization_url(access_type="offline", prompt="consent", state=token)
    db.execute("UPDATE pending SET verifier=? WHERE token=?", (f.code_verifier, token)); db.commit()
    return RedirectResponse(url)

@app.get("/oauth/callback")
def callback(state: str, code: str):
    row = db.execute("SELECT phone, verifier FROM pending WHERE token=?", (state,)).fetchone()
    if not row:
        if was_used(state):
            return HTMLResponse(ALREADY_CONNECTED)
        return HTMLResponse("Link expired.", 400)
    phone, verifier = row
    f = flow(); f.code_verifier = verifier
    f.fetch_token(code=code)
    creds = f.credentials
    ss = gspread.authorize(creds).create("Reading List")          # created in THEIR Drive
    ss.sheet1.append_row(["Date", "Link", "Title", "Summary", "Tags"])
    db.execute("UPDATE users SET sheet_id=?, creds=? WHERE phone=?", (ss.id, creds.to_json(), phone))
    db.execute("INSERT OR IGNORE INTO used_tokens (token) VALUES (?)", (state,))
    db.execute("DELETE FROM pending WHERE token=?", (state,)); db.commit()
    return HTMLResponse(f"✅ Connected! Your sheet: <a href='{ss.url}'>{ss.url}</a><br>Go back to WhatsApp.")
