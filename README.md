<div align="center">

# Reading List

### Forward any link on WhatsApp, and it lands in your Google Sheet with a title, summary and tags.

<a href="https://reader.savvytot.com"><img alt="Join the waitlist" height="52" src="https://img.shields.io/badge/Join%20the%20waitlist-25D366?style=for-the-badge&logo=whatsapp&logoColor=white"></a>

<sub>Invite-only for now &nbsp;·&nbsp; free to use &nbsp;·&nbsp; leave any time with one message</sub>

<br>

<img src="docs/images/demo.svg" alt="A WhatsApp chat on the left, where links are sent and the bot replies Saved; and the Google Sheet on the right, where each link becomes a row with date, link, title, summary and tags" width="880">

<sub><i>Illustration: a chat on one side, the sheet it fills on the other.</i></sub>

<br><br>

[How it works](#how-it-works) &nbsp;·&nbsp; [Privacy](#your-privacy-in-plain-words) &nbsp;·&nbsp; [FAQ](#faq) &nbsp;·&nbsp; [Run your own copy](#run-your-own-copy) &nbsp;·&nbsp; [For developers](#for-developers)

</div>

---

## How it works

| 📲 **1. Message the bot** | 🔑 **2. Sign in with Google** | 🔗 **3. Forward links** |
|:---:|:---:|:---:|
| Join the waitlist (send `request` on WhatsApp). When you're approved, say hi. | Tap the personal link the bot sends you. It creates one sheet called **Reading List** in your own Google Drive. | Send any link. A few seconds later it is a new row: title, one-sentence summary and tags. |

No code, no app to install, no jargon. Everything happens in the chat you already use.

**What you can send**

| You send | You get |
|---|---|
| a link (an article, a GitHub page, a public X post) | it is saved to your sheet, and the bot replies `Saved ✅ <title> (tags: …)` |
| `show my last links` (or `show my last link`, `show my last 3 links`) | your latest links, newest first, each with its URL |
| `change the tags of the last one to ai, tools` | the tags are updated |
| `/invite 9876543210` (India) or `/invite +44 7911 123456` (any country) | a friend is added, and you get a chat link to send them (you can invite up to 10) |
| `help` | this list again |
| `stop` | everything stored about you is deleted (see below) |

---

## Your privacy, in plain words

- 🔒 **It only touches the one sheet it creates.** It uses Google's narrowest file permission (`drive.file`). It cannot see the rest of your Drive, your email or your contacts.
- 🚫 **Your data is never sold or used for ads**, and it is not used to train models. The page text of the links you send is passed to Anthropic's Claude to write the summary, under Anthropic's terms.
- 🗑️ **Send `STOP` at any time.** The bot revokes its Google access and deletes what it stores about you. Your sheet stays in your Drive, because it is yours.
- 🔐 **Your Google sign-in is stored encrypted.**

Read the full [Privacy Policy](https://reader.savvytot.com/privacy) and [Terms of Service](https://reader.savvytot.com/terms).

---

## FAQ

<details>
<summary><b>Is it free?</b></summary>

Yes, for you. It is free while it is invite-only, with a limit of 10 messages a day per person to keep running costs low. If you run your own copy, there are small costs; see [below](#what-you-need).
</details>

<details>
<summary><b>How do I get in?</b></summary>

Tap **Join the waitlist** above, then send `request` to the bot on WhatsApp. The owner approves people by hand, and you get a message if you are approved. If you don't hear back, say hi again in a few days. You can also ask anyone who already uses it: every user can invite up to 10 people.
</details>

<details>
<summary><b>Who can see my sheet?</b></summary>

Only you, unless you share it yourself. It lives in your Google Drive. The bot touches it only to add rows, show your latest links and change tags. To do that, the server keeps an encrypted Google access token for that one sheet.
</details>

<details>
<summary><b>Which links work?</b></summary>

Articles and blog posts, documentation, GitHub pages and **public posts on X**. A few things don't work well: pages behind a login or paywall, private or deleted posts, and files such as PDFs, images and videos. If the bot can't read a page, it still saves the link and tells you so. You can send up to 5 links in one message.
</details>

<details>
<summary><b>Do you read my messages?</b></summary>

Your messages and the bot's replies are stored so it can follow up ("change the tags of the last one") and are deleted when you send `stop`. Links and page text are processed by AI to write summaries. The [Privacy Policy](https://reader.savvytot.com/privacy) has the full list.
</details>

<details>
<summary><b>How do I leave?</b></summary>

Send `stop` to the bot. You can also remove its access in your Google account at [myaccount.google.com/permissions](https://myaccount.google.com/permissions). Your sheet is yours to keep or delete.
</details>

---

## Run your own copy

**Want your own private bot?** Plan for about 45 minutes and five accounts, most of them free or cheap. (If you want to use your own phone number instead of Meta's test number, Meta's business verification can take days.)

### What you need

| Account | What it is for | Rough cost | Link |
|---|---|---|---|
| **Anthropic API** | Claude writes the titles, summaries and tags | pay as you go, about **$0.002 per saved link** with the default model | [console.anthropic.com](https://console.anthropic.com/) |
| **Google Cloud** | "Sign in with Google" and the Sheets API | **free** for this use | [console.cloud.google.com](https://console.cloud.google.com/) |
| **Meta for Developers** | the WhatsApp Cloud API | **free** with Meta's test number; your own number needs business verification and a payment method (replies to messages people send you are free) | [developers.facebook.com](https://developers.facebook.com/) |
| **Railway** | hosts the bot and its database | about **$5 a month** (check their current pricing) | [railway.com](https://railway.com/) |
| **GitHub** | your fork of this repository | **free** | [github.com](https://github.com/) |

Total: roughly **$5 a month plus pennies** for the AI.

### Deploy

<!--
  TODO (maintainer): publish a Railway template from this project (see docs/railway-template.md),
  then replace TEMPLATE_CODE and uncomment the button below. It pre-fills every variable with a description.

  [![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/new/template/TEMPLATE_CODE)
-->

Fork this repository, then follow the six steps below. Each step links to a detailed guide.

### Step by step

**1. Get an Anthropic API key**
Open the [Anthropic Console](https://console.anthropic.com/), go to **API keys**, click **Create key**, and copy it. Add a few dollars of credit. This is your `ANTHROPIC_API_KEY`.
<!-- 📸 screenshot: docs/images/steps/01-anthropic-key.png -->

**2. Create the Google OAuth client** ([guide](docs/setup-google-cloud.md))
In [Google Cloud](https://console.cloud.google.com/), create a project and enable the **Google Sheets API** and **Google Drive API**. Set up the consent screen (External, with the single scope `drive.file`). Then **Credentials → Create credentials → OAuth client ID → Web application**, and download the JSON. Its whole contents are your `GOOGLE_CLIENT_JSON`. You'll add the redirect URI after step 4, when you know your address.
<!-- 📸 screenshot: docs/images/steps/02-google-oauth-client.png -->

**3. Set up WhatsApp** ([guide](docs/setup-meta-whatsapp.md))
On [Meta for Developers](https://developers.facebook.com/), create an app with the **WhatsApp** product. On **API Setup** you get a free test number: copy its **Phone number ID** (`WA_PHONE_NUMBER_ID`), add your own phone under **To** and verify it, and note your **App secret** (App settings → Basic) for `WA_APP_SECRET`. Make up a random string for `WA_VERIFY_TOKEN`. For the access token, create a system-user token (the one on the page expires after an hour).
<!-- 📸 screenshot: docs/images/steps/03-whatsapp-api-setup.png -->

**4. Deploy on Railway** ([guide](docs/deploy-railway.md))
**New Project → Deploy from GitHub repo** and pick your fork. In **Variables**, paste the values from the table below. Generate the encryption key once with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and **keep a backup of it**. Add a **Volume** mounted at `/data` and set `DB_PATH=/data/bot.db`. Under **Settings → Networking**, generate a domain and set `BASE_URL` to `https://<that domain>`. Back in Google Cloud, add `https://<that domain>/oauth/callback` as an authorized redirect URI.
<!-- 📸 screenshot: docs/images/steps/04-railway-variables.png -->

**5. Connect the webhook**
In Meta, go to **WhatsApp → Configuration**, set the callback URL to `https://<your domain>/webhook` and the verify token to your `WA_VERIFY_TOKEN`, click **Verify and save**, and subscribe to **messages**. Then subscribe your app to the WhatsApp account (one API call, described in the [guide](docs/setup-meta-whatsapp.md#5-webhook)). Without that, no messages arrive.
<!-- 📸 screenshot: docs/images/steps/05-webhook.png -->

**6. Send your first link**
From the phone you set as `ADMIN_PHONE` (it must **not** be the bot's own number), message the test number `hi`. The bot sends a sign-in link: open it, approve access, then send any link. A row appears in a new **Reading List** sheet in your Drive.
<!-- 📸 screenshot: docs/images/steps/06-first-link.png -->

### Environment variables

Set these in Railway (locally, in a `.env` file; copy `.env.example`). Names are case-sensitive; no quotes or trailing spaces.

| Name | Where to get it | Example |
|---|---|---|
| `ANTHROPIC_API_KEY` | Anthropic Console → API keys | `sk-ant-…` |
| `ADMIN_PHONE` | your own WhatsApp number, digits only with country code, **no `+`** | `919876543210` |
| `BASE_URL` | your Railway public domain, **no trailing slash** | `https://bot.up.railway.app` |
| `WA_VERIFY_TOKEN` | any random string you invent; the same text goes into Meta's webhook form | `k3j9x-random` |
| `WA_ACCESS_TOKEN` | Meta system-user token (Business settings → System users) | `EAAG…` |
| `WA_PHONE_NUMBER_ID` | Meta → WhatsApp → API Setup | `123456789012345` |
| `WA_APP_SECRET` | Meta → App settings → Basic → App secret | `0a1b2c…` (32 characters) |
| `GOOGLE_CLIENT_JSON` | the **whole** downloaded OAuth `client_secret.json`, starting `{"web":` | `{"web":{"client_id":"…"}}` |
| `FERNET_KEY` | generate it once (command in step 4); back it up | `Zm9v…=` (44 characters) |
| `DB_PATH` | the path inside your Railway volume | `/data/bot.db` |
| `BOT_PHONE` *(optional)* | the bot's own number, digits only; makes `/invite` return a tap-to-chat link | `919800000000` |
| `MODEL` *(optional)* | the Claude model to use | `claude-haiku-4-5` |
| `DAILY_LIMIT`, `INVITE_LIMIT`, `MAX_USERS`, `WAITLIST_MAX` *(optional)* | usage controls: messages per day (10), invites per person (10), total users (200), waitlist size (100) | `10`, `10`, `200`, `100` |

The full reference is in [docs/configuration.md](docs/configuration.md).

### Troubleshooting

| What you see | Likely cause | Fix |
|---|---|---|
| The bot never replies | Your app isn't subscribed to the WhatsApp account, or the webhook URL is wrong | Do the subscription call in step 5; check the callback URL is exactly `https://<domain>/webhook` |
| Meta's **Verify and save** fails | Wrong verify token, a typo in the URL (a trailing comma or slash breaks it), or the app isn't running | Match `WA_VERIFY_TOKEN` exactly; make sure the Railway deploy is green first |
| Meta error **190**, "session has expired" | The access token expired (the one on the API Setup page lasts about an hour) | Create a system-user token, update `WA_ACCESS_TOKEN`, redeploy |
| Meta error **131030**, recipient not in allowed list | You are using the test number and haven't added the phone | API Setup → **To** → Manage phone number list, and verify the code |
| Meta error **131047**, "re-engagement message" | The bot tried to message someone more than 24 hours after they last wrote to it | Expected for old approvals; the person is still in and is recognised next time they say hi |
| Meta error **131031**, "Business Account locked" | A payment method, business info or verification is missing, or the app belongs to a different business than the one you verified | [Check the account health](docs/setup-meta-whatsapp.md#check-account-health-read-only) |
| The webhook returns **403** to Meta | `WA_APP_SECRET` is wrong or belongs to another app | Copy it again from the app that is subscribed to your WhatsApp account |
| Google says "Access blocked: this app's request is invalid" | The redirect URI isn't registered | Add `https://<domain>/oauth/callback` to the OAuth client |
| The sign-in link shows a server error | `GOOGLE_CLIENT_JSON` is only the inner object | Paste the entire `client_secret.json` |
| The app crashes on start with `KeyError: 'NAME'` | A required variable is missing or misspelled | Fix the name in Railway, and apply the change |
| Everyone has to sign in again after a deploy | The database isn't on the volume | Mount a volume at `/data` and set `DB_PATH=/data/bot.db` |

More in [docs/troubleshooting.md](docs/troubleshooting.md).

---

## For developers

### How it fits together

```mermaid
flowchart LR
    U[User on WhatsApp] -->|message| M[Meta WhatsApp Cloud API]
    M -->|POST /webhook, signed| B[Bot: FastAPI]
    B --> G{Gate: plain code}
    G -->|help, invites, waitlist, STOP, limits, show my links| M
    G -->|a bare link| F[One model call, then save in code]
    G -->|anything else| C[Claude agent loop + tools]
    F --> S[(User's Google Sheet)]
    C -->|fetch_page| W[(Web pages / X oEmbed)]
    C -->|save_to_sheet, list_recent, update_tags| S
    C -->|reply| M
    M --> U
    B <--> D[(SQLite)]
```

A deterministic **gate** handles everything that plain code can decide (access, invites, limits, `STOP`, help), so those cannot be talked around by the model. Messages that are just links take a one-call fast path; the rest go through a small tool-using agent. Read the full walkthrough, data model and design decisions in [docs/architecture.md](docs/architecture.md), and what each message costs in [docs/token-usage.md](docs/token-usage.md).

### Project layout

```
main.py             WhatsApp webhook (GET verify, signed POST), reply sender
auth_server.py      FastAPI app: Google sign-in routes (/login/<token>, /oauth/callback)
agent.py            Gate (commands, invites, waitlist, limits), agent loop, tools, SQLite schema
crypto.py           Fernet helpers for credentials at rest
stop_handler.py     STOP / DISCONNECT: revoke token and delete user data
safe_fetch.py       SSRF-safe page downloader used by the fetch_page tool
migrate_creds.py    One-off migration for plaintext credentials (also runs at startup)
tests/              pytest suite (security, invites, waitlist, links, phone numbers)
evals.py            Live check that fetch_page returns the right content for known links
docs/               Setup guides, architecture, configuration, token usage, troubleshooting
Procfile            Process definition (web: uvicorn main:app ...)
```

### Run it locally

```bash
git clone https://github.com/<you>/<this-repo>.git && cd <this-repo>
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                 # fill it in (see docs/configuration.md)

# terminal 1: a public https tunnel
ngrok http 8000
# terminal 2: run the bot (BASE_URL = your ngrok https URL)
export BASE_URL=https://<your-tunnel>.ngrok-free.app
uvicorn main:app --port 8000
```

Then point Meta's webhook at `https://<your-tunnel>/webhook` and add `https://<your-tunnel>/oauth/callback` as a Google redirect URI. The [local development guide](docs/local-development.md) also shows how to exercise the gate with no WhatsApp account and how to sign a test webhook request.

### Tests and evals

```bash
pytest                # offline: webhook signature, SSRF protection, invites, waitlist, links (no network)
python evals.py       # live: checks fetch_page reads real pages (needs internet)
```

Run both before every deploy.

### Known limitations

- **Single process only.** The duplicate-message filter is in memory and SQLite is a local file.
- **A bare 10-digit number in `/invite` means India.** Use `+` and the country code for other countries.
- **The Graph API version is hard-coded** (`v21.0` in `main.py`).
- **Web pages are untrusted input** for the model (prompt injection), and a few other trade-offs are listed in [SECURITY.md](SECURITY.md#known-limitations). Please read it before exposing the bot publicly.

### Roadmap

Ideas that are not implemented yet are recorded in [docs/roadmap.md](docs/roadmap.md). The main one is **WhatsApp Business app coexistence**: using an existing Business app number as the bot's number instead of a dedicated one.

### Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first, and report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

---

<div align="center">

**License:** [MIT](LICENSE) &nbsp;·&nbsp; **Support:** [mail2mddanish@gmail.com](mailto:mail2mddanish@gmail.com)

<sub>Built with <a href="https://www.anthropic.com/claude">Claude</a>, <a href="https://fastapi.tiangolo.com/">FastAPI</a>, <a href="https://docs.gspread.org/">gspread</a>, the <a href="https://developers.facebook.com/docs/whatsapp/cloud-api">WhatsApp Cloud API</a> and <a href="https://railway.com/">Railway</a>.</sub>

</div>
