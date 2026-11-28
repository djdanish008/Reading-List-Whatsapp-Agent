# Meta / WhatsApp Cloud API setup

This guide connects the bot to WhatsApp. Meta changes its dashboards often, so menu labels may differ slightly from what is written here; the concepts and the API calls stay the same.

> **The golden rule:** the **app**, the **WhatsApp Business Account (WABA)** and the **verified business** must all belong to the **same business portfolio**. If the app lives under an unverified portfolio while a different one is verified, Meta locks sending and every message fails with error `131031 Business Account locked`.

## 1. Business portfolio and verification

1. Open [Meta Business Settings](https://business.facebook.com/settings) and pick (or create) the business portfolio you will use. Use the portfolio picker at the top left.
2. Under **Business info**, fill in the **legal name, country and website**. Missing fields are reported by the API (error `131000`) and block sending.
3. Under **Security Center**, start **business verification** and submit your documents. Wait for the status to read *Verified*.
4. Note the portfolio's **name and ID**. Everything below must be created under it.

Verification is needed to message people outside your test list and to use your own number.

## 2. Create the app

1. Go to [developers.facebook.com](https://developers.facebook.com), **My Apps, Create App**.
2. Choose the use case that adds **WhatsApp** (for example *Connect with customers through WhatsApp*), and select **the business portfolio from step 1**.
3. This automatically creates a **test WhatsApp Business Account** and a **test sender number**. You can switch to your own number later (step 7).

Collect these IDs, you will need them:

| Value | Where | Used as |
|---|---|---|
| Phone number ID | WhatsApp, API Setup | `WA_PHONE_NUMBER_ID` |
| WhatsApp Business Account ID | API Setup page, or the `granular_scopes` of `debug_token` | the `subscribed_apps` call in step 5 |
| App ID | App settings | (reference) |

## 3. Payment method and allowed recipients

- **Payment method (required even for the test account).** In [WhatsApp Manager](https://business.facebook.com/wa/manage), select the account, then **Account tools, Payment methods**, and add a card. Without one, the account health shows error `141006` and sending is blocked. Replies to messages that users send first are free.
- **Allowed recipients (test number only).** On **WhatsApp, API Setup**, open the **To** list, choose **Manage phone number list**, add your own number and verify the one-time code. A test number can message at most 5 recipients.

### Check account health (read-only)

```bash
curl -s "https://graph.facebook.com/v21.0/<WABA_ID>?fields=business_verification_status,health_status" \
  -H "Authorization: Bearer $WA_ACCESS_TOKEN"
```

You want `business_verification_status: verified` and `can_send_message: AVAILABLE` for the `WABA`, `BUSINESS` and `APP` entities. A `BLOCKED` entity lists the exact reason.

## 4. Access token

- The token on the API Setup page is **temporary (about an hour)**. It is fine for a first test and fails later with `190 / Session has expired`.
- For anything real, create a **system-user token**:
  1. Business Settings, **Users, System users, Add** (role: Admin).
  2. **Add assets**: give it your app (full control) and your WhatsApp account.
  3. **Generate token**: choose your app, pick the longest expiry offered, and tick `whatsapp_business_management` and `whatsapp_business_messaging`.
  4. Check when it expires: `curl -s "https://graph.facebook.com/v21.0/debug_token?input_token=$T&access_token=$T"` and read `expires_at`. Tokens can expire after about 60 days, so set a reminder to rotate it.
- Put the token in `WA_ACCESS_TOKEN` and **restart the app** (it is read at startup).

### App secret (webhook signature)

Meta signs every webhook request with your **app secret**, and the bot rejects any request whose signature does not match. Copy the secret from **App settings, Basic, App secret** (click *Show*) into `WA_APP_SECRET`. It must be the secret of the **same app** that is subscribed to your WhatsApp account. Keep it private; if it leaks, reset it there and update the variable.

## 5. Webhook

Your app must already be running and reachable over https (see [local development](local-development.md) or [Railway](deploy-railway.md)).

1. In the app dashboard, **WhatsApp, Configuration** (or **Use cases, Customize, Configuration**), click **Edit** under *Webhook*.
2. **Callback URL:** `https://<your-domain>/webhook`. Exactly this: no trailing slash, no stray comma.
3. **Verify token:** the same string as `WA_VERIFY_TOKEN`.
4. **Verify and save.**
5. Under **Webhook fields, Manage**, subscribe to **messages**.
6. **Subscribe the app to the WhatsApp account.** This hidden step is why some setups never receive events:

   ```bash
   curl -X POST "https://graph.facebook.com/v21.0/<WABA_ID>/subscribed_apps" -H "Authorization: Bearer $WA_ACCESS_TOKEN"
   curl        "https://graph.facebook.com/v21.0/<WABA_ID>/subscribed_apps" -H "Authorization: Bearer $WA_ACCESS_TOKEN"
   ```

   The second call must list **your** app. If it only shows Meta's own "Webhook Events" app, real events do not reach you.

> The dashboard's **Test** button sends a dummy event even when step 6 is missing, so a successful test proves nothing about real delivery.

## 6. Send a test message

```bash
curl -X POST "https://graph.facebook.com/v21.0/<PHONE_NUMBER_ID>/messages" \
  -H "Authorization: Bearer $WA_ACCESS_TOKEN" -H "Content-Type: application/json" \
  -d '{"messaging_product":"whatsapp","to":"<your number, digits only>","type":"template","template":{"name":"hello_world","language":{"code":"en_US"}}}'
```

`"message_status":"accepted"` only means Meta took it. The real result arrives later as a `statuses` event on your webhook: `sent`, `delivered`, or `failed` with an error code. Then message the bot from your phone and say `hi`.

## 7. Use your own number

Updating a phone number under *Business Settings* only changes contact details; it does **not** make it a WhatsApp sender.

1. Pick a number that can receive an SMS or voice call and is **not registered in a normal WhatsApp app** (delete that WhatsApp account first if it is).
2. **Use a different number from `ADMIN_PHONE`.** You cannot message yourself: the number you chat from and the bot's number must differ.
3. In the app dashboard, **WhatsApp, API Setup, Add phone number** (or WhatsApp Manager, Phone numbers). Enter a display name and verify the number with the code Meta sends. With a verified business this is usually smooth.
4. Set `WA_PHONE_NUMBER_ID` to the new number's ID and restart. If the number sits under a **different WABA**, repeat steps 3 (payment method), 4 (assign it to the system user) and 5.6 (`subscribed_apps`) for that account.
5. Optional: set `BOT_PHONE` (digits only) so `/invite` can return a tap-to-chat link.

> **Future option:** Meta's *coexistence* feature lets a WhatsApp **Business app** number also be connected to the Cloud API. It is not supported by this project yet; see the [roadmap](roadmap.md#whatsapp-business-app-coexistence).

A real number has no 5-recipient limit. Replies within 24 hours of a user's message are free; messages the bot starts itself need approved templates (the bot never does this).

## Meta error codes you may meet

| Code | Meaning | Fix |
|---|---|---|
| `190` / subcode `463` | Access token expired | Create a new token (step 4), update `WA_ACCESS_TOKEN`, restart |
| `131031` | Business Account locked | Check health (step 3): payment method `141006`, verification `141010`, business info `131000`, or app under the wrong portfolio |
| `131030` | Recipient not in allowed list | Add the number in API Setup (step 3) |
| `131047` | Re-engagement message: more than 24 hours since the person last wrote to the bot | Expected for messages the bot sends first (for example a late waitlist approval). Nothing to fix: the person is recognised when they next message |
| No inbound or status events at all | App not subscribed to the WABA | Step 5.6 |
| Webhook verification fails | Wrong URL, wrong verify token, or the server is not running | Re-check the URL (no trailing `/`) and token |
