import datetime

import pytest

import agent
import main
from test_invites import make_user, new_phone, row

ORIGINAL_NOTIFY = agent.notify      # captured at import, before any test replaces it


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    agent.db.execute("DELETE FROM waitlist"); agent.db.commit()
    sent = []
    monkeypatch.setattr(agent, "notify", lambda phone, text: sent.append((phone, text)))
    return sent


@pytest.fixture()
def sent(clean):
    return clean


def waiting():
    return [r[0] for r in agent.db.execute("SELECT phone FROM waitlist ORDER BY id").fetchall()]


def ask(phone=None, text="request"):
    phone = phone or new_phone()
    return phone, agent.gate(phone, text)


# ---------- a stranger asks ----------
def test_the_refusal_tells_strangers_how_to_ask():
    reply = agent.gate(new_phone(), "hello")
    assert 'Send "request"' in reply and "waitlist" in reply and "join <code>" in reply


@pytest.mark.parametrize("text", ["request", "Request", "REQUEST", "/request", "request invite", "request an invite", "Request invite!"])
def test_a_stranger_can_request(text):
    phone, reply = ask(text=text)
    assert reply.startswith("You're on the waitlist ✅") and phone in waiting()


def test_the_reply_is_honest_about_how_they_will_hear_back():
    _, reply = ask()
    assert "If you're approved, I'll message you here" in reply and "say hi again in a few days" in reply


def test_asking_twice_adds_one_entry():
    phone, _ = ask()
    assert "already on the waitlist" in agent.gate(phone, "request")
    assert waiting().count(phone) == 1


def test_the_waitlist_has_a_cap(monkeypatch):
    monkeypatch.setattr(agent, "WAITLIST_MAX", 2)
    ask(); ask()
    phone, reply = ask()
    assert reply == "The waitlist is full right now. Please try again later." and phone not in waiting()


def test_existing_users_asking_are_not_added():
    user = make_user()
    agent.gate(user, "request")
    assert user not in waiting()


def test_a_stranger_who_leaves_is_removed_and_nothing_is_kept():
    phone, _ = ask()
    reply = agent.gate(phone, "stop")
    assert phone not in waiting() and "removed you from the waitlist" in reply and "nothing else is stored" in reply


def test_old_requests_are_deleted_after_90_days():
    old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=91)).isoformat(timespec="seconds")
    agent.db.execute("INSERT INTO waitlist (phone, requested_at) VALUES ('919111100001', ?)", (old,)); agent.db.commit()
    ask()
    assert "919111100001" not in waiting()


def test_a_request_older_than_ninety_days_is_not_listed():
    old = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=120)).isoformat(timespec="seconds")
    agent.db.execute("INSERT INTO waitlist (phone, requested_at) VALUES ('919111100002', ?)", (old,)); agent.db.commit()
    assert agent.gate(agent.ADMIN, "/requests") == "No one is on the waitlist."


# ---------- the admin ----------
def test_requests_lists_oldest_first_with_stable_ids():
    a, _ = ask(); b, _ = ask()
    reply = agent.gate(agent.ADMIN, "/requests")
    ids = {n: i for i, n in agent.db.execute("SELECT id, phone FROM waitlist").fetchall()}
    lines = reply.splitlines()
    assert lines[0] == "Waitlist (2), oldest first:"
    assert lines[1].startswith(f"#{ids[a]}  +{a}") and lines[2].startswith(f"#{ids[b]}  +{b}")
    assert "/approve <id>" in lines[-1] and "just now" in lines[1]


def test_an_empty_waitlist_says_so():
    assert agent.gate(agent.ADMIN, "/requests") == "No one is on the waitlist."


def test_approve_by_id_lets_them_in_and_tells_them(sent):
    phone, _ = ask()
    request_id = agent.db.execute("SELECT id FROM waitlist WHERE phone=?", (phone,)).fetchone()[0]
    reply = agent.gate(agent.ADMIN, f"/approve {request_id}")
    assert reply.startswith(f"✅ Approved +{phone}.")
    assert phone not in waiting() and row("users", "phone", phone, "invited_by")[0] == agent.ADMIN
    assert sent == [(phone, agent.WELCOME_APPROVED)]
    assert "Here's what I can do" in agent.gate(phone, "hi")                    # now a known user


@pytest.mark.parametrize("form", ["#{id}", "{id}", "{phone}", "+{phone}"])
def test_approve_accepts_an_id_or_the_number(form):
    phone, _ = ask()
    request_id = agent.db.execute("SELECT id FROM waitlist WHERE phone=?", (phone,)).fetchone()[0]
    assert agent.gate(agent.ADMIN, "/approve " + form.format(id=request_id, phone=phone)).startswith("✅ Approved")
    assert row("users", "phone", phone) is not None


def test_approve_all():
    people = [ask()[0] for _ in range(3)]
    assert agent.gate(agent.ADMIN, "/approve all").startswith("✅ Approved 3 people.")
    assert all(row("users", "phone", p) for p in people) and waiting() == []


def test_approving_respects_the_user_cap(monkeypatch, sent):
    people = [ask()[0] for _ in range(3)]
    monkeypatch.setattr(agent, "MAX_USERS", agent.user_count() + 1)
    reply = agent.gate(agent.ADMIN, "/approve all")
    assert reply.startswith("✅ Approved +") and "I'm full" in reply and "2 still waiting" in reply
    assert len(waiting()) == 2 and sum(1 for p in people if row("users", "phone", p)) == 1
    assert len(sent) == 1                                                     # only the approved person was told


def test_deny_removes_and_politely_tells_them(sent):
    phone, _ = ask()
    reply = agent.gate(agent.ADMIN, f"/deny {phone}")
    assert reply == f"✅ Removed +{phone}." and phone not in waiting() and row("users", "phone", phone) is None
    assert sent == [(phone, agent.DENIED)]


def test_deny_all():
    [ask() for _ in range(2)]
    assert agent.gate(agent.ADMIN, "/deny all") == "✅ Removed 2 people." and waiting() == []


def test_unknown_requests_and_missing_arguments_get_helpful_replies():
    assert "couldn't find that request" in agent.gate(agent.ADMIN, "/approve 99999")
    assert "couldn't find that request" in agent.gate(agent.ADMIN, "/deny +44 7911 000000")
    assert agent.gate(agent.ADMIN, "/approve").startswith("Tell me who: /approve <id>")


def test_only_the_admin_can_manage_the_waitlist():
    phone, _ = ask()
    user = make_user()
    for command in (f"/approve {phone}", "/approve all", f"/deny {phone}", "/requests"):
        assert agent.gate(user, command) is None                               # falls through to the agent as ordinary text
    assert phone in waiting() and row("users", "phone", phone) is None
    assert "private reading-list bot" in agent.gate(new_phone(), "/approve all")


def test_a_failed_notification_does_not_break_approval(monkeypatch):
    def broken(phone, text):
        raise RuntimeError("outside the 24-hour window")
    monkeypatch.setattr(agent, "notify", broken)
    phone, _ = ask()
    assert agent.gate(agent.ADMIN, f"/approve {phone}").startswith("✅ Approved")
    assert row("users", "phone", phone) is not None


def test_getting_in_another_way_removes_the_request():
    phone, _ = ask()
    inviter = make_user()
    agent.gate(inviter, f"/invite +{phone}")                                   # invited by number
    assert phone not in waiting()
    other, _ = ask()
    code = agent.gate(make_user(), "/invite").split("Invite code: ")[1].split("\n")[0]
    agent.gate(other, f"join {code}")                                           # joined with a code
    assert other not in waiting()


def test_the_admin_help_mentions_the_waitlist_commands():
    assert "/requests" in agent.ADMIN_HELP and "/approve" in agent.ADMIN_HELP and "/deny" in agent.ADMIN_HELP


def test_main_connects_the_sender_to_the_agent():
    assert ORIGINAL_NOTIFY is main.send


def test_the_whole_flow_through_the_signed_webhook(monkeypatch):
    """A stranger asks, the admin approves, and the person is told, all through POST /webhook with Meta mocked."""
    import hashlib, hmac, json
    from fastapi.testclient import TestClient
    monkeypatch.setattr(agent, "notify", main.send)                             # the real wiring
    posts = []
    monkeypatch.setattr(main.httpx, "post", lambda url, **kw: posts.append(kw["json"]))
    main.seen.clear()
    client = TestClient(main.app)
    counter = iter(range(1000))

    def message(sender, text):
        body = json.dumps({"entry": [{"changes": [{"value": {"messages": [
            {"id": f"wamid.wl{next(counter)}", "from": sender, "type": "text", "text": {"body": text}}]}}]}]}).encode()
        sig = "sha256=" + hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
        assert client.post("/webhook", content=body, headers={"X-Hub-Signature-256": sig,
                                                              "content-type": "application/json"}).status_code == 200

    stranger = new_phone()
    message(stranger, "request")
    assert posts[-1]["to"] == stranger and "You're on the waitlist" in posts[-1]["text"]["body"]
    message(agent.ADMIN, "/requests")
    assert f"+{stranger}" in posts[-1]["text"]["body"]
    posts.clear()
    message(agent.ADMIN, f"/approve {stranger}")
    sent_to = {p["to"]: p["text"]["body"] for p in posts}
    assert sent_to[stranger] == agent.WELCOME_APPROVED                           # the approved person is told
    assert sent_to[agent.ADMIN].startswith(f"✅ Approved +{stranger}.")          # and so is the admin
