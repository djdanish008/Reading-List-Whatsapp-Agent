import json

import pytest

import agent

HEADER = ["Date", "Link", "Title", "Summary", "Tags"]


def row(i):
    return ["2026-11-28", f"https://site.com/{i}", f"Title {i}", f"Summary {i}.", "a"]


class Sheet:
    """A fake worksheet that records which Google calls were made."""
    def __init__(self, rows, row_count=1000):
        self.rows, self.row_count, self.calls = rows, row_count, []

    def get_all_values(self):
        self.calls.append("all")
        return [HEADER] + self.rows

    def col_values(self, col):
        self.calls.append(f"col{col}")
        values = ["Link"] + [r[1] if len(r) > 1 else "" for r in self.rows]
        while values and not values[-1]:
            values.pop()                                   # Sheets drops trailing empty cells
        return values

    def get(self, a1):
        self.calls.append(a1)
        start, end = (int(part[1:]) for part in a1.split(":"))
        return [r for r in ([HEADER] + self.rows)[start - 1:end]]


def test_a_small_sheet_is_read_with_a_single_call():
    sheet = Sheet([row(i) for i in range(1, 51)])
    assert [r[1] for r in agent.recent_rows(sheet, 5)][-1] == "https://site.com/50"
    assert sheet.calls == ["all"]


def test_a_big_sheet_reads_only_the_end():
    sheet = Sheet([row(i) for i in range(1, 3001)], row_count=5000)
    rows = agent.recent_rows(sheet, 5)
    assert sheet.calls == ["col2", "A2972:E3001"]                    # one column, then a 30-row window
    assert len(rows) == 30 and rows[-1][1] == "https://site.com/3000" and "all" not in sheet.calls


def test_the_window_grows_with_the_number_asked_for():
    sheet = Sheet([row(i) for i in range(1, 3001)], row_count=5000)
    agent.recent_rows(sheet, 10)
    assert sheet.calls[1] == "A2962:E3001"                           # 40 rows for n=10


def test_many_deleted_rows_near_the_end_fall_back_to_a_full_read():
    rows = [row(i) for i in range(1, 2001)] + [[""] * 5 for _ in range(10)] + [row(2001)]
    sheet = Sheet(rows, row_count=5000)
    valid = [r for r in agent.recent_rows(sheet, 5) if agent.has_link(r)]
    assert valid[-1][1] == "https://site.com/2001" and len(valid) >= 5


def test_an_empty_big_sheet_is_handled():
    assert agent.recent_rows(Sheet([], row_count=5000), 5) == []


def test_list_recent_returns_only_real_rows_newest_last(monkeypatch):
    sheet = Sheet([row(1), [""] * 5, row(2), row(3)])
    monkeypatch.setattr(agent, "_ws", lambda phone: sheet)
    got = json.loads(agent.list_recent("919", 2))
    assert [r[1] for r in got] == ["https://site.com/2", "https://site.com/3"]


def test_list_recent_on_an_empty_sheet(monkeypatch):
    monkeypatch.setattr(agent, "_ws", lambda phone: Sheet([]))
    assert agent.list_recent("919") == "The sheet is empty."


def test_show_links_uses_the_windowed_read_on_a_big_sheet(monkeypatch):
    phone = "919200012345"
    agent.db.execute("INSERT OR REPLACE INTO users (phone, sheet_id, creds) VALUES (?, 's', 'c')", (phone,)); agent.db.commit()
    sheet = Sheet([row(i) for i in range(1, 3001)], row_count=5000)
    monkeypatch.setattr(agent, "_ws", lambda p: sheet)
    reply = agent.show_links(phone, "show my last 2 links")
    assert reply == "Your last 2 links:\n1. Title 3000\n   https://site.com/3000\n2. Title 2999\n   https://site.com/2999"
    assert sheet.calls == ["col2", "A2972:E3001"]
