# Deploy on Railway

Any host that runs a Python web process, gives you https, and offers a persistent disk will work. These steps are for [Railway](https://railway.com/); the lessons (volume, `DB_PATH`, custom domain) apply anywhere.

The repo already contains what Railway needs: `requirements.txt` and a `Procfile` (`web: uvicorn main:app --host 0.0.0.0 --port $PORT`). `$PORT` is provided by Railway; never hard-code a port.

## 1. Create the service

1. **New Project, Deploy from GitHub repo**, and choose your fork.
2. Every push to the connected branch redeploys automatically. Run `python evals.py` before pushing.

## 2. Generate a public domain first

Service, **Settings, Networking, Public Networking, Generate Domain**. You need a URL for `BASE_URL`, and you can generate it before the first deploy succeeds. If it asks for a target port, leave it automatic or use the port printed in the deploy log (`Uvicorn running on http://0.0.0.0:<port>`). A 502 means the port is wrong.

## 3. Set the variables

Service, **Variables**. Add everything marked required in [configuration.md](configuration.md):

`ANTHROPIC_API_KEY`, `ADMIN_PHONE`, `BASE_URL`, `WA_VERIFY_TOKEN`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `WA_APP_SECRET`, `GOOGLE_CLIENT_JSON`, `FERNET_KEY`, plus `DB_PATH` and optionally `BOT_PHONE` and `MODEL`.

Tips:

- `BASE_URL` is `https://<your domain>` with no trailing slash.
- Railway may **stage** variable changes: click the Deploy / Apply button on the banner, or the running deployment keeps the old values.
- **If you create the service from a repo that has a `.env.example`, Railway may import its values.** This repo's file is intentionally blank, but always re-check the Variables tab.
- `GOOGLE_CLIENT_JSON` is the whole file. Set it from the CLI with `railway variables --set "GOOGLE_CLIENT_JSON=$(cat client_secret.json)"` or paste it in the dashboard.
- Missing required variables crash the app at startup with `KeyError: 'NAME'` in the deploy log.

## 4. Add a volume (so data survives deploys)

1. Service, **Volumes, Add**, mount path `/data`.
2. Set `DB_PATH=/data/bot.db`.

**Both are required.** A volume without `DB_PATH` is unused, and the database is wiped on every deploy (users, connected sheets, tokens). Test it: restart the service and message the bot; it should still know you.

## 5. Custom domain (needed for Google verification)

`*.up.railway.app` cannot be a Google authorized domain, so for a published app give the bot its own subdomain.

1. Service, **Settings, Networking, Custom Domain**, add `bot.<yourdomain>`.
2. At your DNS provider add the **CNAME** Railway shows and, if Railway asks for it, the **TXT** verification record (`_railway-verify.bot`).
3. Wait for the certificate. Until it is issued, the domain serves Railway's generic `*.up.railway.app` certificate, which browsers reject. It typically takes a few minutes.
4. In Google Cloud add `https://bot.<yourdomain>/oauth/callback` as a redirect URI **before** you change `BASE_URL`.
5. Set `BASE_URL=https://bot.<yourdomain>`.
6. Optionally point Meta's webhook at `https://bot.<yourdomain>/webhook`. The old Railway domain keeps working meanwhile.

## 6. Verify the deployment

```bash
# should print the challenge ("hello") and 200
curl -s -w " [%{http_code}]\n" "https://<domain>/webhook?hub.mode=subscribe&hub.verify_token=<WA_VERIFY_TOKEN>&hub.challenge=hello"

# should print the "sign-in link has expired" page and 400 (database and sign-in code are loaded)
curl -s -w " [%{http_code}]\n" "https://<domain>/login/x"
```

Then message the bot from your admin number and say `hi`. The root path `/` returns 404 by design; do not set a Railway health check on it.

## Renaming or moving the GitHub repository

Railway tracks the repository by its internal ID, so renaming it on GitHub does not break deployments. Push a small change afterwards to confirm that a new deployment starts. If it does not, open the service's **Settings, Source**: if Railway reports the repository as not found, disconnect and reconnect it. Also check that the repository is still allowed under GitHub, Settings, Applications, Railway, Configure.

## Updating

- **Rotate the Meta token:** update `WA_ACCESS_TOKEN` and redeploy.
- **Never change `FERNET_KEY` casually.** Credentials encrypted with the old key become unreadable and every user must sign in again. Keep a backup of the key.
- **Back up the database** by copying `/data/bot.db` (for example with `railway ssh`). `railway run` runs commands on your own machine, not in the container, so it cannot see the volume.

## Common deploy problems

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError: 'BASE_URL'` (or another variable) at startup | Variable missing, misspelled (case!), or staged but not deployed | Fix the name, click Deploy |
| Sign-in link returns a 500 | `GOOGLE_CLIENT_JSON` not the whole file | Paste the entire file (starts with `{"web":`) |
| Bot replies "Sorry, I hit a problem" | The Claude call failed (e.g. `401 invalid x-api-key`) | Fix `ANTHROPIC_API_KEY`, redeploy |
| 502 on the public URL | Wrong target port | Match the port in the deploy log |
| The bot stops replying right after a deploy; log shows `rejected webhook POST` | `WA_APP_SECRET` is wrong (or belongs to a different Meta app) | Copy the app secret again (see [Meta setup](setup-meta-whatsapp.md#app-secret-webhook-signature)) |
| Users disappear after a deploy | No volume, or `DB_PATH` not inside it | Section 4 |
