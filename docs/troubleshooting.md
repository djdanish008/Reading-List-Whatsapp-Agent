# Troubleshooting

Find your symptom, then the likely cause. Most problems are configuration, not code.

## The bot never replies

| Check | How | If it fails |
|---|---|---|
| Is the server running and reachable? | `curl "https://<domain>/webhook?hub.mode=subscribe&hub.verify_token=<token>&hub.challenge=ok"` should print `ok` | Server down, wrong domain, or token mismatch |
| Does Meta deliver real events? | Check your host's logs or the tunnel's request inspector for `POST /webhook` after you message the bot | If none arrive, the app is not subscribed to the WhatsApp account. See [Meta setup, step 5.6](setup-meta-whatsapp.md#5-webhook). The dashboard Test button does not prove this. |
| Does the reply fail to send? | Look for a failed status event (`"status":"failed"` with an `errors` list) | See the error code table below |
| Are you sending from the admin number? | `ADMIN_PHONE` must be digits only (no `+`) and must be a different number from the bot's | Fix `ADMIN_PHONE`, restart |

## Meta error codes

| Code | Meaning | Fix |
|---|---|---|
| `190` (subcode `463`) | Access token expired | New token, update `WA_ACCESS_TOKEN`, restart |
| `131031` | Business Account locked | [Check health](setup-meta-whatsapp.md#check-account-health-read-only): payment method, verification, business info, or app under the wrong portfolio |
| `131030` | Recipient not in allowed list | Add the number under API Setup, Manage phone number list |
| `131047` | Re-engagement message: more than 24 hours since the person last wrote to the bot | Expected when the bot tries to message someone first (for example a late waitlist approval). The person is still in; they are recognised the next time they say hi |

## Someone I approved from the waitlist was not told

WhatsApp only lets the bot message a person first within 24 hours of *their* last message to it. If you approve after that, the welcome fails quietly (you will see a failed status event with an error about the 24-hour window). The person is already approved: the next time they say hi, the bot recognises them. You can tell them yourself, or ask them to say hi again.

## An invited friend is told the bot is invite-only

`/invite <number>` stores the number in the form WhatsApp reports for the sender: digits with the country code, no `+`. The friend is then told "invite-only" if that form differs from what was typed. Common causes:

- **A foreign number typed without `+` and its country code.** A bare 10-digit number is read as Indian (`+91`). The confirmation shows the full number (`✅ Added +91...`); if the country code is wrong, ask for the right number and invite again with `+<country code> <number>`.
- **A country where WhatsApp uses a slightly different digit form** than the number people dial (it has differed for some Mexican and Argentine numbers, for example). Use the code form instead: send `/invite` alone and give your friend the link or code, which does not depend on number matching.
- The friend writes from a different number than the one you invited.

## Webhook POSTs are rejected (403)

Every `POST /webhook` must carry Meta's `X-Hub-Signature-256` header, computed with your app secret. The log shows `rejected webhook POST: missing or invalid X-Hub-Signature-256`, and Meta sees a 403.

- **Right after setting this up or deploying:** `WA_APP_SECRET` is wrong. Copy it again from **App settings, Basic, App secret** of the app that is subscribed to your WhatsApp account (not another app, not the access token).
- **Only requests you send by hand fail** (for example a `curl` test): that is expected, because you did not sign them. See [local development](local-development.md#test-without-whatsapp) for how to sign a test request.
- If you reset the app secret in Meta, update `WA_APP_SECRET` and restart.

## Webhook verification fails in Meta

- The callback URL must be exactly `https://<domain>/webhook`. A trailing comma or slash gives a 404.
- The verify token must match `WA_VERIFY_TOKEN` exactly.
- The server must be running and publicly reachable *when you click Verify and save*.
- With ngrok: check that the tunnel forwards to `http://localhost:8000` and not a mistyped address (the ngrok page will say `ERR_NGROK_8012`).

## Startup crashes

| Message | Cause |
|---|---|
| `KeyError: 'BASE_URL'` | `BASE_URL` not set in the real environment (export it locally; set it in the host's variables) |
| `KeyError: 'ADMIN_PHONE'` / `'WA_VERIFY_TOKEN'` / `'WA_ACCESS_TOKEN'` / `'WA_PHONE_NUMBER_ID'` / `'WA_APP_SECRET'` | Required variable missing or misspelled (names are case-sensitive) |
| `sqlite3.OperationalError: unable to open database file` | `DB_PATH` points to a folder that does not exist (for example a volume that is not mounted) |

## Bot replies "Sorry, I hit a problem and couldn't finish that"

The agent raised an exception. Look at the logs for `agent failed` and the traceback. The usual causes:

- `AuthenticationError ... invalid x-api-key`: wrong or revoked `ANTHROPIC_API_KEY`.
- A model name that your account cannot use: check `MODEL`.
- A Google API problem inside a tool, for example an expired or revoked refresh token. Ask the user to send `stop` and reconnect.

## Google sign-in problems

| Symptom | Cause | Fix |
|---|---|---|
| "Access blocked: This app's request is invalid" (`redirect_uri_mismatch`) | The redirect URI is not registered | Add `BASE_URL/oauth/callback` to the OAuth client, exactly |
| "has not completed the Google verification process" / `access_denied` | App is in Testing and the user is not a test user | Add them as a test user or publish the app |
| Server error on the sign-in link, log says `Client secrets must be for a web or installed app` | `GOOGLE_CLIENT_JSON` is only the inner object | Paste the entire `client_secret.json` |
| "This sign-in link has expired" | The link was already used, or the database was reset | Send any message to the bot for a fresh link. (Used links show "You're already connected".) |
| Sign-in works but the next save fails | Sheets or Drive API not enabled, or `FERNET_KEY` changed | Enable the APIs; restore the original key |
| Everyone has to sign in again after a deploy | Database not on a persistent volume, or `FERNET_KEY` changed | [Add a volume and set `DB_PATH`](deploy-railway.md#4-add-a-volume-so-data-survives-deploys); keep the key stable |

## The bot says "Your Google connection has expired or was removed"

Google refused to refresh the user's saved sign-in. In the logs the cause is `RefreshError: invalid_grant: Token has been expired or revoked`, followed by `a user's Google access was revoked or has expired`. Typical causes:

- **The user signed in while your Google app was still in Testing mode.** Sign-ins made then expire after about 7 days, even if you publish the app later. Everyone who signed in during testing has to sign in once more.
- The user removed the bot at [myaccount.google.com/permissions](https://myaccount.google.com/permissions), or changed or reset their Google security settings.
- The user signed in very many times (Google keeps a limited number of live sign-ins per account and app, and the oldest stop working).

What the bot does: it drops the dead credentials, **keeps the sheet id**, and replies with a fresh sign-in link, without fetching the page or calling the model. When the user signs in again, the bot reuses their existing sheet if Google still lets it open (their links are all still there), and otherwise creates a new one. Their old sheet stays in their Drive either way. Only a *permanent* refusal (`invalid_grant`) triggers this; temporary Google errors are retried normally.

If many users are affected at once, check that the Google app's publishing status is **In production** (see [Google Cloud setup](setup-google-cloud.md#publishing-your-app)).

## The bot said "Saved" but the link is not in the sheet

Older versions could do this: the model sometimes wrote "Saved ✅ ..." without calling the save tool. Current versions save in code (bare links) and verify claims (agent path); see [token-usage.md](token-usage.md#reliability-finding-the-old-loop-could-claim-a-save-that-never-happened). If it still happens, look for `model claimed a save without calling save_to_sheet` in the logs, and for `saving a link failed` (a Google or sheet error). Links saved while an old version was running may be missing; compare your chat with the sheet and resend any that are absent.

## Saved links look wrong

- **Empty or odd summaries.** Some sites block scrapers or render content with JavaScript, so the fetched text is nearly empty. The bot says it could not read the page and saves the link with a guessed title.
- **X/Twitter posts** use the public oEmbed endpoint, which only works for public posts. Deleted or private posts return an error and are saved from the URL alone.
- **"that address is not allowed", "that port is not allowed", "only http and https links are supported", "that link is not a web page".** The page fetcher refuses internal addresses, non-standard ports, other URL types and non-text content (PDFs, images) on purpose; see [SECURITY.md](../SECURITY.md). The link is still saved, from its URL alone.
- **"the site answered with an error (HTTP 4xx/5xx)".** The site refused the request or the page does not exist.
- **Very long pages** are cut off at 2 MB, and only the title, description and the first 3,000 characters of the main text go to the model.
- **Wrong tags.** Tags come from the model; adjust the system prompt in `agent.py` and run `python evals.py` plus a few manual checks.

## Local development

- `zsh: no matches found: https://...?s=48`: quote the URL.
- `pip` fails building `cryptography` (Rust errors): upgrade pip, or `pip install --only-binary=:all: -r requirements.txt`.
- Nothing prints after `uvicorn main:app`: wait several seconds on the first start; Python is compiling imports.
- `BASE_URL` changes in `.env` have no effect: export it in the shell (see [configuration](configuration.md#notes-on-loading)).
