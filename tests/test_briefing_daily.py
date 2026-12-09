"""The briefing on weekdays, holidays included, and calendar failures diagnosed with the fix to make (Review Focus 5).

Synthetic vault (tmp_vault); gen_briefing's clock is faked where a weekday matters.
"""
import datetime
import json
import subprocess
import sys
import types

from conftest import SCRIPTS
from test_queue import load

EXPIRED = "Agenda: the Microsoft 365 sign-in has expired; reconnect it in claude.ai Settings, Connectors."
NOT_ATTACHED = ("Agenda: the calendar connector is not attached to the nightly routine; "
                "attach Microsoft 365 in the routine's settings.")


def gen(vault, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / "gen_briefing.py"), str(vault), *args],
                          capture_output=True, text=True)


def facts(vault, *args):
    r = gen(vault, "--date", "2026-12-07", *args)
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def write_briefing(vault, calendar=None, sections="## Projects\n### Alpha\nSomething moved.\n"):
    d = vault / "augment_wiki" / "view" / "briefings"
    d.mkdir(parents=True, exist_ok=True)
    cal = f"calendar: {calendar}\n" if calendar else ""
    (d / "briefing-20261208.md").write_text(
        f"---\ntype: \"[[hub]]\"\n{cal}window_since: \"2026-12-07T00:00:00+00:00\"\nvault_commit: abc1234\n---\n"
        f"# Tuesday 8 December 2026\n\nA headline.\n\n{sections}\n---\nPrevious briefing: none.\n", encoding="utf-8")


def page(vault):
    r = subprocess.run([sys.executable, str(SCRIPTS / "render_briefing.py"), str(vault), "--out", str(vault / "p.html")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return (vault / "p.html").read_text(encoding="utf-8")


class _Clock:
    """gen_briefing's clock fixed at 05:00 on a given day, for `--scheduled`."""

    def __init__(self, monkeypatch, g, y, m, d):
        class Fixed(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(y, m, d, 5, 0, tzinfo=tz)

        fake = types.SimpleNamespace(**{k: getattr(datetime, k) for k in dir(datetime) if not k.startswith("__")})
        fake.datetime = Fixed
        monkeypatch.setattr(g, "datetime", fake)


def scheduled(vault, monkeypatch, capsys, day, config=""):
    g = load("gen_briefing")
    _Clock(monkeypatch, g, *day)
    if config:
        (vault / "augment_wiki" / "config.yaml").write_text(config, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["gen_briefing.py", str(vault), "--scheduled"])
    g.main()
    return capsys.readouterr().out


def test_briefing_days_default_to_weekdays_and_look_ahead_skips_the_rest():
    g = load("gen_briefing")
    start = datetime.date(2026, 12, 7)                                    # a Monday
    assert [g.briefing_day(start + datetime.timedelta(days=i), {})[0] for i in range(7)] == [True] * 5 + [False] * 2
    friday = g.look_ahead(datetime.date(2026, 12, 11), {})                # Friday looks ahead to Monday
    assert friday[1] == {"date": "2026-12-14", "heading": "Monday 14 December"}
    assert g.look_ahead(datetime.date(2026, 12, 9), {})[1]["heading"] == "Tomorrow"
    # a configured list wins; with all seven listed, the day after Friday is Saturday
    assert not g.briefing_day(datetime.date(2026, 12, 8), {"days": ["mon", "wed"]})[0]
    assert g.look_ahead(datetime.date(2026, 12, 11), {"days": list(g.DAYS)})[1]["date"] == "2026-12-12"


def test_a_holiday_is_a_briefing_day_but_never_the_look_ahead():
    g = load("gen_briefing")
    cfg = {"holidays": "BE", "closed": ["2026-12-24"]}
    assert g.briefing_day(datetime.date(2026, 12, 25), cfg)[0]            # Christmas Friday: the briefing is still written
    assert not g.working(datetime.date(2026, 12, 25), cfg)[0] and not g.working(datetime.date(2026, 12, 24), cfg)[0]
    # the day before a holiday (and the closure before it) looks past them, to Monday
    assert g.look_ahead(datetime.date(2026, 12, 23), cfg)[1] == {"date": "2026-12-28", "heading": "Monday 28 December"}
    assert g.look_ahead(datetime.date(2026, 12, 24), cfg)[1]["date"] == "2026-12-28"


def test_scheduled_holiday_weekday_writes_a_briefing(tmp_vault, monkeypatch, capsys):
    out = scheduled(tmp_vault, monkeypatch, capsys, (2026, 12, 25), "briefing:\n  holidays: BE\n")
    assert not out.startswith("SKIP") and json.loads(out)["write_to"] == "augment_wiki/view/briefings/briefing-20261225.md"
    assert json.loads(out)["look_ahead"][1]["date"] == "2026-12-28"


def test_scheduled_saturday_is_skipped_by_default(tmp_vault, monkeypatch, capsys):
    out = scheduled(tmp_vault, monkeypatch, capsys, (2026, 12, 12))
    assert out.startswith("SKIP: sat is not a briefing day (briefing.days: mon, tue, wed, thu, fri)")


def test_calendar_expired_line(tmp_vault):
    assert facts(tmp_vault, "--calendar", "expired")["calendar"] == "expired"
    write_briefing(tmp_vault, "expired")                                  # no agenda section: the calendar failed
    html = page(tmp_vault)
    assert EXPIRED in html and "not attached" not in html                 # expired, never "not attached"


def test_calendar_not_attached_line(tmp_vault):
    assert facts(tmp_vault, "--calendar", "not-attached")["calendar"] == "not-attached"
    write_briefing(tmp_vault, "not-attached")
    html = page(tmp_vault)
    assert NOT_ATTACHED.replace("'", "&#x27;") in html or NOT_ATTACHED in html
    assert "has expired" not in html


def test_calendar_error_line_names_class(tmp_vault):
    assert facts(tmp_vault, "--calendar", "error:timeout_5xx")["calendar"] == "error:timeout_5xx"
    assert "calendar" in facts(tmp_vault) and facts(tmp_vault)["calendar"] is None   # no flag: unknown
    write_briefing(tmp_vault, "error:timeout_5xx")
    assert "Agenda: the calendar lookup failed (timeout_5xx); the briefing is complete without it." in page(tmp_vault)
    for bad in ("error:Bad Class", "error:<script>", "error:" + "a" * 41, "error:", "weird", "expired:x"):
        r = gen(tmp_vault, "--date", "2026-12-07", "--calendar", bad)
        assert r.returncode == 2 and "--calendar" in r.stderr, bad


def test_briefing_written_when_calendar_fails(tmp_vault):
    for status in ("not-attached", "expired", "error:timeout"):
        r = gen(tmp_vault, "--date", "2026-12-07", "--calendar", status)
        assert r.returncode == 0 and json.loads(r.stdout)["write_to"].endswith("briefing-20261208.md")
    write_briefing(tmp_vault, "expired")
    html = page(tmp_vault)
    assert "Something moved." in html and EXPIRED in html                  # the rest of the page is intact
    write_briefing(tmp_vault, "ok")
    assert "Agenda:" not in page(tmp_vault)                                # ok: no line
    write_briefing(tmp_vault)                                              # no calendar field: unknown, no line
    assert "Agenda:" not in page(tmp_vault)


def test_invalid_calendar_value_renders_the_unknown_failure_line(tmp_vault):
    line = "Agenda: the calendar lookup failed (unknown); the briefing is complete without it."
    for bad in ("weird", "error:Bad Class", "expired:x", "error:Bad_Class!"):
        write_briefing(tmp_vault, bad)
        html = page(tmp_vault)
        assert line in html, bad
        assert "Something moved." in html                                  # the rest of the page is intact
    g = load("gen_briefing")
    assert g.calendar_line("weird") == line
    assert g.calendar_line("error") == line                                # a failure with no class is "unknown" too
    # absent, empty and ok still render nothing
    assert g.calendar_line(None) == "" and g.calendar_line("") == "" and g.calendar_line("ok") == ""
    write_briefing(tmp_vault)
    assert "Agenda:" not in page(tmp_vault)
    write_briefing(tmp_vault, "ok")
    assert "Agenda:" not in page(tmp_vault)


def test_ranking_path_is_the_briefing_morning_not_the_next_day(tmp_vault, monkeypatch, capsys):
    """The nightly ranking is written for the morning the briefing phase runs on: at 05:00 on the 8th, ranking-20261208.
    A run that named its file by hand once wrote the 9th, and the 8th's briefing fell back to the 7th's ranking."""
    g = load("gen_briefing")
    _Clock(monkeypatch, g, 2026, 12, 8)
    (tmp_vault / "augment_wiki" / "config.yaml").write_text("briefing:\n  timezone: Europe/Brussels\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["gen_briefing.py", str(tmp_vault), "--ranking-path"])
    g.main()
    assert capsys.readouterr().out.strip() == "augment_wiki/view/briefings/ranking-20261208.json"


def test_ranking_path_reads_the_day_in_briefing_timezone():
    """Past midnight in Brussels but still the evening before in UTC: the morning is Brussels' day."""
    g = load("gen_briefing")
    from zoneinfo import ZoneInfo
    late = datetime.datetime(2026, 12, 7, 23, 30, tzinfo=datetime.timezone.utc)
    assert g.ranking_path(late.astimezone(ZoneInfo("Europe/Brussels"))) == "augment_wiki/view/briefings/ranking-20261208.json"
