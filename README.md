# Reading List: a WhatsApp bot that saves your links to Google Sheets

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](docs/local-development.md)
[![FastAPI](https://img.shields.io/badge/built%20with-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)

Send a link to a WhatsApp number. The bot opens the page, has Claude write a title, a one-sentence summary and a few tags, and adds a row to a **Google Sheet in your own Google Drive**. Ask it to "show my last links" or "change the tags of the last one" and it does that too.

It is a small, readable example of a production-shaped **LLM agent with tools**: invite-only access, per-user Google OAuth with the narrowest possible scope, encrypted credentials at rest, rate limiting, delete-my-data support, and a public privacy policy that matches the code.

A typical chat (illustrative):

```
You     https://paulgraham.com/startupideas.html
Bot     Saved ✅ How to Get Startup Ideas (tags: startups, ideas, essays)
You     show my last links
Bot     Your last 2 links:
        1. How to Get Startup Ideas
           https://paulgraham.com/startupideas.html
        2. Attention Is All You Need
           https://arxiv.org/abs/1706.03762
You     change the tags of the last one to ai, papers
Bot     Done, updated the tags ✅
```

## Features

- **Save links from WhatsApp.** Articles, GitHub pages and **X/Twitter posts** (read through the public oEmbed endpoint instead of scraping).
- **Your data stays yours.** Each user signs in with their own Google account. The bot creates *one* sheet with the `drive.file` scope and can only touch files it created. It never sees the rest of your Drive.
- **Agent with tools.** Claude calls `fetch_page`, `save_to_sheet`, `list_recent`, `update_tags` and `connect_google`; the code around it decides what is allowed.
- **Invite-only, with limits.** The admin adds people by phone number or one-time code, and every connected user can invite up to 10 more (`INVITE_LIMIT`). A total-user cap (`MAX_USERS`, default 200) and a daily message limit (`DAILY_LIMIT`, default 10) keep costs predictable. Strangers who have no invite can send `request` to join a waitlist, and the admin approves or denies them.
- **A deterministic "gate" before the model.** Help, greetings, invites, `STOP` and daily limits are plain code: cheap, predictable and impossible to talk the model out of.
- **Privacy built in.** OAuth tokens are Fernet-encrypted at rest. Sending `STOP` revokes the Google token and deletes the user's rows.
- **Friendly UX.** Self-explanatory messages at every step, tap-to-chat invite links, clear Google sign-in pages.
- **Hardened.** Webhook requests are verified with Meta's HMAC signature, and the page fetcher refuses internal addresses (SSRF protection). Both are covered by tests.
- **Small.** A few hundred lines of Python, SQLite, one process.

## How it works

```mermaid
flowchart LR
    U[User on WhatsApp] -->|message| M[Meta WhatsApp Cloud API]
    M -->|POST /webhook| B[Bot: FastAPI]
    B --> G{Gate: plain code}
    G -->|help, invite, STOP, limits| M
    G -->|everything else| C[Claude + tools]
    C -->|fetch_page| W[(Web pages / X oEmbed)]
    C -->|save_to_sheet, list_recent, update_tags| S[(User's Google Sheet)]
    C -->|reply| M
    M --> U
    B <--> D[(SQLite)]
```

Read the full walkthrough, data model and design decisions in [docs/architecture.md](docs/architecture.md).

## Quick start

You need: Python 3.9+, an [Anthropic API key](https://console.anthropic.com/), a Google Cloud project, a Meta developer account with the WhatsApp Cloud API, and a public HTTPS URL (ngrok is fine for local work).

```bash
git clone https://github.com/<you>/<this-repo>.git
cd <this-repo>
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then fill it in (see docs/configuration.md)
```

```bash
# terminal 1: public tunnel
ngrok http 8000
# terminal 2: run the bot (BASE_URL = your ngrok https URL)
export BASE_URL=https://<your-tunnel>.ngrok-free.app
uvicorn main:app --port 8000
```

Then:

1. Point your Meta webhook at `https://<your-tunnel>/webhook` and subscribe to `messages`; copy your app secret into `WA_APP_SECRET` ([guide](docs/setup-meta-whatsapp.md)).
2. Create a Google OAuth web client and add `https://<your-tunnel>/oauth/callback` as a redirect URI ([guide](docs/setup-google-cloud.md)).
3. Message the bot from your admin number. Say `hi`.

Full step-by-step guides:

| Guide | What it covers |
|---|---|
| [Meta / WhatsApp setup](docs/setup-meta-whatsapp.md) | App, business verification, number, token, webhook |
| [Google Cloud setup](docs/setup-google-cloud.md) | APIs, OAuth client, consent screen, publishing |
| [Local development](docs/local-development.md) | Running, tunnelling, testing without WhatsApp |
| [Deploy on Railway](docs/deploy-railway.md) | Variables, volume, custom domains |
| [Configuration reference](docs/configuration.md) | Every environment variable |
| [Troubleshooting](docs/troubleshooting.md) | Real errors and their fixes |

## Using the bot

| Who | Message | What happens |
|---|---|---|
| Anyone invited | `hi` | Bulleted list of what the bot can do (plus a Google sign-in link if you are not connected yet) |
| | a link | Saved to your sheet with title, summary and tags |
| | `show my last links` | Lists your recent saves with title and URL, newest first (also `show my last link`, `show my last 3 links`; no model call) |
| | `change the tags of the last one to ai, tools` | Edits tags |
| | `help` | Shows the list again |
| | `stop` or `disconnect` | Revokes Google access and deletes your data from the bot (your sheet stays in your Drive) |
| Connected users | `/invite 9876543210` or `/invite +44 7911 123456` | Adds a friend by number (India without a prefix, any country with `+` and the country code) and returns a `wa.me` chat link to send them; says how many invites you have left (10 each) |
| Connected users | `/invite` | Creates a one-time code and a chat link containing it (also uses one invite) |
| Admin | the same two commands | No invite limit |
| Admin | `/requests`, `/approve <id or all>`, `/deny <id or all>` | Manage the waitlist: list who is waiting (oldest first, with stable ids), let people in, or turn them away. Approved people are messaged if WhatsApp allows it |
| Anyone without an invite | `request` | Joins the waitlist (one entry per number, deleted after approval, denial, `stop` or 90 days) |
| New person | `join <code>` | Joins using an invite code |

## Privacy and security

- **Scope:** only `https://www.googleapis.com/auth/drive.file`. No email, no profile, no full Drive access.
- **Encryption:** Google credentials are encrypted with Fernet (`FERNET_KEY`). Phone numbers and sheet IDs are stored in plain text, because users are looked up by phone.
- **Deletion:** `STOP` revokes the token and deletes the user's rows. Invite codes keep no phone number afterwards.
- **Third parties:** Meta (WhatsApp), Google (OAuth, Drive, Sheets) and Anthropic (the page text and messages are sent to Claude to write summaries).

If you run this for other people you need a public home page, privacy policy and terms that match this behaviour. See [docs/setup-google-cloud.md](docs/setup-google-cloud.md#publishing-your-app). Read [SECURITY.md](SECURITY.md) for known limitations before exposing it publicly.

## Project layout

```
main.py             WhatsApp webhook (GET verify, POST messages), reply sender
auth_server.py      FastAPI app: Google sign-in routes (/login/<token>, /oauth/callback)
agent.py            Gate (commands, invites, limits), Claude agent loop, tools, SQLite schema
crypto.py           Fernet helpers for credentials at rest
stop_handler.py     STOP / DISCONNECT: revoke token and delete user data
safe_fetch.py       SSRF-safe page downloader used by the fetch_page tool
migrate_creds.py    One-off migration for plaintext credentials (also runs at startup)
tests/              pytest suite: webhook signature, SSRF protection
evals.py            Checks that fetch_page returns the right content for known links
docs/               Setup guides, architecture, configuration, troubleshooting
Procfile            Process definition (web: uvicorn main:app ...)
```

## Testing

```bash
pip install -r requirements-dev.txt
pytest                # security tests: webhook signature, SSRF protection (no network needed)
python evals.py       # live check that fetch_page reads real pages (needs internet)
```

Run both before every deploy. `evals.py` checks the tool that reads the web, which is the part most likely to break silently. See [CONTRIBUTING.md](CONTRIBUTING.md) for the testing wish list.

## Known limitations

- **Invites by number work worldwide, with one default.** `/invite +44 7911 123456` (any country, with `+` and the country code) or `/invite 9876543210` (a bare 10-digit number is read as India). A foreign number typed without its country code can therefore be misread as Indian, which is why the confirmation shows the full `+` number. The code form (`/invite` alone) avoids number matching altogether.
- **Single process only.** The duplicate-message filter is in memory and SQLite is a local file, so run exactly one instance.
- **Invites form a tree.** Everyone connected can invite others, so growth is only bounded by `INVITE_LIMIT` and the `MAX_USERS` cap. Lower either if you want tighter control.
- **The Graph API version is hard-coded** (`v21.0` in `main.py`). Meta auto-upgrades old versions, but you may want to bump it.
- **Web pages are untrusted input** for the model (prompt injection), and a few other trade-offs are listed in [SECURITY.md](SECURITY.md#known-limitations). Please read it before exposing the bot publicly.

## Roadmap

Ideas that are not implemented yet are recorded in [docs/roadmap.md](docs/roadmap.md). The main one is **WhatsApp Business app coexistence**: using an existing Business app number as the bot's number instead of a dedicated one. It is documented there as future scope, with requirements, open questions and what would have to change.

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first, and report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE).
