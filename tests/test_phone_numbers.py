import pytest

import agent
from test_invites import make_user, row


@pytest.mark.parametrize("typed,expected", [
    # India: a bare 10-digit number, with or without the 0 prefix or the country code
    ("9876543210", "919876543210"),
    ("09876543210", "919876543210"),
    ("98765 43210", "919876543210"),
    ("91 98765 43210", "919876543210"),
    ("919876543210", "919876543210"),
    ("+91 98765-43210", "919876543210"),
    ("+919876543210", "919876543210"),
    ("0091 98765 43210", "919876543210"),
    # other countries: an explicit + (or 00) and the country code
    ("+44 7911 123456", "447911123456"),
    ("+447911123456", "447911123456"),
    ("0044 7911 123456", "447911123456"),
    ("+1 (415) 555-2671", "14155552671"),
    ("+971 50 123 4567", "971501234567"),
    ("+49 1512 3456789", "4915123456789"),
    ("+65 9123 4567", "6591234567"),
    ("+61 412 345 678", "61412345678"),
    # other countries without the +: 11 to 15 digits are taken to include the country code
    ("14155552671", "14155552671"),
    ("447911123456", "447911123456"),
    ("971501234567", "971501234567"),
    # whitespace and punctuation are ignored
    ("  +44 (0)7911-123-456  ".replace("(0)", ""), "447911123456"),
])
def test_valid_numbers(typed, expected):
    assert agent.normalize_number(typed) == expected


@pytest.mark.parametrize("typed", [
    "", "   ", "abc", "+", "12345", "9876", "+44", "+1", "123456789",          # empty, junk, too short
    "5876543210",                                                              # bare 10 digits that are not an Indian mobile
    "1234567890",                                                              # same
    "912345678901",                                                            # starts with 91 (India) but not a mobile number
    "+91 12345 67890", "+91 98765 4321", "+91 98765 432101",                    # Indian numbers of the wrong shape
    "+0123456789012", "+00123456789",                                          # a country code cannot start with 0
    "+1234567890123456", "98765432101234567",                                  # more than 15 digits
])
def test_invalid_numbers(typed):
    assert agent.normalize_number(typed) is None


def test_a_bare_ten_digit_number_always_means_india():
    # documented behaviour: a foreign number typed without + and country code is read as Indian
    assert agent.normalize_number("7911123456") == "917911123456"


# ---------- through /invite ----------
def test_inviting_a_foreign_number_adds_it_and_shows_the_country_code():
    inviter = make_user()
    reply = agent.gate(inviter, "/invite +44 7911 123456")
    assert reply.startswith("✅ Added +447911123456.")
    assert row("users", "phone", "447911123456", "invited_by")[0] == inviter


def test_an_indian_number_is_shown_with_plus_91():
    inviter = make_user()
    assert agent.gate(inviter, "/invite 9876500001").startswith("✅ Added +919876500001.")


def test_the_invited_foreign_user_is_recognised_when_they_message():
    inviter = make_user()
    agent.gate(inviter, "/invite +65 9123 4567")
    reply = agent.gate("6591234567", "hi")                                     # WhatsApp sends digits with country code
    assert "Here's what I can do" in reply and "private reading-list bot" not in reply


def test_a_foreign_number_uses_one_invite_and_the_same_number_is_not_added_twice():
    inviter = make_user()
    agent.gate(inviter, "/invite +49 1512 3456789")
    assert agent.invites_used(inviter) == 1
    assert "already added" in agent.gate(inviter, "/invite +49 151 2345 6789")
    assert agent.invites_used(inviter) == 1


def test_a_bad_number_gets_a_hint_for_both_india_and_other_countries():
    inviter = make_user()
    reply = agent.gate(inviter, "/invite 12345")
    assert reply == agent.BAD_NUMBER and "10 digits" in reply and "+44 7911 123456" in reply
    assert agent.invites_used(inviter) == 0
