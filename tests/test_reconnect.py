import json
import logging
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient
from google.auth.exceptions import RefreshError

import agent
import auth_server
from crypto import encrypt
from test_invites import new_phone

EXPIRED = {"token": "old", "refresh_token": "rt", "client_id": "cid", "client_secret": "cs",
           "scopes": ["https://www.googleapis.com/auth/drive.file"], "expiry": "2000-01-01T00:00:00Z"}   # long expired
VALID = dict(EXPIRED, expiry="2099-01-01T00:00:00Z")
INVALID_GRANT = ("invalid_grant: Token has been expired or revoked.",
                 {"error": "invalid_grant", "error_description": "Token has been expired or revoked."})


def make_user(creds=EXPIRED, sheet="sheet-abc"):
    phone = new_phone()
    agent.db.execute("INSERT INTO users (phone, sheet_id, creds) VALUES (?, ?, ?)",
                     (phone, sheet, encrypt(json.dumps(creds)) if creds else None))
    agent.db.commit()
    return phone


def stored(phone):
    return agent.db.execute("SELECT sheet_id, creds FROM users WHERE phone=?", (phone,)).fetchone()


@pytest.fixture()
def google(monkeypatch):
    """Google's token endpoint: set .error to make the refresh fail."""
    state = NS(error=None, calls=0)

    def refresh(self, request):
        state.calls += 1
        if state.error:
            raise state.error
        self.token = "fresh"
        import datetime
        self.expiry = datetime.datetime(2099, 1, 1)
    monkeypatch.setattr("google.oauth2.credentials.Credentials.refresh", refresh)
    return state


@pytest.fixture()
def no_model(monkeypatch):
    calls = []
    def boom(**kw):
        calls.append(kw); raise AssertionError("no model call should be made")
    monkeypatch.setattr(agent, "claude", NS(messages=NS(create=boom)))
    monkeypatch.setattr(agent, "fetch_page", lambda url: calls.append("fetched") or "page")
    return calls


# ---------- recognising a dead sign-in ----------
def test_a_revoked_or_expired_grant_means_reconnect(google):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    with pytest.raises(agent.NeedsReconnect):
        agent._creds(phone)
    sheet, creds = stored(phone)
    assert creds is None and sheet == "sheet-abc"                    # credentials dropped, the sheet id is kept


def test_a_temporary_google_problem_is_not_treated_as_a_revocation(google):
    google.error = RefreshError("Unable to refresh: service unavailable", {"error": "temporarily_unavailable"}, retryable=True)
    phone = make_user()
    with pytest.raises(RefreshError):
        agent._creds(phone)
    assert stored(phone)[1] is not None                              # nothing was thrown away
    google.error = RefreshError("invalid_grant: try later", {"error": "invalid_grant"}, retryable=True)
    with pytest.raises(RefreshError):
        agent._creds(phone)
    assert stored(phone)[1] is not None


def test_a_valid_token_is_not_refreshed_at_all(google):
    phone = make_user(VALID)
    agent._creds(phone)
    assert google.calls == 0


def test_a_working_refresh_is_saved_encrypted(google):
    phone = make_user()
    creds, sheet = agent._creds(phone)
    assert sheet == "sheet-abc" and google.calls == 1 and creds.token == "fresh"
    assert stored(phone)[1].startswith("gAAAAA")


# ---------- the failure in the logs: a bare link from a user whose Google access was revoked ----------
def test_a_link_from_a_user_with_a_revoked_google_grant(google, no_model, caplog):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    with caplog.at_level(logging.INFO, logger="bot"):
        reply = agent.run(phone, "https://www.the-founders-corner.com/p/the-number?r=2i7h5")
    assert "Your Google connection has expired or was removed" in reply and "/login/" in reply
    assert "send it again in a moment" not in reply                   # the old, misleading message
    assert no_model == []                                             # no page fetched, no model call paid for
    assert "path=reconnect" in caplog.text
    assert reply.count("/login/") == 1


def test_every_following_message_gets_the_reconnect_prompt_without_touching_google(google, no_model):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    agent.run(phone, "https://example.com/a")
    google.error = AssertionError("must not call Google again")
    calls_before = google.calls
    for text in ["https://example.com/b", "show my last links", "change the tags of the last one to ai", "what can you do for me today"]:
        assert "Your Google connection has expired" in agent.run(phone, text)
    assert google.calls == calls_before and no_model == []


def test_hi_and_help_still_work_and_hi_offers_the_sign_in(google):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    agent.run(phone, "https://example.com/a")
    hi = agent.gate(phone, "hi")
    assert "Here's what I can do" in hi and "/login/" in hi
    assert "Here's what I can do" in agent.gate(phone, "help")


def test_show_my_links_for_a_revoked_user_asks_to_reconnect(google):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    assert "Your Google connection has expired" in agent.run(phone, "show my last links")


def test_a_revoked_grant_met_inside_an_agent_tool_asks_to_reconnect(google, monkeypatch):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user(creds=VALID)                                     # looks fine until the tool refreshes
    agent.db.execute("UPDATE users SET creds=? WHERE phone=?", (encrypt(json.dumps(EXPIRED)), phone)); agent.db.commit()
    tool = NS(content=[NS(type="tool_use", id="t1", name="list_recent", input={})], stop_reason="tool_use",
              usage=NS(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0))
    monkeypatch.setattr(agent, "claude", NS(messages=NS(create=lambda **kw: tool)))
    assert "Your Google connection has expired" in agent.run(phone, "which of my saves was about python")


def test_reconnecting_clears_the_problem(google, monkeypatch):
    google.error = RefreshError(*INVALID_GRANT)
    phone = make_user()
    agent.run(phone, "https://example.com/a")
    assert agent.needs_reconnect(phone) and not agent.connected(phone)
    agent.db.execute("UPDATE users SET creds=? WHERE phone=?", (encrypt(json.dumps(VALID)), phone)); agent.db.commit()
    assert agent.connected(phone) and not agent.needs_reconnect(phone)


def test_a_brand_new_user_is_not_told_to_reconnect():
    phone = new_phone()
    agent.db.execute("INSERT INTO users (phone) VALUES (?)", (phone,)); agent.db.commit()
    assert not agent.needs_reconnect(phone) and not agent.connected(phone)


# ---------- the sign-in callback keeps the existing sheet when it can ----------
class FakeFlow:
    class credentials:
        @staticmethod
        def to_json():
            return json.dumps(VALID)
    def fetch_token(self, code):
        pass


class FakeSheetObj:
    def __init__(self, sheet_id):
        self.id, self.url = sheet_id, f"https://docs.google.com/spreadsheets/d/{sheet_id}"
        self.sheet1 = NS(append_row=lambda row: None)


def run_callback(monkeypatch, phone, token, open_ok, created):
    class Client:
        def open_by_key(self, key):
            if not open_ok:
                raise RuntimeError("404 not found")
            return FakeSheetObj(key)
        def create(self, name):
            created.append(name); return FakeSheetObj("brand-new")
    monkeypatch.setattr(auth_server, "flow", lambda: FakeFlow())
    monkeypatch.setattr(auth_server.gspread, "authorize", lambda creds: Client())
    auth_server.db.execute("INSERT OR REPLACE INTO pending (token, phone, verifier) VALUES (?, ?, 'v')", (token, phone))
    auth_server.db.commit()
    return TestClient(auth_server.app).get("/oauth/callback", params={"state": token, "code": "c"})


def test_reconnecting_reuses_the_existing_sheet(monkeypatch):
    phone, created = make_user(creds=None), []
    r = run_callback(monkeypatch, phone, "tok-reuse", True, created)
    assert r.status_code == 200 and created == []
    assert stored(phone)[0] == "sheet-abc" and stored(phone)[1].startswith("gAAAAA")
    assert "reconnected" in r.text and "saved links are all still there" in r.text


def test_if_the_old_sheet_is_gone_a_new_one_is_created(monkeypatch):
    phone, created = make_user(creds=None), []
    r = run_callback(monkeypatch, phone, "tok-gone", False, created)
    assert created == ["Reading List"] and stored(phone)[0] == "brand-new" and "You're all set" in r.text


def test_a_first_sign_in_creates_a_sheet(monkeypatch):
    phone = new_phone(); created = []
    agent.db.execute("INSERT INTO users (phone) VALUES (?)", (phone,)); agent.db.commit()
    r = run_callback(monkeypatch, phone, "tok-first", True, created)
    assert created == ["Reading List"] and stored(phone)[0] == "brand-new" and "You're all set" in r.text
