# Publishing a Railway template (the one-click Deploy button)

A Railway **template** turns this project into a button: whoever clicks it gets their own copy deployed, with a form that asks for each variable and shows its description. Only the repository owner can publish one. This page is the checklist for doing it, and the text to paste.

## Publish it

1. In Railway, open a project that runs this repository (or create one: **New Project, Deploy from GitHub repo**).
2. Go to the project's **Settings, Generate Template from Project** (or **Workspace settings, Templates, New Template**).
3. Check the service uses your public repository and the start command comes from the `Procfile`.
4. Add a **Volume** to the service, mounted at `/data`.
5. Add the variables from the table below. Fill in the **description** for each: Railway shows it next to the input box. Leave secret values blank so the person deploying must enter them, except where a generated default is suggested.
6. **Publish** the template, copy its URL (it ends in a template code), and put it in `README.md`: replace `TEMPLATE_CODE` in the commented-out button and remove the comment markers.

```markdown
[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/new/template/TEMPLATE_CODE)
```

## Variables and descriptions to paste

| Variable | Required | Description to show | Default or suggestion |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | yes | Your Claude API key from console.anthropic.com (API keys). | blank |
| `ADMIN_PHONE` | yes | Your own WhatsApp number: digits only, country code first, no "+" (for example 919876543210). It must not be the bot's own number. | blank |
| `BASE_URL` | yes | The public https address of this service, with no trailing slash. After the first deploy, generate a domain under Settings, Networking and paste it here. | `https://${{RAILWAY_PUBLIC_DOMAIN}}` if your template supports reference variables, otherwise blank |
| `WA_VERIFY_TOKEN` | yes | Any random string. You will type the same text into Meta's webhook form. | `${{secret(32)}}` if template functions are available, otherwise blank |
| `WA_ACCESS_TOKEN` | yes | Meta system-user access token (Business settings, System users). The temporary token on the API Setup page expires after an hour. | blank |
| `WA_PHONE_NUMBER_ID` | yes | The ID of the WhatsApp number the bot sends from: Meta, WhatsApp, API Setup. | blank |
| `WA_APP_SECRET` | yes | Your Meta app secret: App settings, Basic, App secret. Used to check that webhook requests really come from Meta. | blank |
| `GOOGLE_CLIENT_JSON` | yes | The entire contents of the Google OAuth client's `client_secret.json`, starting with `{"web":`. | blank |
| `FERNET_KEY` | yes | Encryption key for stored Google sign-ins. Generate once with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and keep a backup. Losing it signs everyone out. | blank (a random string is not a valid key) |
| `DB_PATH` | yes | Where the database lives. Keep it inside the volume so data survives deploys. | `/data/bot.db` |
| `BOT_PHONE` | no | The bot's own WhatsApp number, digits only. Lets `/invite` return a tap-to-chat link. | blank |
| `MODEL` | no | The Claude model to use. | `claude-haiku-4-5` |
| `DAILY_LIMIT` | no | Messages each user may send per day. | `10` |
| `INVITE_LIMIT` | no | People each user may invite. | `10` |
| `MAX_USERS` | no | Total users allowed, to cap your costs. | `200` |
| `WAITLIST_MAX` | no | People who can wait for an invite at once. | `100` |

`${{secret(32)}}` and `${{RAILWAY_PUBLIC_DOMAIN}}` are Railway template features; check Railway's current documentation, because the syntax and availability can change. If they are not available, leave those two blank and the README's steps tell people what to enter.

## After someone clicks the button

They still need to do the parts a template cannot: create the Google OAuth client and add the redirect URI, set up the Meta app and subscribe it to the WhatsApp account, and connect the webhook. The README's step-by-step section walks through those in order.
