# Architecture

This page explains how a WhatsApp message becomes a row in a Google Sheet, what is stored where, and why the code is shaped the way it is.

## Components

| Piece | File | Responsibility |
|---|---|---|
| Webhook | `main.py` | Receives WhatsApp events from Meta, answers verification, hands messages to a background task, sends replies |
| Sign-in server | `auth_server.py` | The FastAPI `app`, plus the two Google sign-in routes. `main.py` imports this `app` and adds the webhook routes, so everything runs in one process |
| Agent and gate | `agent.py` | The deterministic "gate", the Claude agent loop, the tools, the SQLite schema |
| Credential crypto | `crypto.py` | Fernet encrypt/decrypt of Google credentials |
| Data deletion | `stop_handler.py` | `STOP` / `DISCONNECT`: revoke token, delete rows |
| Safe page fetcher | `safe_fetch.py` | Downloads user-supplied URLs without reaching internal addresses (SSRF protection) |

HTTP routes served by the single app:

| Route | Purpose |
|---|---|
| `GET /webhook` | Meta's verification handshake (echoes `hub.challenge` if the verify token matches) |
| `POST /webhook` | Incoming messages and status events. Rejected with 403 unless the `X-Hub-Signature-256` header is a valid HMAC-SHA256 of the raw body under `WA_APP_SECRET` |
| `GET /login/<token>` | Starts Google sign-in for the user who owns `<token>` |
| `GET /oauth/callback` | Google redirects here after sign-in; creates the sheet and stores credentials |

There is deliberately no `/` route. A separate static site hosts the public home page and policies (see [setup-google-cloud.md](setup-google-cloud.md#publishing-your-app)).

## Message flow

```mermaid
sequenceDiagram
    participant U as User (WhatsApp)
    participant M as Meta Cloud API
    participant B as Bot (FastAPI)
    participant C as Claude
    participant G as Google Sheets

    U->>M: "https://example.com/post"
    M->>B: POST /webhook (signed with the app secret)
    B->>B: verify X-Hub-Signature-256 (403 if invalid)
    B-->>M: 200 OK (immediately, or Meta retries)
    Note over B: background task starts
    B->>B: gate(): STOP, invites, help, greeting, daily limit
    alt gate answers directly
        B->>M: reply text
    else needs the agent
        B->>C: system prompt + last 6 messages + tools
        C-->>B: tool_use fetch_page(url)
        B->>B: fetch page text
        C-->>B: tool_use save_to_sheet(url, title, summary, tags)
        B->>G: append row (with the user's own credentials)
        C-->>B: "Saved ✅ ..."
        B->>M: reply text
    end
    M->>U: reply
```

Key points:

- **Acknowledge fast, work later.** Meta expects a quick `200`. The webhook returns immediately and does the slow work (page fetch, Claude calls) in a FastAPI background task. Duplicate deliveries are dropped using an in-memory set of message IDs.
- **The gate runs first.** Anything that can be decided by plain code is decided before any model call.
- **Three paths after the gate.** "Show my last links" (and variants like "show my last 3 links") is answered **in code** straight from the sheet: newest first, always with the URL, no model call. A message that is *only* links (optionally with filler like "save this") takes the **one-call path**: code fetches each page, the model is called once with a forced `record_link` tool call (title, summary, tags), code saves the row and writes the confirmation. Anything else (questions, tag requests, users without a sheet) goes to the **agent loop**. See [token-usage.md](token-usage.md).
- **The agent loop** calls Claude with the tool definitions, executes any `tool_use` blocks, feeds the results back, and repeats until the model stops asking for tools. If the only tools used were `save_to_sheet` / `update_tags` and they succeeded, the loop ends there with a confirmation built in code (no extra model call). Only the final text is stored in history and sent to the user.
- **Dead Google sign-ins are handled in one place.** If Google permanently refuses a user's saved credentials (`invalid_grant`), the bot clears the credentials (keeping the sheet id), stops before fetching pages or calling the model, and replies with a fresh sign-in link. On the next sign-in the existing sheet is reused when Google lets the bot open it.
- **Claims are verified.** If the model's reply says "Saved" but no save happened, the bot saves the links in code. A model's text is never the only evidence that an action took place.
- **Usage logging.** After every message, one line records the path, number of model calls and token counts (no personal data).

## The gate (`agent.py: gate`)

Order matters. Each step either returns a reply (the model is never called) or falls through:

1. `STOP` / `DISCONNECT`: revoke and delete (works for anyone, even strangers).
2. `/invite <number>` (India as 10 digits, or any country as `+<country code> <number>`) and `/invite`: the admin without limits; any **connected** user up to `INVITE_LIMIT` invites. Refused when `MAX_USERS` is reached. Users who have not connected Google are asked to do that first; strangers fall through to the invite-only reply.
3. Admin only: `/requests`, `/approve <id|number|all>`, `/deny <id|number|all>` (the waitlist).
4. Unknown number: `join <code>` with a valid unused code creates the user and sends a welcome; `request` puts them on the waitlist; anything else gets a polite "invite-only" reply that explains both.
5. Known user: `help`, or a greeting like `hi`, returns the bulleted list of abilities (plus a sign-in link if not connected).
6. Daily message limit (`DAILY_LIMIT`; admin is exempt).
7. Otherwise, fall through to the agent.

**Why a gate instead of prompting the model?** It is cheaper (no model call for greetings), consistent (the help text is always the same), and safe: access control and deletion should never depend on a model following instructions.

## Tools

| Tool | Does | Notes |
|---|---|---|
| `fetch_page(url)` | Downloads a page and returns its title, description and main text, capped at 3000 characters. For `x.com` / `twitter.com` status URLs it calls the public oEmbed endpoint instead | Goes through `safe_fetch.py`: public addresses only, validated on every redirect, size/time capped. Errors are returned as text so the model can say so and still save the link |
| `connect_google()` | Creates a one-time token and returns `BASE_URL/login/<token>` | |
| `save_to_sheet(url, title, summary, tags)` | Appends a row: date, link, title, summary, tags | Uses the caller's own credentials |
| `list_recent(n)` | Returns the last `n` rows | Lets the model resolve "the last one". Reads only the end of a big sheet (see below) |
| `update_tags(url, tags)` | Finds the row by exact URL and replaces its tags | |

**Reading the sheet.** The sheet is the only copy of a user's links; the bot's database stores no links. "Show my last links" and `list_recent` read the sheet on every request. For sheets up to 1,000 grid rows that is one read of the whole sheet. For larger sheets (`BIG_SHEET_ROWS` in `agent.py`) the bot first reads only column B to find the last row, then fetches a window of the final rows (at least 30), and falls back to a full read only if many rows near the end were deleted.

The user's phone number is injected by the code (`NEEDS_PHONE`), never chosen by the model, so one user can never reach another user's sheet by prompt.

## Google sign-in flow

```mermaid
sequenceDiagram
    participant U as User
    participant B as Bot
    participant G as Google

    U->>B: "hi" (WhatsApp)
    B->>B: create one-time token in `pending`
    B-->>U: link BASE_URL/login/<token>
    U->>B: GET /login/<token>
    B->>B: build OAuth flow, store PKCE verifier
    B-->>U: redirect to Google
    U->>G: consent (scope: drive.file)
    G-->>U: redirect to /oauth/callback?code=...&state=<token>
    U->>B: GET /oauth/callback
    B->>G: exchange code for tokens
    B->>B: encrypt credentials (Fernet)
    B->>G: create "Reading List" sheet in the user's Drive
    B->>B: save sheet id + encrypted creds, mark token used
    B-->>U: "You're all set" page
```

Design choices:

- **Per-user OAuth, `drive.file` only.** The bot creates the sheet itself, so it never needs access to existing files. The sign-in link is generated per WhatsApp user so the Google account is bound to the right phone number.
- **One-time tokens.** The token is the OAuth `state`. After success it is moved to `used_tokens`, so reopening the link shows "You're already connected" instead of an error.
- **PKCE.** The code verifier is stored with the pending token and replayed at the callback.

## Data model (SQLite)

| Table | Columns | Purpose |
|---|---|---|
| `users` | `phone` (PK), `sheet_id`, `creds`, `msgs_today`, `day`, `invited_by` | Who may use the bot; their sheet; **encrypted** credentials; daily message count; who invited them (`removed` after the inviter sends `STOP`) |
| `invites` | `code` (PK), `used_by`, `created_by` | One-time invite codes. `used_by` is `NULL` while unused, the phone while used, `removed` after that user sends `STOP`. `created_by` is who made the code; unused codes are deleted when their creator sends `STOP` |
| `pending` | `token` (PK), `phone`, `verifier` | In-flight Google sign-ins |
| `waitlist` | `id` (autoincrement), `phone` (unique), `requested_at` | People who asked for an invite. Removed on approval, denial, `stop`, when they get in another way, and automatically after 90 days |
| `used_tokens` | `token` (PK) | Completed sign-in tokens (for the "already connected" page) |
| `history` | `id`, `phone`, `role`, `text` | Recent conversation (last 6 messages are sent to the model) |

Tables are created automatically at startup, and columns added in later versions (`invited_by`, `created_by`) are added to an existing database automatically (SQLite's `CREATE TABLE IF NOT EXISTS` never adds columns, so the code checks and runs `ALTER TABLE`).

**The waitlist.** A stranger sends `request`; the admin sees `/requests` (oldest first, each with a stable `#id`) and answers with `/approve` or `/deny`. Approving adds the person as a user invited by the admin (subject to `MAX_USERS`) and sends them a welcome. WhatsApp only lets the bot message someone first within 24 hours of *their* last message, so that notification is best effort (`agent.notify`, wired to the WhatsApp sender in `main.py`); otherwise the person is simply recognised the next time they say hi.

Invites used by a person = people they brought in (`users.invited_by`) plus unused codes they created. A redeemed code therefore counts once, and when an invitee leaves, the inviter gets the slot back. Credentials are stored as Fernet tokens (they start with `gAAAAA`). On startup, if `FERNET_KEY` is set, any leftover plaintext credentials are encrypted automatically.

## Design decisions and trade-offs

| Decision | Why | Trade-off |
|---|---|---|
| SQLite, one process | Zero infrastructure, trivial to back up, fine for hundreds of users | Cannot scale horizontally; in-memory duplicate filter is per process |
| Background tasks, not a queue | Simple, no extra service | A crash loses in-flight messages (Meta retries unacknowledged ones, but we acknowledge immediately) |
| Claude Haiku by default | Cheap and fast enough for summaries and tool calls | Swap with `MODEL` for higher quality |
| Plain-code gate | Predictable, free, secure | More code than "just prompt it" |
| Phone number as the identity | It is what WhatsApp gives us | Stored in plain text so users can be looked up |
| History of 6 messages | Enough for "the last one" follow-ups | Not a long-term memory |

## Extending it

- **A new tool:** write a function, add it to `TOOLS`, add its JSON schema to `tools`, and add its name to `NEEDS_PHONE` if it needs to know who is asking.
- **A new command:** add a branch in `gate()`. Keep it deterministic.
- **A different storage target** (Notion, Airtable, a database): replace `_ws`, `save_to_sheet`, `list_recent`, `update_tags`, and the sign-in flow.
- **A different channel** (Telegram, Signal): replace `main.py`. `agent.run(phone, text)` is channel-agnostic: it takes an identifier and text and returns the reply.
