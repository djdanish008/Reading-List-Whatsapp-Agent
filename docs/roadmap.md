# Roadmap and future scope

This page records ideas that are **not implemented** but are worth keeping in view. Nothing here is a promise; it exists so contributors can see what has been considered and why.

## WhatsApp Business app coexistence

> **Status: not implemented, not scheduled.** Documented here as a possible way to lower the setup barrier. Details come from Meta's documentation (linked at the bottom) and may have changed; verify before building on them.

### What it is

Normally a phone number registered with the WhatsApp Cloud API cannot also be used in the WhatsApp app on a phone. **Coexistence** is a Meta feature that lifts this for the **WhatsApp Business app**: the same number can be used in the Business app (for one-to-one chats by a person) **and** connected to the Cloud API (for an application like this bot) at the same time. Messages are kept in sync, so a bot reply shows up in the person's phone chat and a manual reply from the phone shows up on the API side.

The number is onboarded through Meta's **Embedded Signup** flow, which converts the existing WhatsApp Business account into a Cloud-API-compatible one without losing the chat history.

### Why it could matter for this project

| Today | With coexistence |
|---|---|
| The bot needs a **dedicated number** that is not in any WhatsApp app | A small business could use the **number it already uses** in the Business app |
| The operator cannot read or answer the bot's chats from a phone | The operator sees the conversations in the Business app and can step in by hand |
| Moving an existing number to the API usually means leaving the app | The number keeps working in the app |

It would **not** make an ordinary personal WhatsApp number usable as the bot. Only WhatsApp Business app numbers qualify. (Unofficial "linked device" bots can use personal numbers, but they break WhatsApp's terms and give the bot access to every chat on the account; this project deliberately does not do that.)

### Requirements and limits (per Meta's docs at the time of writing)

- The number must be on the **WhatsApp Business app** (a minimum app version applies).
- It is documented as an onboarding option for **Solution Partners and Tech Providers** that use **Embedded Signup**. **Open question:** whether a single self-hosting developer can use it without becoming a Tech Provider. This is the main thing to find out before any work starts.
- Throughput for a number in coexistence is fixed (20 messages per second), which is far more than this bot needs.
- Up to about 6 months of one-to-one chat history can be synced. Group chats, disappearing messages, view-once messages, live location and broadcast lists are not supported.
- A number that is in use with both the app and the API cannot be deregistered through the API.
- Meta's developer forum has reports of portfolio-level restrictions on coexistence; check the current rules.

### What would have to change in the bot

None of this exists yet. A rough list, to be validated against Meta's current docs:

1. **Onboarding.** Embedded Signup needs a client-side flow and the Tech Provider setup. That implies either a hosted, multi-tenant service (a different product from today's single-tenant, self-hosted bot) or documentation for operators who already have that access.
2. **New webhook events.** Coexistence adds events that today's webhook does not use: echoes of messages that a person sent from the Business app, history synchronisation, and contact/app-state sync. `main.py` currently reads only the `messages` field and would ignore them, which is safe, but the new events need to be tested rather than assumed harmless.
3. **Human takeover.** If the operator replies by hand, should the bot stay silent for that conversation for a while? That needs a rule (for example a time window or a command) and state in the database.
4. **Privacy.** History sync would deliver up to six months of past one-to-one chats to the bot's server. The bot must either discard them without storing anything, or the privacy policy, `SECURITY.md` and the Google branding pages must be updated first. Do not store synced history by default.
5. **Admin and bot numbers.** The rule "`ADMIN_PHONE` must differ from the bot's number" still applies, because you cannot message yourself. A coexistence number would be the bot's number, and the admin would still need another phone.
6. **Docs and tests.** A new setup guide, an update to [docs/setup-meta-whatsapp.md](setup-meta-whatsapp.md), and tests that replay the new webhook payloads.

### Decision checklist

Start work only if all of these are true:

- [ ] Meta's current docs confirm a path for a self-hosting developer, or the project decides to target Tech Providers.
- [ ] There is demand: people actually want to reuse an existing Business app number.
- [ ] The privacy implications of history sync are handled (discard or disclose).
- [ ] A maintainer can test with a real Business app number.

### How to help

- Find out, and document, whether coexistence is available without being a Tech Provider, and what the exact onboarding steps are for a single operator.
- Capture sample coexistence webhook payloads (with all personal data removed) so tests can replay them.
- Open an issue before writing code; see [CONTRIBUTING.md](../CONTRIBUTING.md).

### Sources

- [Onboard WhatsApp Business app users](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/onboarding-business-app-users/)
- [Embedded Signup overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/overview)
- [Reconnect offboarded coexistence clients](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/reconnect-offboarded-coexistence-clients/)

## Other ideas

Smaller improvements are tracked as known limitations in the [README](../README.md#known-limitations) and [SECURITY.md](../SECURITY.md#known-limitations): configurable daily limit, country code and Graph API version; a persistent duplicate-message filter and a webhook rate limit; and a key-rotation tool for `FERNET_KEY`.
