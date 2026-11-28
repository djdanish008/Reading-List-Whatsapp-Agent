import logging
from types import SimpleNamespace as NS

import pytest

import agent

HEADER = ["Date", "Link", "Title", "Summary", "Tags"]


def row(i):
    return ["2026-11-28", f"https://site.com/{i}", f"Title {i}", f"Summary {i}.", "a, b"]


class FakeSheet:
    row_count = 1000

    def __init__(self, rows):
        self.rows = rows

    def get_all_values(self):
        return [HEADER] + self.rows


@pytest.fixture()
def user(request):
    phone = "9191000%05d" % (abs(hash(request.node.name)) % 100000)
    agent.db.execute("INSERT OR REPLACE INTO users (phone, sheet_id, creds, msgs_today, day) VALUES (?, 's', 'c', 0, NULL)", (phone,))
    agent.db.commit()
    return phone


@pytest.fixture()
def sheet(monkeypatch):
    def use(rows):
        monkeypatch.setattr(agent, "_ws", lambda phone: FakeSheet(rows))
    return use


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    def boom(**kw):
        raise AssertionError("the model must not be called for this request")
    monkeypatch.setattr(agent, "claude", NS(messages=NS(create=boom)))


@pytest.mark.parametrize("message", [
    "show my last links", "Show my last links", "show my last link", "show me my last links", "show last links",
    "show my recent links", "list my latest links", "give me my last 3 links", "show last 3 links", "my last link",
    "last links", "recent links", "show my links", "show links", "please show my last links", "show my last links.",
    "  show my last links  ", "see the last 2 links", "show my saved links",
])
def test_these_requests_are_recognised(message):
    assert agent.SHOW_RE.fullmatch(message.strip())


@pytest.mark.parametrize("message", [
    "hello", "link", "links", "show", "show my links about python", "what are my last links", "save https://a.com/1",
    "show my last links and delete them", "change the tags of my last link", "show me a link", "last", "my notes",
    "show my last links https://a.com/1",
])
def test_these_are_left_to_the_agent(message):
    assert not agent.SHOW_RE.fullmatch(message.strip())


def test_plural_lists_newest_first_with_urls(user, sheet):
    sheet([row(1), row(2), row(3)])
    assert agent.run(user, "show my last links") == (
        "Your last 3 links:\n1. Title 3\n   https://site.com/3\n2. Title 2\n   https://site.com/2\n3. Title 1\n   https://site.com/1")


def test_default_is_five(user, sheet):
    sheet([row(i) for i in range(1, 10)])
    reply = agent.run(user, "show my last links")
    assert reply.splitlines()[0] == "Your last 5 links:" and "https://site.com/9" in reply and "https://site.com/4" not in reply


def test_a_number_is_respected_and_capped_at_ten(user, sheet):
    sheet([row(i) for i in range(1, 30)])
    assert agent.run(user, "give me my last 2 links").splitlines()[0] == "Your last 2 links:"
    assert agent.run(user, "show last 99 links").splitlines()[0] == "Your last 10 links:"


def test_singular_shows_title_url_and_summary(user, sheet):
    sheet([row(1), row(2)])
    assert agent.run(user, "show my last link") == "Your last link:\nTitle 2\nhttps://site.com/2\nSummary 2."


def test_a_single_result_uses_the_one_link_layout_even_if_plural_was_asked(user, sheet):
    sheet([row(1)])
    assert agent.run(user, "show my last links") == "Your last link:\nTitle 1\nhttps://site.com/1\nSummary 1."


def test_fewer_links_than_asked(user, sheet):
    sheet([row(1), row(2)])
    assert agent.run(user, "show my last 5 links").splitlines()[0] == "Your last 2 links:"


def test_an_empty_sheet_says_so(user, sheet):
    sheet([])
    assert "haven't saved any links yet" in agent.run(user, "show my last links")


def test_rows_missing_a_title_or_a_summary_still_show_the_url(user, sheet):
    sheet([["2026-11-28", "https://site.com/x"], ["", "", "", "", ""], ["d", "https://site.com/y", "", "", ""]])
    reply = agent.run(user, "show my last links")
    assert "1. https://site.com/y\n   https://site.com/y" in reply and "2. https://site.com/x" in reply
    assert agent.run(user, "show my last link") == "Your last link:\nhttps://site.com/y\nhttps://site.com/y"


def test_a_sheet_error_gets_a_friendly_message(user, monkeypatch, caplog):
    def broken(phone):
        raise RuntimeError("token revoked")
    monkeypatch.setattr(agent, "_ws", broken)
    with caplog.at_level(logging.ERROR, logger="bot"):
        reply = agent.run(user, "show my last links")
    assert "couldn't read your sheet" in reply and "stop" in reply and "token revoked" not in reply
    assert "could not read the sheet" in caplog.text


def test_users_without_a_sheet_are_not_handled_here(monkeypatch):
    phone = "919100099999"
    agent.db.execute("INSERT OR REPLACE INTO users (phone) VALUES (?)", (phone,)); agent.db.commit()
    assert agent.show_links(phone, "show my last links") is None


def test_it_costs_nothing_and_says_so_in_the_log(user, sheet, caplog):
    sheet([row(1)])
    with caplog.at_level(logging.INFO, logger="bot"):
        agent.run(user, "show my last links")
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("tokens "))
    assert line == "tokens path=show calls=0 input=0 output=0 cache_read=0 cache_write=0"
