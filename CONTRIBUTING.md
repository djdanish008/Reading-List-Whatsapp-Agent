# Contributing

Thanks for your interest! This project is deliberately small so that it stays easy to read, and contributions that keep it that way are the most welcome.

## Ways to help

- **Fix a documented limitation.** See the [limitations in the README](README.md#known-limitations) and [SECURITY.md](SECURITY.md#known-limitations). The most valuable are:
  - making the default country code and the Graph API version configurable
  - an optional default country code for bare numbers (today a bare 10-digit number means India)
  - a webhook rate limit and a persistent (not in-memory) duplicate-message filter
  - a key-rotation tool for `FERNET_KEY`
  - researching [WhatsApp Business app coexistence](docs/roadmap.md#whatsapp-business-app-coexistence) (is it available to a self-hosting developer?)
- **Add tests.** The `tests/` folder covers the webhook signature check and the SSRF protection. Missing, and a great first contribution: tests for `gate()` (invites, limits, help, greetings), the crypto helpers, `stop_handler`, and the OAuth callback (with Google and Meta mocked).
- **Improve the docs.** If a step in [docs/](docs/) was unclear or out of date, fix it. Meta and Google change their consoles often.
- **Report bugs** with the template in `.github/ISSUE_TEMPLATE`.
- **Add a tool or a channel.** See [Extending it](docs/architecture.md#extending-it).

For anything large, please open an issue first to discuss the approach.

## Development setup

See [docs/local-development.md](docs/local-development.md). In short:

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # fill in your own credentials
pytest                        # offline tests (webhook signature, SSRF protection)
python evals.py               # live sanity-check of fetch_page
```

You can work on `gate()` and the crypto helpers without WhatsApp or Google; see [Test without WhatsApp](docs/local-development.md#test-without-whatsapp).

## Guidelines

- **Never commit secrets** (`.env`, `client_secret.json`, `bot.db`, any key or token). If you do, rotate the secret; deleting the commit is not enough.
- **Keep it small and readable.** Prefer plain functions over new abstractions. Do not add a dependency unless it clearly earns its place.
- **Deterministic logic belongs in code, not in the prompt.** Access control, limits, commands and deletion go in `gate()` or helpers, never behind "the model will follow instructions".
- **Keep the privacy policy truthful.** If a change alters what data is stored, who it is sent to, or the OAuth scopes, update [SECURITY.md](SECURITY.md), [docs/](docs/) and (if you operate a public site) your own privacy policy in the same pull request. Do not add Google scopes beyond `drive.file` without a very good reason.
- **User-facing wording** should be short and say what happened and what to do next, like a friendly text message.
- **Python 3.9+ compatible.** Avoid syntax that needs a newer Python.
- **Comments** explain *why*, not *what*.

## Pull requests

1. Fork, create a branch, make a focused change.
2. Run `pytest` and `python evals.py`. Add tests for new behaviour, especially anything that touches access control, the webhook or what the page fetcher may reach.
3. Describe what changed and why, and how you tested it. Include screenshots or a transcript for changes to user-facing messages.
4. Update the docs if behaviour or configuration changed (for example a new environment variable belongs in `.env.example` and [docs/configuration.md](docs/configuration.md)).

## Code of conduct

Be kind and constructive. Harassment and personal attacks are not welcome. Maintainers may remove comments or contributions that cross the line.

## Security issues

Do not file public issues for vulnerabilities. See [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
