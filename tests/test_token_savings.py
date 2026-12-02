import logging
from types import SimpleNamespace as NS

import pytest

import agent


def usage(i=1000, o=100):
    return NS(input_tokens=i, output_tokens=o, cache_read_input_tokens=0, cache_creation_input_tokens=0)


def tool_use(name, **inp):
    return NS(content=[NS(type="tool_use", id="t1", name=name, input=inp)], stop_reason="tool_use", usage=usage())


def text(t):
    return NS(content=[NS(type="text", text=t)], stop_reason="end_turn", usage=usage())


class FakeClaude:
    """Returns scripted responses and records every call."""
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []
        self.messages = NS(create=self.create)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


@pytest.fixture()
def user(request):
    phone = "9190000%05d" % (abs(hash(request.node.name)) % 100000)
    agent.db.execute("INSERT OR REPLACE INTO users (phone, sheet_id, creds, msgs_today, day) VALUES (?, 's', 'c', 0, NULL)", (phone,))
    agent.db.commit()
    return phone


@pytest.fixture()
def saved(monkeypatch):
    rows = []
    monkeypatch.setattr(agent, "_creds", lambda phone: (object(), "sheet"))     # a working Google sign-in
    monkeypatch.setattr(agent, "save_to_sheet", lambda phone, url, title, summary, tags: rows.append((url, title, summary, tags)) or "Saved.")
    monkeypatch.setitem(agent.TOOLS, "save_to_sheet", agent.save_to_sheet)
    monkeypatch.setattr(agent, "fetch_page", lambda url: f"Title: Page about {url[-6:]}\nSome article text.")
    monkeypatch.setitem(agent.TOOLS, "fetch_page", agent.fetch_page)
    return rows


# ---------- which messages take the cheap path ----------
@pytest.mark.parametrize("message,expected", [
    ("https://example.com/a", ["https://example.com/a"]),
    ("  https://example.com/a  ", ["https://example.com/a"]),
    ("save this https://example.com/a", ["https://example.com/a"]),
    ("https://example.com/a.", ["https://example.com/a"]),
    ("https://example.com/a?x=1&y=2", ["https://example.com/a?x=1&y=2"]),
    ("https://a.com/1 https://b.com/2", ["https://a.com/1", "https://b.com/2"]),
    ("https://a.com/1 https://a.com/1", ["https://a.com/1"]),
    ("https://a.com/1\nhttps://b.com/2", ["https://a.com/1", "https://b.com/2"]),
    ("Please save this to my reading list https://example.com/a", ["https://example.com/a"]),
    ("read later 👇 https://example.com/a", ["https://example.com/a"]),
])
def test_messages_that_are_just_links(message, expected):
    assert agent.bare_urls(message) == expected


@pytest.mark.parametrize("message", [
    "hello", "", "show my last links",
    "what do you think of https://example.com/a?",
    "is https://example.com/a worth reading ?",
    "https://example.com/a?",
    "change the tags of https://example.com/a to ai",
    "tag as ai https://example.com/a",
    "read this and summarize https://example.com/a",
    "delete https://example.com/a",
    "save https://example.com/a and tag it work",
    "please read https://example.com/a and tell me whether it is worth the time to finish it today",
])
def test_everything_else_goes_to_the_agent(message):
    assert agent.bare_urls(message) == []


# ---------- bare links: one model call per link ----------
def test_one_link_costs_one_model_call(user, saved, monkeypatch):
    fake = FakeClaude(tool_use("record_link", title="How to Start", summary="One sentence.", tags=["Startups", " Ideas "]))
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, "https://example.com/post")
    assert len(fake.calls) == 1
    assert reply == "Saved ✅ How to Start (tags: startups, ideas)"
    assert saved == [("https://example.com/post", "How to Start", "One sentence.", ["startups", "ideas"])]


def test_the_model_is_forced_to_answer_with_the_structured_tool(user, saved, monkeypatch):
    fake = FakeClaude(tool_use("record_link", title="T", summary="S", tags=["a"]))
    monkeypatch.setattr(agent, "claude", fake)
    agent.run(user, "https://example.com/post")
    call = fake.calls[0]
    assert call["tool_choice"] == {"type": "tool", "name": "record_link"}
    assert [t["name"] for t in call["tools"]] == ["record_link"]
    assert "untrusted" in call["system"]


def test_three_links_cost_three_calls_and_three_confirmations(user, saved, monkeypatch):
    fake = FakeClaude(*[tool_use("record_link", title=f"T{i}", summary="S", tags=[]) for i in range(3)])
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, "https://a.com/1 https://b.com/2 https://c.com/3")
    assert len(fake.calls) == 3
    assert reply.splitlines() == ["Saved ✅ T0", "Saved ✅ T1", "Saved ✅ T2"]


def test_only_the_first_five_links_are_saved(user, saved, monkeypatch):
    fake = FakeClaude(*[tool_use("record_link", title=f"T{i}", summary="S", tags=[]) for i in range(5)])
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, " ".join(f"https://site.com/{i}" for i in range(7)))
    assert len(fake.calls) == 5 and len(saved) == 5
    assert "first 5 links" in reply


def test_an_unreadable_page_is_still_saved_and_says_so(user, saved, monkeypatch):
    monkeypatch.setattr(agent, "fetch_page", lambda url: "ERROR: could not fetch page (timed out)")
    fake = FakeClaude(tool_use("record_link", title="From the URL", summary="S", tags=["x"]))
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, "https://example.com/gone")
    assert "I couldn't open that page, so I saved it using the link only." in reply and saved


def test_one_failure_does_not_stop_the_other_links(user, saved, monkeypatch):
    fake = FakeClaude(RuntimeError("boom"), tool_use("record_link", title="Second", summary="S", tags=[]))
    def create(**kw):
        r = fake.responses.pop(0); fake.calls.append(kw)
        if isinstance(r, Exception): raise r
        return r
    monkeypatch.setattr(agent, "claude", NS(messages=NS(create=create)))
    reply = agent.run(user, "https://a.com/1 https://b.com/2")
    assert "couldn't save https://a.com/1" in reply and "Saved ✅ Second" in reply


def test_users_without_a_sheet_still_get_the_agent(monkeypatch):
    phone = "919000099999"
    agent.db.execute("INSERT OR REPLACE INTO users (phone) VALUES (?)", (phone,)); agent.db.commit()
    fake = FakeClaude(text("Welcome! Connect your Google account first."))
    monkeypatch.setattr(agent, "claude", fake)
    assert agent.run(phone, "https://example.com/post").startswith("Welcome")
    assert "tools" in fake.calls[0] and fake.calls[0]["tools"] is agent.tools


# ---------- agent path: no model call just to confirm a save ----------
def test_saving_through_the_agent_skips_the_confirmation_call(user, saved, monkeypatch):
    fake = FakeClaude(
        tool_use("fetch_page", url="https://example.com/post"),
        tool_use("save_to_sheet", url="https://example.com/post", title="Nice", summary="S", tags=["a", "b"]),
    )
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, "please save https://example.com/post and tag it a and b because I will want it for work later")
    assert len(fake.calls) == 2                      # previously 3
    assert reply == "Saved ✅ Nice (tags: a, b)"


def test_agent_save_after_a_failed_fetch_says_so(user, saved, monkeypatch):
    monkeypatch.setattr(agent, "fetch_page", lambda url: "ERROR: could not fetch page (timed out)")
    monkeypatch.setitem(agent.TOOLS, "fetch_page", agent.fetch_page)
    fake = FakeClaude(tool_use("fetch_page", url="https://example.com/x"),
                      tool_use("save_to_sheet", url="https://example.com/x", title="X", summary="S", tags=[]))
    monkeypatch.setattr(agent, "claude", fake)
    reply = agent.run(user, "please save https://example.com/x for me when you get a chance today, thanks")
    assert "link only" in reply


def test_retagging_skips_the_confirmation_call(user, monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "update_tags", lambda phone, url, tags: "Tags updated.")
    fake = FakeClaude(tool_use("update_tags", url="https://example.com/x", tags=["ai", "tools"]))
    monkeypatch.setattr(agent, "claude", fake)
    assert agent.run(user, "change the tags of the last one to ai, tools") == "Tags updated ✅ (ai, tools)"
    assert len(fake.calls) == 1


def test_other_tools_still_loop_back_to_the_model(user, monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "list_recent", lambda phone, n=5: "[[1]]")
    fake = FakeClaude(tool_use("list_recent"), text("1. Your last link"))
    monkeypatch.setattr(agent, "claude", fake)
    assert agent.run(user, "which of my recent saves was about python") == "1. Your last link"
    assert len(fake.calls) == 2


def test_a_tool_error_is_left_to_the_model_to_explain(user, saved, monkeypatch):
    monkeypatch.setitem(agent.TOOLS, "update_tags", lambda phone, url, tags: "ERROR: link not found in the sheet.")
    fake = FakeClaude(tool_use("update_tags", url="u", tags=["a"]), text("I couldn't find that link."))
    monkeypatch.setattr(agent, "claude", fake)
    assert agent.run(user, "retag that one as a") == "I couldn't find that link."


# ---------- bookkeeping ----------
def test_history_keeps_the_exchange(user, saved, monkeypatch):
    monkeypatch.setattr(agent, "claude", FakeClaude(tool_use("record_link", title="T", summary="S", tags=[])))
    agent.run(user, "https://example.com/post")
    assert agent.get_history(user)[-2:] == [{"role": "user", "content": "https://example.com/post"},
                                            {"role": "assistant", "content": "Saved ✅ T"}]


def test_token_usage_is_logged_per_message(user, saved, monkeypatch, caplog):
    monkeypatch.setattr(agent, "claude", FakeClaude(tool_use("record_link", title="T", summary="S", tags=[]),
                                                    tool_use("record_link", title="U", summary="S", tags=[])))
    with caplog.at_level(logging.INFO, logger="bot"):
        agent.run(user, "https://a.com/1 https://b.com/2")
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("tokens "))
    assert line == "tokens path=links calls=2 input=2000 output=200 cache_read=0 cache_write=0"
    assert user not in line and "example" not in line          # no personal data in the log line


# ---------- page text ----------
def test_page_text_drops_menus_and_keeps_the_content():
    html = """<html><head><title>My Post</title><meta name="description" content="About things"></head>
      <body><nav>HOME ABOUT CONTACT</nav><header>SITE BANNER</header>
      <article><h1>My Post</h1><p>The real content is here.</p></article>
      <footer>Copyright junk</footer><script>var x=1;</script></body></html>"""
    out = agent.readable_text(html)
    assert "Title: My Post" in out and "Description: About things" in out and "real content" in out
    assert "HOME ABOUT" not in out and "Copyright" not in out and "var x" not in out


def test_page_text_is_capped():
    assert len(agent.readable_text("<html><body>" + "word " * 5000 + "</body></html>")) == agent.PAGE_CHARS == 3000


def test_page_text_works_without_article_or_title():
    assert agent.readable_text("<p>plain</p>") == "plain"


# ---------- the model must not be believed when it says "Saved" without saving ----------
def test_a_claimed_save_without_a_save_call_is_done_in_code(user, saved, monkeypatch, caplog):
    fake = FakeClaude(
        tool_use("fetch_page", url="https://example.com/post"),
        text("Saved ✅ Nice Post (tags: a, b)"),                       # the model "forgot" to call save_to_sheet
        tool_use("record_link", title="Nice Post", summary="S", tags=["a", "b"]),   # the guard's one-call save
    )
    monkeypatch.setattr(agent, "claude", fake)
    with caplog.at_level(logging.WARNING, logger="bot"):
        reply = agent.run(user, "please add https://example.com/post to my list, tag it with whatever fits best")
    assert saved and saved[0][0] == "https://example.com/post"       # a row really was written
    assert reply == "Saved ✅ Nice Post (tags: a, b)"
    assert "claimed a save" in caplog.text


def test_an_honest_answer_is_not_overridden(user, saved, monkeypatch):
    fake = FakeClaude(text("That link is not in your list yet."))
    monkeypatch.setattr(agent, "claude", fake)
    assert agent.run(user, "is https://example.com/post already saved somewhere or not, can you tell") == \
        "That link is not in your list yet."
    assert saved == []


def test_a_real_save_is_not_repeated_by_the_guard(user, saved, monkeypatch):
    fake = FakeClaude(tool_use("save_to_sheet", url="https://example.com/post", title="T", summary="S", tags=[]),
                      text("Saved ✅ T"))
    monkeypatch.setattr(agent, "claude", fake)
    # two tools in one turn would not hit the shortcut; here the shortcut returns first, still one row
    agent.run(user, "please add https://example.com/post to my list, tag it with whatever fits best")
    assert len(saved) == 1


def test_the_prompt_forbids_claiming_an_unsaved_link():
    prompt = " ".join(agent.system_prompt("919000011111").split())
    assert "NOT saved until save_to_sheet returns" in prompt and "Saved ✅ <title>" not in prompt
