import os, logging, httpx
from fastapi import Request, Response, BackgroundTasks
from auth_server import app          # reuse the same FastAPI app (login + callback routes)
from agent import run

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")
VERIFY_TOKEN = os.environ["WA_VERIFY_TOKEN"]
WA_TOKEN = os.environ["WA_ACCESS_TOKEN"]
PHONE_ID = os.environ["WA_PHONE_NUMBER_ID"]
seen = set()   # WhatsApp sometimes delivers the same message twice

@app.get("/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == VERIFY_TOKEN:
        return Response(p.get("hub.challenge"))
    return Response(status_code=403)

@app.post("/webhook")
async def incoming(request: Request, bg: BackgroundTasks):
    body = await request.json()
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change["value"].get("messages", []):
                if msg["id"] in seen or msg.get("type") != "text":
                    continue
                seen.add(msg["id"])
                bg.add_task(handle, msg["from"], msg["text"]["body"])
    return {"ok": True}   # reply to Meta fast, or it retries

def handle(phone, text):
    log.info("IN  %s: %s", phone, text[:200])
    try:
        reply = run(phone, text)
    except Exception:
        log.exception("agent failed")
        reply = "Sorry, something went wrong. Try again in a bit."
    log.info("OUT %s: %s", phone, reply[:200])
    httpx.post(f"https://graph.facebook.com/v21.0/{PHONE_ID}/messages",
               headers={"Authorization": f"Bearer {WA_TOKEN}"},
               json={"messaging_product": "whatsapp", "to": phone,
                     "type": "text", "text": {"body": reply[:4000]}}, timeout=15)
