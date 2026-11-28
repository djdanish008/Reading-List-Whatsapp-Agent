# Configuration reference

All configuration is through environment variables. Locally, put them in a `.env` file (copy `.env.example`). In production, set them in your host's variables screen. Never commit `.env`.

Names are case-sensitive. Values must not have quotes or trailing spaces.

## Required

| Variable | Example | What it is |
|---|---|---|
| `ANTHROPIC_API_KEY` | `sk-ant-...` | Your Claude API key. **Secret.** |
| `ADMIN_PHONE` | `919876543210` | Your own WhatsApp number: digits only, country code first, **no `+`**. Exempt from the daily message limit and the invite limit. Must **not** be the bot's own number (you cannot message yourself). |
| `BASE_URL` | `https://bot.example.com` | The public https URL of this app. **No trailing slash.** Used to build the Google redirect URI (`BASE_URL/oauth/callback`) and the sign-in links. Must be https in production. |
| `WA_VERIFY_TOKEN` | any random string | You invent this and type the same value into Meta's webhook form. |
| `WA_ACCESS_TOKEN` | `EAAG...` | Meta access token (use a system-user token). **Secret.** Expires; see [Meta setup](setup-meta-whatsapp.md#4-access-token). |
| `WA_PHONE_NUMBER_ID` | `123456789012345` | The ID of the WhatsApp number the bot sends from (not the phone number itself). |
| `WA_APP_SECRET` | 32-character hex string | Your Meta **app secret** (App settings, Basic, *App secret*, Show). The bot uses it to check the `X-Hub-Signature-256` header on every `POST /webhook`, and rejects requests that were not signed by Meta (HTTP 403). **Secret.** If it is wrong, the bot receives nothing; see [troubleshooting](troubleshooting.md#webhook-posts-are-rejected-403). |
| `GOOGLE_CLIENT_JSON` | `{"web":{"client_id":...}}` | The **entire contents** of the OAuth client's `client_secret.json`, starting with `{"web":`. **Secret.** If you paste only the inner object, sign-in fails with "Client secrets must be for a web or installed app". |
| `FERNET_KEY` | 44-character string | Encrypts stored Google credentials. Generate once with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. **Secret. Back it up.** If you lose it, stored credentials cannot be decrypted and every user must sign in again. |

## Optional

| Variable | Default | What it is |
|---|---|---|
| `BOT_PHONE` | empty | The bot's own WhatsApp number (digits only). When set, `/invite` replies include a tap-to-chat `wa.me` link. |
| `DB_PATH` | `bot.db` | SQLite file location. On a platform with persistent volumes, point it **inside the mounted volume** (e.g. `/data/bot.db`), otherwise the data is lost on every deploy. |
| `MODEL` | `claude-haiku-4-5` | The Claude model used by the agent. |
| `DAILY_LIMIT` | `10` | Messages each user may send per day. The admin is exempt. |
| `INVITE_LIMIT` | `10` | People each user may invite (numbers added plus unused codes). The admin is exempt. |
| `WAITLIST_MAX` | `100` | People who can be waiting for an invite at once. Further requests are told the list is full. |
| `MAX_USERS` | `200` | Total users allowed, including the admin. When reached, `/invite` and `join <code>` are refused with "I'm full for now". Protects your Claude bill. |

## Things that are constants in code (for now)

| Constant | Where | Value |
|---|---|---|
| Graph API version | `main.py` | `v21.0` |
| Page text sent to the model | `agent.py` `PAGE_CHARS` | 3000 characters of title, description and main content |
| Links saved per message | `agent.py` `MAX_LINKS_PER_MESSAGE` | 5 |
| Links shown by "show my last links" | `agent.py` `DEFAULT_SHOWN` / `MAX_SHOWN` | 5 by default, at most 10 |
| Sheet size above which only the last rows are read | `agent.py` `BIG_SHEET_ROWS` | 1000 grid rows |
| Page download limits | `safe_fetch.py` | 2 MB, 20 s overall, 5 redirects, ports 80/443 only, text content only |
| Waitlist request lifetime | `agent.py` `WAITLIST_DAYS` | 90 days, then deleted |
| History sent to the model | `agent.py` `get_history` | last 6 messages |
| OAuth scope | `agent.py` `SCOPES` | `drive.file` only |

## Notes on loading

- `agent.py` loads `.env` with `python-dotenv`, but `auth_server.py` reads `BASE_URL` and `DB_PATH` before that happens. Locally, **export `BASE_URL` in your shell** (and `DB_PATH` if you change it) rather than relying on `.env` alone. On a hosting platform the variables are real environment variables, so this does not matter.
- `GOOGLE_CLIENT_JSON` is read when someone signs in, not at startup. A missing or malformed value shows up as an error on the sign-in link, not as a crash at boot.
- If `FERNET_KEY` is missing, new Google sign-ins fail with a friendly error page (no sheet is created). Old plaintext credentials can still be read, but refreshing an expired token also needs the key, so treat `FERNET_KEY` as required.
