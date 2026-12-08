"""The briefing page is interactive through the viewer's connector: tick buttons on Your three
and one reaction box, read-only until the connector answers (Review Focus 5: data is escaped)."""
import json
import re

from test_briefing_daily import page, write_briefing

THREE = ("## Your three\n"
         "- [ ] Q-261206-2 r2 · a <script>alert(1)</script> line · recommend approve: fine\n"
         "- MB-261203-4 r1 · a split · recommend hold: talk · answer in a sweep\n")


def render(tmp_vault):
    write_briefing(tmp_vault, sections="## Projects\n### Alpha\nSomething moved.\n\n" + THREE)
    return page(tmp_vault)


def lis(html):
    return re.findall(r'<li class="tick"[^>]*>.*?</li>', html, re.S)


def test_boxed_line_carries_ids_and_four_buttons(tmp_vault):
    boxed, sweep = lis(render(tmp_vault))
    assert 'data-id="Q-261206-2" data-rev="2" data-date="2026-12-08"' in boxed
    assert re.findall(r'<button[^>]*data-mark="(\w+)"', boxed) == ["approve", "reject", "hold", "clear"]
    assert "data-id" not in sweep and "<button" not in sweep


def test_reaction_section(tmp_vault):
    h = render(tmp_vault)
    assert h.count('id="reaction"') == 1
    sec = re.search(r'<section id="reaction".*?</section>', h, re.S).group(0)
    assert "<textarea" in sec and 'id="reaction-status"' in sec
    assert re.search(r'<button id="mic"[^>]*\bhidden\b', sec)
    assert re.search(r'<button id="send"[^>]*\bdisabled\b', sec)


def test_meta_json(tmp_vault):
    h = render(tmp_vault)
    raw = re.search(r'<script type="application/json" id="briefing-meta">(.*?)</script>', h, re.S).group(1)
    assert "<" not in raw
    meta = json.loads(raw)
    assert meta["path"] == "augment_wiki/view/briefings/briefing-20261208.md"
    assert meta["date"] == "2026-12-08"
    assert meta["server"] == "Augment Cloudflare Connector"


def test_line_text_escaped(tmp_vault):
    h = render(tmp_vault)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in h
    assert "<script>alert(1)" not in h


def test_inline_script(tmp_vault):
    h = render(tmp_vault)
    js = [s for s in re.findall(r"<script>(.*?)</script>", h, re.S)]
    assert len(js) == 1
    js = js[0]
    for s in ('claude.use("mcp")', 'claude.use("dictation")', "briefing_tick", "capture_note", "vault_read"):
        assert s in js
    assert "innerHTML" not in js
    assert "Tick here or in Obsidian" in js and "Tick them in Obsidian" in h
