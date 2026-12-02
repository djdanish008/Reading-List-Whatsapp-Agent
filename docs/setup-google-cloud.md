# Google Cloud setup

The bot signs each user in with Google and creates a spreadsheet in **their** Drive. This guide covers the project, APIs, OAuth client, and what is needed to publish it for real users.

## 1. Project and APIs

1. In the [Google Cloud Console](https://console.cloud.google.com/), create a project (or pick one).
2. **APIs & Services, Library**: enable **Google Sheets API** and **Google Drive API**.
   If you skip this you will see `403: Google Sheets API has not been used in project ... before or it is disabled`. Enable it, wait a couple of minutes, retry.

## 2. Consent screen (Google Auth Platform)

1. Set the **app name** and **support email**; choose audience **External**.
2. Under **Data access**, add exactly one scope: `https://www.googleapis.com/auth/drive.file`.
   It is a non-sensitive scope that only lets the app touch files it created itself. Do not add `drive` or `spreadsheets`.
3. While the app is in **Testing**, only the accounts you list as **test users** can sign in, and (per Google's documentation at the time of writing) refresh tokens expire after about 7 days. Add your own account as a test user while developing. **Expect everyone who signed in during Testing to be asked to sign in again about a week later**, even if you publish in the meantime; the bot handles that by sending them a fresh link (see [troubleshooting](troubleshooting.md#the-bot-says-your-google-connection-has-expired-or-was-removed)).

## 3. Create the OAuth client

1. **APIs & Services, Credentials, Create credentials, OAuth client ID**, type **Web application**.
2. **Authorized redirect URIs**, add:
   - `https://<your-domain>/oauth/callback` (production)
   - Your tunnel URL for local work, e.g. `https://<tunnel>.ngrok-free.app/oauth/callback` (Google requires https for non-localhost redirects)
3. Save and wait a few minutes.
4. **Download JSON** (`client_secret.json`). Keep it out of git. Its full contents become the `GOOGLE_CLIENT_JSON` environment variable. It must start with `{"web":`.

The redirect URI the bot sends is always `BASE_URL + "/oauth/callback"`, so `BASE_URL` and the registered URI must match exactly (scheme, host, no trailing slash).

## 4. Errors you may meet

| Symptom | Cause | Fix |
|---|---|---|
| Google page: "Access blocked: This app's request is invalid" (`redirect_uri_mismatch`) | The redirect URI the app sends is not registered | Add `BASE_URL/oauth/callback` exactly, wait a few minutes |
| "Access blocked ... has not completed the Google verification process" or `access_denied` | The account is not a test user while the app is in Testing | Add it under Audience, Test users, or publish the app |
| `403 Google Sheets API has not been used` | API not enabled | Enable the Sheets and Drive APIs |
| Sign-in link gives a server error: `Client secrets must be for a web or installed app` | `GOOGLE_CLIENT_JSON` is missing the outer `{"web": ...}` | Paste the entire file |

## Publishing your app

To let people outside your test list sign in, move the app to **Production** (Audience, Publish app). Because the bot uses only the non-sensitive `drive.file` scope, Google typically needs just a **brand verification** (no security assessment or demo video). For that you need:

- A **home page** that describes the app (not only a login screen).
- A **privacy policy** and **terms of service** on a domain you own.
- That domain verified in **Google Search Console** (verify the top-level domain, with the same Google account that owns the Cloud project) and listed under **Authorized domains**.
- **Branding** filled in to match your live site exactly: app name, support email, a 120x120 logo, home page / privacy / terms URLs.

Important details:

- **The OAuth redirect must be on an authorized domain too.** A platform subdomain such as `*.up.railway.app` cannot be an authorized domain, so give the bot its own subdomain (for example `bot.example.com`) and set `BASE_URL` to it. Your public pages can live on another subdomain (for example `www.example.com` or `reader.example.com`).
- **Your privacy policy must match what the code does.** For this bot: scope `drive.file` only; no email or profile access; WhatsApp number, messages and page text are processed; text is sent to Anthropic, Meta and Google; credentials are encrypted at rest while phone number and sheet ID are not; `STOP` deletes the data. Include the Google API Services User Data Policy "Limited Use" statement. If you change the code, change the policy.
- Publish **after** the pages and redirect URI are live.
- Google may ask for changes by email to the support/developer address. Check it.

A static page template with a home page, privacy policy and terms matching this bot is easy to host as a separate tiny service. It does not belong inside the bot, which has no `/` route by design.
