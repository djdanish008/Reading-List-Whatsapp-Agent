# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's private reporting instead: on the repository page go to **Security, Report a vulnerability** (private vulnerability reporting). Include what you found, how to reproduce it, and the impact. You can expect an acknowledgement within a few days. Please give a reasonable time to fix before disclosing publicly.

If you have accidentally exposed a credential (an API key, a Meta token or app secret, `client_secret.json`, or `FERNET_KEY`), rotate it immediately at its provider; do not rely on deleting a commit.

## What the bot protects

- **Webhook requests are authenticated.** Every `POST /webhook` must carry Meta's `X-Hub-Signature-256` header, an HMAC-SHA256 of the raw body keyed with your Meta app secret (`WA_APP_SECRET`). Requests without a valid signature are rejected with 403 before anything is parsed, so nobody can forge messages even if they discover your URL. The comparison is constant-time.
- **The page fetcher cannot be aimed at internal systems** (SSRF protection, `safe_fetch.py`). A user can send any link, so each request is checked:
  - only `http`/`https`, only ports 80 and 443, no credentials in the URL;
  - the hostname is resolved first and **every** address must be globally routable. Loopback, private (RFC 1918), link-local (including cloud metadata `169.254.169.254`), shared/CGNAT, multicast, unspecified and reserved ranges are refused, for IPv4, IPv6 and IPv4-mapped IPv6;
  - the connection then goes to the address that was validated, not to a second DNS lookup, so DNS-rebinding tricks do not work (TLS still checks the certificate against the real hostname);
  - redirects are followed manually and **each hop is validated again**, with a limit of 5;
  - responses are capped at 2 MB and 20 seconds, and only text content types are accepted.
  Numeric tricks such as `http://2130706433/` and `http://0x7f.1/` are covered because the check runs on the resolved address.
- **Google access is minimal.** The only OAuth scope is `https://www.googleapis.com/auth/drive.file`. The bot can only see and edit the spreadsheet it created in the user's Drive.
- **Credentials are encrypted at rest** with Fernet (`FERNET_KEY`). Without the key, a copy of the database does not reveal usable Google tokens.
- **Users can leave.** `STOP` / `DISCONNECT` revokes the Google token and deletes the user's rows (`users`, `history`, `pending`) and their number from `invites` and from the "invited by" records of the people they invited (those people keep their access). Their unused invite codes are deleted. The sheet stays in the user's Drive.
- **Access control is plain code.** Invites, the admin commands, the daily limit and `STOP` are handled before the model is called, so they cannot be talked around. The user's identity (their phone number) is injected by the code into every tool call; the model cannot choose whose sheet to touch.
- **Secrets stay out of git.** `.env`, `client_secret.json` and `bot.db` are in `.gitignore`.

These protections are covered by automated tests (`pytest`, see `tests/`).

## What is stored

| Data | Stored as |
|---|---|
| Phone number | Plain text (users are looked up by it) |
| Google sheet ID | Plain text |
| Google OAuth credentials | Fernet-encrypted |
| Recent chat history (last messages) | Plain text, per phone number |
| Daily message counter | Plain text |
| Waitlist (`waitlist.phone`, request time) | Plain text; removed on approval, denial, `stop` or after 90 days |
| Who invited whom (`users.invited_by`, `invites.created_by`) | Plain text; replaced by `removed` when the inviter sends `STOP` |

The contents of the user's sheet live in their Google Drive, not in the bot's database.

## Known limitations

These are real gaps or trade-offs, listed so you can decide whether they matter for your deployment. Fixes are welcome as pull requests.

1. **Prompt injection from web pages.** Fetched page text goes to the model. A hostile page can try to steer it. The blast radius is small by design (tools only act on the caller's own sheet, and `drive.file` limits what that can reach), but summaries and tags can be manipulated. For messages that are just links, the model only gets a forced `record_link` tool (title, summary, tags), so it cannot call other tools at all; in the full agent loop a page can still try to make the model save or retag links.
2. **The fetcher only protects the bot's own server.** It does not stop users from having the bot read public pages they should not (for example internal sites that are reachable from the public internet), and it cannot judge page content.
3. **Residual SSRF edge cases.** The check treats the *resolved address* as the truth. Environments with unusual network translation (for example a NAT64 gateway that maps IPv6 prefixes onto private IPv4 networks) are not specially handled. If you run on such a network, add an egress firewall as well.
4. **Single process only.** The duplicate-message filter is in memory and SQLite is a local file. Do not run multiple instances.
5. **Plain-text phone numbers and chat history** in the database. Treat the database file and its backups as sensitive.
6. **No automatic data expiry.** Chat history is kept until the user sends `STOP`.
7. **`FERNET_KEY` and `WA_APP_SECRET` are single points of failure.** If `FERNET_KEY` is lost, stored credentials are unreadable; if it leaks together with the database, credentials are exposed. There is no key rotation tool yet.
8. **Meta access tokens expire** (system-user tokens can last about 60 days). Monitor delivery failures.
9. **Invites form a tree.** Every connected user can invite others (`INVITE_LIMIT`, default 10), so access spreads by trust, not by approval. `MAX_USERS` (default 200) caps the total and therefore the cost; lower it, or `INVITE_LIMIT`, if you want tighter control. Who invited whom (`users.invited_by`) is personal data stored in plain text; it is replaced by `removed` when the inviter sends `STOP`, and a person's number is added to the database when they are invited, before they have said anything to the bot.
10. **The waitlist stores the numbers of people who are not users yet.** They start the chat themselves and the list is capped (`WAITLIST_MAX`) and expires after 90 days, but your privacy policy should say so.
11. **No rate limiting on the webhook itself** beyond the per-user daily message limit; put the app behind your host's protections if you expect abuse.

## Hardening checklist for operators

- [ ] Use a system-user Meta token and note its expiry date
- [ ] Set `WA_APP_SECRET` (the bot will not start without it)
- [ ] Keep `FERNET_KEY` backed up in a password manager, separate from the database
- [ ] Run a single instance with the database on a persistent volume
- [ ] Restrict who can read your host's variables and logs (they contain message text)
- [ ] Keep `ADMIN_PHONE` yours alone; invites are the only way in
- [ ] Restrict outbound network access from the container if your platform allows it (defence in depth for the page fetcher)
- [ ] Publish an accurate privacy policy (see [docs/setup-google-cloud.md](docs/setup-google-cloud.md#publishing-your-app))
