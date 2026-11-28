import datetime
import itertools
import sqlite3

import pytest

import agent

_ids = itertools.count(1)


def new_phone():
    """A distinct, valid mobile number with country code (India)."""
    return "91" + str(9000000000 + next(_ids))


def make_user(connected=True, invited_by=None):
    phone = new_phone()
    agent.db.execute("INSERT INTO users (phone, sheet_id, creds, invited_by) VALUES (?, ?, ?, ?)",
                     (phone, "s" if connected else None, "c" if connected else None, invited_by))
    agent.db.commit()
    return phone


def invite_number(inviter, number=None):
    number = number or new_phone()[2:]
    return number, agent.gate(inviter, f"/invite {number}")


def row(table, column, value, select="*"):
    return agent.db.execute(f"SELECT {select} FROM {table} WHERE {column}=?", (value,)).fetchone()


def test_defaults():
    assert (agent.DAILY_LIMIT, agent.INVITE_LIMIT, agent.MAX_USERS) == (10, 10, 200)


def test_the_help_text_mentions_inviting():
    assert "/invite 9876543210" in agent.HELP and "+44 7911 123456" in agent.HELP and "up to 10" in agent.HELP


# ---------- who can invite, and how many ----------
def test_a_connected_user_can_invite_by_number():
    inviter = make_user()
    number, reply = invite_number(inviter)
    assert reply.startswith("✅ Added +91") and "You have 9 invites left." in reply
    assert row("users", "phone", "91" + number, "invited_by")[0] == inviter


def test_a_connected_user_can_create_a_code():
    inviter = make_user()
    reply = agent.gate(inviter, "/invite")
    assert reply.startswith("🎟️ Invite code:") and "You have 9 invites left." in reply
    code = reply.split("Invite code: ")[1].split("\n")[0]
    assert row("invites", "code", code, "created_by")[0] == inviter


def test_the_limit_is_ten_numbers_and_codes_together():
    inviter = make_user()
    for i in range(6):
        assert invite_number(inviter)[1].startswith("✅")
    for i in range(4):
        assert agent.gate(inviter, "/invite").startswith("🎟️")
    assert agent.invites_used(inviter) == 10
    number, reply = invite_number(inviter)
    assert reply == "You've used all 10 of your invites 🙂"
    assert row("users", "phone", "91" + number) is None                 # nobody was added
    assert agent.gate(inviter, "/invite") == "You've used all 10 of your invites 🙂"


def test_the_last_invite_says_so():
    inviter = make_user()
    for i in range(9):
        invite_number(inviter)
    assert invite_number(inviter)[1].endswith("That was your last invite.")


def test_an_already_added_number_does_not_use_an_invite():
    inviter = make_user()
    number, _ = invite_number(inviter)
    assert agent.invites_used(inviter) == 1
    assert "already added" in agent.gate(inviter, f"/invite {number}")
    assert agent.invites_used(inviter) == 1


def test_a_code_is_counted_once_even_after_it_is_used():
    inviter = make_user()
    code = agent.gate(inviter, "/invite").split("Invite code: ")[1].split("\n")[0]
    assert agent.invites_used(inviter) == 1
    agent.gate(new_phone(), f"join {code}")
    assert agent.invites_used(inviter) == 1                             # one person, not code + person


def test_redeeming_a_code_records_who_invited():
    inviter = make_user()
    code = agent.gate(inviter, "/invite").split("Invite code: ")[1].split("\n")[0]
    friend = new_phone()
    assert "Here's what I can do" in agent.gate(friend, f"join {code}")
    assert row("users", "phone", friend, "invited_by")[0] == inviter


def test_a_user_who_has_not_connected_google_is_asked_to_first():
    user = make_user(connected=False)
    reply = agent.gate(user, "/invite 9876543210")
    assert "first connect your Google account" in reply and "/login/" in reply
    assert agent.invites_used(user) == 0 and row("users", "phone", "919876543210") is None


def test_strangers_still_get_the_invite_only_message():
    reply = agent.gate(new_phone(), "/invite 9876543210")
    assert "private reading-list bot" in reply


def test_invitees_can_invite_onward():
    a = make_user()
    b_number, _ = invite_number(a)
    b = "91" + b_number
    agent.db.execute("UPDATE users SET sheet_id='s', creds='c' WHERE phone=?", (b,)); agent.db.commit()
    c_number, reply = invite_number(b)
    assert reply.startswith("✅") and row("users", "phone", "91" + c_number, "invited_by")[0] == b


def test_the_admin_is_unlimited_and_sees_no_counter():
    for i in range(12):
        reply = agent.gate(agent.ADMIN, f"/invite {new_phone()[2:]}")
        assert reply.startswith("✅") and "left" not in reply
    assert agent.gate(agent.ADMIN, "/invite").startswith("🎟️")


def test_bad_numbers_are_rejected_without_using_an_invite():
    inviter = make_user()
    assert agent.gate(inviter, "/invite 12345") == agent.BAD_NUMBER
    assert agent.invites_used(inviter) == 0


# ---------- the user cap ----------
def test_the_user_cap_blocks_new_invites_and_joins(monkeypatch):
    inviter = make_user()
    code = agent.gate(inviter, "/invite").split("Invite code: ")[1].split("\n")[0]
    monkeypatch.setattr(agent, "MAX_USERS", agent.user_count())
    assert agent.gate(inviter, "/invite 9876543211") == agent.FULL_MESSAGE
    assert agent.gate(inviter, "/invite") == agent.FULL_MESSAGE
    assert agent.gate(agent.ADMIN, "/invite 9876543212") == agent.FULL_MESSAGE       # the admin is capped too
    friend = new_phone()
    assert agent.gate(friend, f"join {code}") == agent.FULL_MESSAGE
    assert row("invites", "code", code, "used_by")[0] is None                          # the code was not used up
    assert row("users", "phone", friend) is None


def test_an_existing_number_can_be_reshared_when_full(monkeypatch):
    inviter = make_user()
    number, _ = invite_number(inviter)
    monkeypatch.setattr(agent, "MAX_USERS", agent.user_count())
    assert "already added" in agent.gate(inviter, f"/invite {number}")


# ---------- STOP ----------
def test_stop_by_an_inviter_keeps_the_people_they_invited():
    a = make_user()
    b_number, _ = invite_number(a)
    unused = agent.gate(a, "/invite").split("Invite code: ")[1].split("\n")[0]
    used = agent.gate(a, "/invite").split("Invite code: ")[1].split("\n")[0]
    friend = new_phone()
    agent.gate(friend, f"join {used}")

    agent.gate(a, "stop")

    assert row("users", "phone", a) is None
    assert row("users", "phone", "91" + b_number, "invited_by")[0] == "removed"      # still a user, link to a erased
    assert row("users", "phone", friend, "invited_by")[0] == "removed"
    assert row("invites", "code", unused) is None                                      # unused codes die with them
    assert row("invites", "code", used, "created_by")[0] == "removed"
    assert a not in str(agent.db.execute("SELECT * FROM users").fetchall())
    assert a not in str(agent.db.execute("SELECT * FROM invites").fetchall())


def test_when_an_invitee_leaves_the_slot_comes_back():
    a = make_user()
    numbers = [invite_number(a)[0] for _ in range(10)]
    assert invite_number(a)[1].startswith("You've used all")
    agent.gate("91" + numbers[0], "stop")
    assert agent.invites_used(a) == 9
    assert invite_number(a)[1].startswith("✅")


# ---------- daily message limit ----------
def test_the_daily_limit_is_ten_messages():
    user = make_user()
    today = datetime.date.today().isoformat()
    agent.db.execute("UPDATE users SET day=?, msgs_today=9 WHERE phone=?", (today, user)); agent.db.commit()
    assert agent.gate(user, "tell me something") is None                               # the 10th message
    assert "all 10 of today's messages" in agent.gate(user, "and another")             # the 11th


# ---------- schema migration ----------
def test_columns_are_added_to_an_old_database_once():
    old = sqlite3.connect(":memory:")
    old.execute("CREATE TABLE users (phone TEXT PRIMARY KEY, sheet_id TEXT, creds TEXT, msgs_today INT DEFAULT 0, day TEXT)")
    old.execute("CREATE TABLE invites (code TEXT PRIMARY KEY, used_by TEXT)")
    old.execute("INSERT INTO users (phone) VALUES ('919000000001')")
    for _ in range(2):                                                                 # safe to run repeatedly
        agent.add_column(old, "users", "invited_by")
        agent.add_column(old, "invites", "created_by")
    assert "invited_by" in [r[1] for r in old.execute("PRAGMA table_info(users)")]
    assert "created_by" in [r[1] for r in old.execute("PRAGMA table_info(invites)")]
    assert old.execute("SELECT invited_by FROM users").fetchone() == (None,)         # existing rows are kept


# ---------- blank optional settings count as unset ----------
@pytest.mark.parametrize("name", ["DAILY_LIMIT", "INVITE_LIMIT", "MAX_USERS", "WAITLIST_MAX", "MODEL", "DB_PATH", "BASE_URL"])
def test_a_blank_optional_setting_falls_back_to_its_default(name, tmp_path):
    """Platforms that import .env.example can create blank variables; they must not crash or break storage."""
    import os
    import subprocess
    import sys
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""), "ADMIN_PHONE": "919999999999",
           "ANTHROPIC_API_KEY": "x", "BASE_URL": "https://x.test", "DB_PATH": str(tmp_path / "t.db"), name: ""}
    code = ("import agent; print(agent.DAILY_LIMIT, agent.INVITE_LIMIT, agent.MAX_USERS, agent.WAITLIST_MAX, "
            "repr(agent.MODEL), repr(agent.DB_PATH), repr(agent.BASE_URL))")
    out = subprocess.run([sys.executable, "-W", "ignore", "-c", code], env=env, capture_output=True, text=True,
                         cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    assert out.returncode == 0, out.stderr[-400:]
    limits = out.stdout.split()[:4]
    assert limits == ["10", "10", "200", "100"]
    assert "claude-haiku-4-5" in out.stdout and "''" not in out.stdout
