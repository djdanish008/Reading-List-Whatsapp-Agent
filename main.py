import os, json, hmac, hashlib, logging, httpx
from fastapi import Request, Response, BackgroundTasks
from auth_server import app          # reuse the same FastAPI app (login + callback routes)
import agent
from agent import run

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")
VERIFY_TOKEN = os.environ["WA_VERIFY_TOKEN"]
WA_TOKEN = os.environ["WA_ACCESS_TOKEN"]
PHONE_ID = os.environ["WA_PHONE_NUMBER_ID"]
APP_SECRET = os.environ["WA_APP_SECRET"]   # Meta app secret: App settings > Basic
seen = set()   # WhatsApp sometimes delivers the same message twice

def signature_ok(raw, header):
    expected = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header.encode("utf-8", "ignore"))

@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(p.get("hub.challenge"))
    return Response(status_code=403)

@app.post("/webhook")
async def incoming(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    if not signature_ok(raw, request.headers.get("X-Hub-Signature-256", "")):
        log.warning("rejected webhook POST: missing or invalid X-Hub-Signature-256")
        return Response(status_code=403)
    body = json.loads(raw)
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change["value"].get("messages", []):
                if msg["id"] in seen:
                    continue
                seen.add(msg["id"])
                if msg.get("type") == "text":
                    bg.add_task(handle, msg["from"], msg["text"]["body"])
                elif msg.get("type") in MEDIA_TYPES:
                    bg.add_task(send, msg["from"], NON_TEXT_REPLY)
    return {"ok": True}   # reply to Meta fast, or it retries

MEDIA_TYPES = {"image", "video", "audio", "document", "sticker", "location", "contacts"}
NON_TEXT_REPLY = ("I can only read text messages for now. Type or paste the link you want to save "
                  "and I'll take it from there.")
ERROR_REPLY = ("Sorry, I hit a problem and couldn't finish that. Please send it again in a minute. "
               "If it keeps happening, let the person who invited you know.")

def handle(phone, text):
    log.info("IN  %s: %s", phone, text[:200])
    try:
        reply = run(phone, text)
    except Exception:
        log.exception("agent failed")
        reply = ERROR_REPLY
    send(phone, reply)

def send(phone, reply):
    log.info("OUT %s: %s", phone, reply[:200])
    httpx.post(f"https://graph.facebook.com/v21.0/{PHONE_ID}/messages",
               headers={"Authorization": f"Bearer {WA_TOKEN}"},
               json={"messaging_product": "whatsapp", "to": phone,
                     "type": "text", "text": {"body": reply[:4000]}}, timeout=15)

agent.notify = send   # lets the agent message people it approves from the waitlist
