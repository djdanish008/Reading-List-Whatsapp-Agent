# Token usage and cost

This page explains where the bot's tokens go, what was done to reduce them, how to measure them, and why **prompt caching is not enabled**. Numbers marked *estimate* come from character counts (about 3 to 3.6 characters per token), not from Anthropic's token counter, and should be replaced with measured values from your own logs.

## Where the tokens go

Every model call sends: the tool definitions, the system prompt, the stored history (last 6 messages, **final replies only**; page text and tool calls are never stored), and the new message. So **context does not grow with every saved link**; a long-lived chat costs about the same as a new one. Within a single turn it does grow, because each follow-up call re-sends what the previous calls produced.

Before the optimisations, saving one link through the agent loop looked like this (estimates):

| Call | Sends | Input tokens |
|---|---|---|
| 1 | tools + system + history + the link | ~1,400 |
| 2 | everything above + the fetched page (~2,200) | ~3,700 |
| 3 | everything above + the save result, only to write "Saved" | ~3,900 |

About 9,000 input and 220 output tokens, or roughly **1 cent per link** on Claude Haiku 4.5 ($1 / $5 per million input / output tokens at the time of writing; check current pricing). The page text was paid for three times, and the third call existed only to produce a confirmation sentence.

## What changed

| Change | Effect |
|---|---|
| **A bare link takes a one-call path.** A message that is only links (plus filler words like "save this") skips the agent loop. Code fetches the page, the model is called **once** with a forced `record_link` tool call (title, summary, tags), code saves the row and writes the confirmation | One model call per link instead of three (estimate: about 3x cheaper). Also safer: the model can only return three fields, and the page text is marked as untrusted |
| **No model call just to confirm.** In the agent loop, when the only tools called were `save_to_sheet` / `update_tags` and they succeeded, the confirmation is built in code | Removes the last call of every save or retag through the agent |
| **Smaller page text.** `fetch_page` sends the title, meta description and the main content (`<article>` or `<main>`, menus, scripts and footers removed), capped at 3,000 characters (`PAGE_CHARS` in `agent.py`), down from 8,000 raw characters | Measured on real pages: 40 to 75% fewer characters, and the useful text comes first |
| **Usage logging.** Each user message logs one line (below) | You can measure cost from real traffic |

**What goes to the agent instead.** Questions ("is this worth reading?"), tag requests, deletions, anything with words other than a small filler list, and users who have not connected a sheet. That is deliberate: when in doubt, the more capable (and more expensive) path runs.

## Measured results

Measured on 2026-11-28 with the real API (`claude-haiku-4-5`; only the Google Sheets write was stubbed), using real web pages. Costs use $1 / $5 per million input / output tokens.

| Scenario | Model calls | Input tokens | Output tokens | Cost | Really saved |
|---|---:|---:|---:|---:|---|
| **Bare link, new fast path** (8 different pages) | 1 | 817 to 1,908 (avg ~1,400) | 86 to 122 | **~$0.0019** | **8 of 8** |
| Old agent loop, one link (before the changes) | 2 | 4,567 | 93 | ~$0.0050 | **no** (see below) |
| Save with requested tags, new agent path (8 phrasings) | 2 | 2,700 to 3,800 | 200 to 240 | ~$0.0044 | **8 of 8**, requested tags respected |

So a bare link now costs roughly **60% less** than the old loop did when it skipped the save, and the old loop would have been about 3 calls (~$0.007 to $0.010, an earlier estimate) whenever it did save. Messages that are not saves ("show my last links", questions about a link, greetings) still go to the agent, and none of them added a row.

### Reliability finding: the old loop could claim a save that never happened

While measuring, the old agent loop (with the system prompt in use since the wording update) answered **"Saved ✅ ..." without ever calling `save_to_sheet`**. Over 8 links it claimed a save 8 times and actually saved 7 times. The system prompt had an example confirmation ("Saved ✅ <title> (tags: a, b)") that the model sometimes imitated instead of calling the tool. Three fixes are in place:

1. **Bare links no longer depend on the model deciding to save.** Code performs the save after a forced structured answer.
2. **The prompt no longer contains an example confirmation** and says a link is not saved until `save_to_sheet` returns "Saved."; confirmations are written by code.
3. **A guard in the agent path:** if the reply starts with "Saved" or a check mark, links were in the message, and no save was made, the bot saves them in code and reports what really happened (logged as `model claimed a save without calling save_to_sheet`).

Lesson: never let a model's text be the only evidence that an action happened.

## Reading the usage log

```
tokens path=links calls=2 input=2000 output=200 cache_read=0 cache_write=0
```

| Field | Meaning |
|---|---|
| `path` | `show` ("show my last links", answered from the sheet in code, 0 model calls), `links` (one-call path), `agent` (full loop), `agent-shortcut` (loop that ended with a code-built confirmation), `agent-guard` (the model claimed a save without making one, so code saved it), `reconnect` (the user's Google sign-in is dead, so no model call was made) |
| `calls` | Number of model calls this message needed |
| `input` / `output` | Tokens summed over those calls (`input` is the uncached remainder) |
| `cache_read` / `cache_write` | Tokens read from or written to the prompt cache (always 0 today, see below) |

Cost per message = `input * input_price + output * output_price` (plus cache terms if caching is ever enabled). The line has no phone number or message content. Add the `input + output` per message over a day to estimate your bill, and compare `path=links` with `path=agent` to see what the fast path saves.

## Why prompt caching is not enabled

Prompt caching reuses an identical **prefix** of the request (tools, then system prompt, then messages) at about a tenth of the input price, with a 25% surcharge to write it (5-minute lifetime). It only works if the prefix is long enough:

| Model | Minimum cacheable prefix |
|---|---|
| Claude Opus 5, Fable 5 | 512 tokens |
| Sonnet 5, Sonnet 4.6 / 4.5, Opus 4.8 | 1,024 tokens |
| Haiku 4.5 (this bot's default) | **4,096 tokens** |

For this bot it does not pay off:

1. **Too short.** On Haiku 4.5 the biggest prompt was about 3,900 tokens before the optimisations (now smaller), and the part shared between requests, tools plus system prompt, is only about 800 to 1,200. Nothing reaches 4,096, so a cache marker would cost the write premium and never be read.
2. **A bigger model does not fix it.** Sonnet caches from 1,024 tokens but costs about three times as much per token, so a cached Sonnet call is still more expensive than an uncached Haiku call.
3. **Traffic is thin.** An invite-only bot rarely sends two requests within the 5-minute lifetime, so cross-message hits would be rare.
4. **The per-user line breaks sharing.** The system prompt contains the user's phone number and sheet status near its beginning (character ~290 of ~1,475), so no two users share a system prefix. Only the tool definitions, which come first, are identical for everyone.

### When to revisit

Reconsider caching if any of these become true: the stable prefix (tools + system prompt) grows past the model's minimum (for example with few-shot examples or more tools), you move to a model with a low minimum and cost still favours it, or traffic becomes dense enough that requests arrive minutes apart.

If you do, the design is: keep tools and the main system text **identical for everyone** and put a `cache_control` breakpoint on the last stable block; move the user-specific line (phone number, sheet status) **after** the breakpoint, for example as the first user message; never put timestamps or IDs before the breakpoint; keep the tool list in a fixed order; and verify with `cache_read_input_tokens` in the usage log. Two requests are enough to break even with the 5-minute lifetime.

## Further options (not done)

- Shorten the system prompt and tool descriptions (small gain: they are about 800 tokens).
- Skip the page fetch for URLs whose title is obvious, or cache summaries of popular URLs across users (needs a privacy decision: a shared cache of what people saved).
- Use the Message Batches API for non-interactive work (50% cheaper, asynchronous; not suitable for chat replies).
- Lower `max_tokens` for the agent loop (currently 1,024); it only limits the worst case.
