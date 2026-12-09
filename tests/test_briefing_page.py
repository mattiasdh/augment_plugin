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


def script(tmp_vault):
    return re.search(r"<script>(.*?)</script>", render(tmp_vault), re.S).group(1)


def test_send_guarded_and_keeps_text_typed_during_save(tmp_vault):
    js = script(tmp_vault)
    assert "send.disabled = sending ||" in js and "if (sending) return;" in js
    assert "text.value === sent" in js


def test_listeners_before_live_and_refresh_skips_fresh_ticks(tmp_vault):
    js = script(tmp_vault)
    assert js.index('send.addEventListener("click"') < js.index('classList.add("live")') < js.index('"vault_read"', js.index("const call"))
    assert js.index('b.addEventListener("click"') < js.index('classList.add("live")')
    assert "!li.dataset.tickedSinceLoad" in js and 'li.dataset.tickedSinceLoad = "1"' in js
    assert "\t" not in js and "\x08" not in js and r"[ \t]+r(\d+)\b" in js


def test_final_after_stop_does_not_say_listening(tmp_vault):
    assert 'update(); if (listening) say(' in script(tmp_vault)


def node_fn(js, name):
    """One helper function of the page script, by name, as standalone source."""
    return re.search(r"  function %s\(.*?\n  \}\n" % name, js, re.S).group(0)


def run_node(src):
    import shutil
    import subprocess
    import pytest
    if not shutil.which("node"):
        pytest.skip("node not installed")
    return subprocess.run(["node", "-e", src], capture_output=True, text=True, check=True).stdout


def test_refresh_reads_ticks_only_inside_your_three(tmp_vault):
    js = script(tmp_vault)
    note = ("# Briefing\n- [x] Q-261206-2 r2 · above\n## Your three\n- [>] Q-261206-2 r2 · in\n"
            "  - [x] Q-261206-3 r1 · indented\n---\n- [x] Q-261206-2 r2 · copied below\n## Other\n- [-] Q-261206-4 r1 · x\n")
    out = run_node(node_fn(js, "threeTicks") + "console.log(JSON.stringify(threeTicks(%s)));" % json.dumps(note.replace("\n", "\r\n")))
    assert json.loads(out) == [[">", "Q-261206-2", "2"]]
    assert "threeTicks(note)" in js


def test_is_error_result_fails_like_a_rejection(tmp_vault):
    js = script(tmp_vault)
    src = node_fn(js, "payloadText") + node_fn(js, "checked") + """
for (const r of [{isError: true, payload: {content: [{type: "text", text: "no briefing for x"}]}},
                 {payload: {isError: true, content: [{type: "text", text: "stale"}]}}]) {
  try { checked(r); console.log("passed"); } catch (e) { console.log(e.message); }
}
console.log(checked({payload: "ok"}) ? "ok" : "");"""
    assert run_node(src).split("\n")[:3] == ["no briefing for x", "stale", "ok"]
    assert "checked(await mcp.callTool(" in js


def test_for_you_item_with_done_ref_gets_a_done_button():
    import render_briefing as rb
    ref = "notes/10_PROJECTS/235 Sapinette/Memos/WS Archi.md#9d3314f83b2f"
    out = rb.item(f"**Dress plans** In the memo. <!-- done: {ref} -->", "memos", "2026-12-09")
    assert 'class="todo"' in out and 'data-date="2026-12-09"' in out
    assert f'data-ref="{ref}"' in out and "<!--" not in out and ">done</button>" in out
    ticked = rb.item(f"[x] **Dress plans** In the memo. <!-- done: {ref} -->", "memos", "2026-12-09")
    assert 'class="todo done"' in ticked and ">reopen</button>" in ticked
    assert "button" not in rb.item("**Plain** no ref.", "memos")
