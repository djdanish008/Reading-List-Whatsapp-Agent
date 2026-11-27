# Local development

## Prerequisites

- Python 3.9 or newer (3.11+ recommended)
- An [Anthropic API key](https://console.anthropic.com/)
- A Meta app with the WhatsApp Cloud API and a Google OAuth client ([Meta guide](setup-meta-whatsapp.md), [Google guide](setup-google-cloud.md))
- A public https tunnel such as [ngrok](https://ngrok.com/), because both Meta and Google need to reach your machine

## Set up

```bash
git clone https://github.com/<you>/<this-repo>.git && cd <this-repo>
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # fill it in: see configuration.md
```

If `pip` tries to compile `cryptography` from source and fails (a Rust toolchain error), upgrade pip (`pip install --upgrade pip`) or install with `--only-binary=:all:`.

## Run it

```bash
# terminal 1
ngrok http 8000                   # exactly this; a stray character after 8000 breaks the forward

# terminal 2
export BASE_URL=https://<your-tunnel>.ngrok-free.app     # no trailing slash
uvicorn main:app --port 8000
```

Why `export BASE_URL`? `auth_server.py` reads it before `.env` is loaded, so it must be a real environment variable locally (see [configuration notes](configuration.md#notes-on-loading)).

Wait for `Application startup complete` (the first start can take several seconds while Python compiles imports). Then:

1. Set the Meta webhook callback to `https://<tunnel>/webhook` and subscribe to `messages`.
2. Add `https://<tunnel>/oauth/callback` as a redirect URI on your Google OAuth client.
3. Message the bot from your admin number and say `hi`.

> Free ngrok tunnels may change URL when restarted. When they do, update `BASE_URL`, the Meta webhook, and the Google redirect URI.

## Shell gotchas

- **zsh and `?` in URLs.** `python something.py https://x.com/a/status/1?s=48` fails with `no matches found` because zsh treats `?` as a wildcard. Quote the URL.
- **Environment variables are per terminal.** Export `BASE_URL` in the same terminal where you start `uvicorn`.

## Test without WhatsApp

You can drive the bot logic directly, with no Meta account:

```python
# python - <<'EOF'
import os
os.environ.update(ADMIN_PHONE="919999999999", BASE_URL="https://x.test", DB_PATH="/tmp/test.db")
import agent
print(agent.gate(agent.ADMIN, "/invite"))      # creates an invite code
print(agent.gate(agent.ADMIN, "help"))         # help text
# EOF
```

`gate()` is plain code and needs no network. `agent.run(phone, text)` calls Claude and needs `ANTHROPIC_API_KEY`.

To simulate an incoming WhatsApp message, POST a Meta-shaped payload to your local webhook. The webhook only accepts requests signed with your app secret, so sign the body the same way Meta does (the bot will then try to reply through Meta, which fails harmlessly with dummy credentials):

```bash
BODY='{"entry":[{"changes":[{"value":{"messages":[{"id":"wamid.TEST1","from":"919999999999","type":"text","text":{"body":"hi"}}]}}]}]}'
SIG=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$WA_APP_SECRET" | sed 's/^.* //')
curl -s -X POST http://localhost:8000/webhook -H 'content-type: application/json' \
  -H "X-Hub-Signature-256: sha256=$SIG" -d "$BODY"
```

Without the header (or with a wrong one) you get `403`; that is the signature check working.

Delivery receipts and test events from Meta arrive at the same endpoint with a `statuses` key; ngrok's inspector at `http://localhost:4040` lets you see each request and replay it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests need no network, no WhatsApp and no Google account. They cover the webhook signature check and the SSRF protection of the page fetcher (a fake DNS and a fake web server stand in for the internet). Settings for the tests are created in `tests/conftest.py`.

## Evals

```bash
python evals.py
```

Prints `PASS`/`FAIL` for a few known URLs, checking that `fetch_page` returns the expected content. Run it before every deploy. It needs internet access, and the third-party pages it fetches can change; if a case starts failing, check whether the page changed before assuming a bug.

## Resetting local state

Delete the SQLite file (default `bot.db`). Tables are recreated at startup. This removes all users, invites and history.

## Handy checks

```bash
# Is the server up and the webhook token right?
curl -s "http://localhost:8000/webhook?hub.mode=subscribe&hub.verify_token=$WA_VERIFY_TOKEN&hub.challenge=ok"   # prints: ok

# Are credentials encrypted in the DB? (should print rows starting with gAAAAA)
sqlite3 bot.db "select phone, substr(creds,1,6) from users where creds is not null;"
```
