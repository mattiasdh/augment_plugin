#!/usr/bin/env python3
"""The morning briefing as one HTML page, and the index of every briefing (skills/brief).

The newest dated briefing, `augment_wiki/view/briefings/briefing-YYYYMMDD.md` (or the one
`--file` names), is laid out as the page; `augment_wiki/view/briefing.md` is rewritten as
the index: the latest briefing, then every earlier one, newest first. Nothing is deleted.

Deterministic: the note is the briefing, written by the model from gen_briefing.py's
facts; this only lays it out, so the page and the note never disagree and no model call
is spent on markup. The layout follows the morning skill's: a calm top band (the date,
one headline, the most active projects as three short columns) and a bottom band of
plain numbered lists, one per section of the note.

    render_briefing.py <vault> [--file PATH] [--out PATH]      --out default: the runner's scratch, <tmp>/augment-scratch/briefing.html

Your three. The note's `## Your three` section (tick lines, `_ticks.py`) is laid out with the
line "tick them in Obsidian, or answer in a sweep": each line shows its state as the note holds
it at render time (approve, reject, hold, or not ticked); an item that needs a conversation
shows "answer in a sweep" and no state. The page is interactive only through the viewer's
Augment connector: once `claude.use("mcp")` resolves, it rereads the note (`vault_read`) so a
tick made since render shows, each boxed line gets approve / reject / hold / clear buttons that
call `briefing_tick` (the line carries `data-id`, `data-rev`, `data-date`), the line reads "tick
here or in Obsidian, or answer in a sweep", and one reaction box (typed, or dictated when
`claude.use("dictation")` is there) is saved with `capture_note` into the inbox. Without the
connector the page stays read-only. Connector values are shown with textContent only; the page
facts sit in `<script type="application/json" id="briefing-meta">`, every `<` escaped.

Links: a wikilink `[[path|label]]` becomes a link to the note on GitHub,
`<briefing.repo_url>/blob/<briefing.repo_branch, default main>/<path>.md`, so it opens
from inside the artifact; `repo_url` defaults to the origin remote when it is on
github.com. With neither, it becomes an `obsidian://open` link into the vault
(`briefing.obsidian_vault`, default the vault folder's name). Only the page changes:
the note keeps its wikilinks. The page title is `briefing.title` (default "Morning
Briefing"). Prints the path written.
"""
import _cli
import argparse, datetime, html, json, os, re, sys, tempfile, urllib.parse
_cli.help_guard()

import _ticks
from _gen_util import fm_block, load_config, split_note, stamp, write_if_changed
from gen_briefing import DATED, VIEW, calendar_line, dated

EARLIER = 7          # earlier briefings linked from the page's footer
SUB = "\x1f"         # joins a list item to its sub-lines between parse and render

CSS = """
/* Layout: two full-bleed bands meeting at a hairline; a calm top band (date, headline, project columns), lists below. */
:root {
  --bg: #FFFBEA; --wash: #FBF1CF; --ink: #2E2C27; --ink-soft: #6B6555; --ink-grey: #9C9580;
  --hairline: #EADFB8; --edge: #E3D6A8; --clay: #C6613F;
  --ok: #3F7D4E; --no: #B4443A; --wait: #B7832A;
  color-scheme: light;
  --serif: "Fraunces", Georgia, "Times New Roman", serif;
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
body { background: var(--bg); color: var(--ink); font-family: var(--sans); font-size: 15px; line-height: 1.55; }
.band { padding-left: max(16px, env(safe-area-inset-left, 0px)); padding-right: max(16px, env(safe-area-inset-right, 0px)); }
.band > div { max-width: 860px; margin: 0 auto; }
.top { background: var(--wash); border-bottom: 1px solid var(--edge); padding-block: 40px 32px; }
.bottom { background: var(--bg); padding-block: 32px 48px; }
.date { color: var(--ink-soft); font-size: 13px; letter-spacing: .02em; margin: 0 0 10px; }
h1 { font-family: var(--serif); font-weight: 600; font-size: 38px; line-height: 1.18; margin: 0; text-wrap: balance; max-width: 30ch; }
.rule { height: 2px; width: 56px; background: var(--clay); margin: 22px 0 26px; border-radius: 1px; }
.acts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.act { padding: 0 20px; border-left: 1px solid var(--hairline); min-width: 0; }
.act:first-child { padding-left: 0; border-left: 0; }
.act b { display: block; font-size: 14px; margin-bottom: 4px; }
.act p { margin: 0; color: var(--ink-soft); font-size: 14px; }
section { margin-top: 30px; }
section:first-child { margin-top: 0; }
h2 { font-family: var(--sans); font-size: 13px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--ink-soft); margin: 0 0 12px; }
ol { list-style: none; padding: 0; margin: 0; counter-reset: n; display: grid; gap: 14px; }
ol > li { counter-increment: n; display: grid; grid-template-columns: 26px minmax(0, 1fr); }
ol > li::before { content: counter(n); color: var(--ink-grey); font-variant-numeric: tabular-nums; font-size: 13px; padding-top: 2px; }
ol > li > div { min-width: 0; overflow-wrap: anywhere; }
li strong { color: var(--ink); font-weight: 600; }
li .rest { color: var(--ink-soft); }
li.done .rest, li.done strong { text-decoration: line-through; text-decoration-color: var(--ink-grey); }
p.note { color: var(--ink-soft); margin: 0 0 10px; max-width: 65ch; }
a { color: inherit; text-decoration: underline; text-decoration-color: var(--ink-grey); text-underline-offset: 2px; }
a:hover { text-decoration-color: var(--clay); }
a:focus-visible { outline: 2px solid var(--clay); outline-offset: 2px; }
code { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12.5px; background: var(--wash); padding: 1px 4px; border-radius: 3px; }
details > summary { cursor: pointer; list-style: none; }
details > summary::-webkit-details-marker { display: none; }
details > summary::after { content: " +"; color: var(--ink-grey); }
details[open] > summary::after { content: " \u2212"; }
summary:focus-visible { outline: 2px solid var(--clay); outline-offset: 2px; }
ul.prep { list-style: none; margin: 6px 0 0; padding: 0 0 0 12px; border-left: 2px solid var(--hairline); display: grid; gap: 4px; color: var(--ink-soft); font-size: 14px; }
ul.prep strong { color: var(--ink); font-weight: 600; }
ol.three > li > div { display: block; }
.st { display: inline-block; font-size: 12px; line-height: 1.5; padding: 0 7px; margin-right: 8px; border: 1px solid var(--hairline); border-radius: 3px; color: var(--ink-soft); white-space: nowrap; }
.st-approve, .st-reject, .st-hold { color: #fff; }
.st-approve { background: var(--ok); border-color: var(--ok); }
.st-reject { background: var(--no); border-color: var(--no); }
.st-hold { background: var(--wait); border-color: var(--wait); }
.acts-t, #reaction, .tick-msg { display: none; }
body.live .acts-t { display: inline-flex; gap: 4px; margin-left: 8px; vertical-align: middle; }
body.live #reaction { display: block; }
.tick-msg:not(:empty) { display: block; color: var(--clay); font-size: 13px; margin-top: 4px; }
button { font: inherit; font-size: 12px; color: var(--ink-soft); background: var(--bg); border: 1px solid var(--hairline); border-radius: 3px; padding: 1px 8px; cursor: pointer; }
button:hover:not(:disabled) { border-color: var(--clay); color: var(--ink); }
button[data-mark="approve"] { color: #fff; background: var(--ok); border-color: var(--ok); }
button[data-mark="reject"] { color: #fff; background: var(--no); border-color: var(--no); }
button[data-mark="hold"] { color: #fff; background: var(--wait); border-color: var(--wait); }
button[data-mark]:hover:not(:disabled) { color: #fff; filter: brightness(1.1); }
/* a ticked line: its buttons step back to coloured outlines, still clickable to change the answer */
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark] { background: transparent; }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="approve"] { color: var(--ok); }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="reject"] { color: var(--no); }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="hold"] { color: var(--wait); }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark]:hover:not(:disabled) { color: #fff; filter: none; }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="approve"]:hover:not(:disabled) { background: var(--ok); }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="reject"]:hover:not(:disabled) { background: var(--no); }
li.tick:has(.st-approve, .st-reject, .st-hold) button[data-mark="hold"]:hover:not(:disabled) { background: var(--wait); }
li.todo button[data-done] { color: #fff; background: var(--ok); border-color: var(--ok); }
li.todo.done button[data-done] { color: var(--ok); background: transparent; }
li.todo.done button[data-done]:hover:not(:disabled) { color: #fff; background: var(--ok); }
#send { color: #fff; background: var(--clay); border-color: var(--clay); padding: 3px 14px; }
#send:hover:not(:disabled) { color: #fff; filter: brightness(1.1); }
#mic { color: var(--clay); border-color: var(--clay); padding: 3px 12px; }
#mic[aria-pressed="true"] { color: #fff; background: var(--clay); }
button:disabled { opacity: .5; cursor: default; }
button:focus-visible, textarea:focus-visible { outline: 2px solid var(--clay); outline-offset: 2px; }
#reaction textarea { width: 100%; box-sizing: border-box; min-height: 90px; font: inherit; color: var(--ink); background: var(--wash); border: 1px solid var(--edge); border-radius: 4px; padding: 8px; }
#reaction .row { display: flex; gap: 8px; align-items: center; margin-top: 8px; }
#reaction-status { color: var(--ink-soft); font-size: 13px; margin: 0; }
.foot { margin-top: 12px; color: var(--ink-grey); font-size: 12px; }
section + .foot, #reaction + .foot { margin-top: 36px; }
@media (max-width: 640px) {
  h1 { font-size: 29px; }
  .acts { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .act { padding: 14px 0 0; border-left: 0; border-top: 1px solid var(--hairline); }
  .act:first-child { padding-top: 0; border-top: 0; }
}
"""


def inline(text, vault):
    """Inline markdown to HTML: wikilinks, links, bold, code. Everything else is escaped."""
    out, pos = [], 0
    rx = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]|\[([^\]]+)\]\((https?://[^)\s]+)\)|\*\*(.+?)\*\*|`([^`]+)`")
    for m in rx.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        if m.group(1):
            path, label = m.group(1).strip(), (m.group(2) or os.path.basename(m.group(1))).strip()
            uri = (vault + urllib.parse.quote(path) + ".md" if vault.startswith("https://") else
                   "obsidian://open?vault=" + urllib.parse.quote(vault) + "&file=" + urllib.parse.quote(path))
            tgt = ' target="_blank" rel="noopener"' if uri.startswith("https://") else ""
            out.append(f'<a href="{html.escape(uri)}"{tgt}>{html.escape(label)}</a>')
        elif m.group(3):
            out.append(f'<a href="{html.escape(m.group(4))}" target="_blank" rel="noopener">{html.escape(m.group(3))}</a>')
        elif m.group(5):
            out.append(f"<strong>{inline(m.group(5), vault)}</strong>")
        else:
            out.append(f"<code>{html.escape(m.group(6))}</code>")
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def parse(body):
    """(title, headline, [(section, [paragraphs], [items], [(sub, text)])], [closing lines]).

    Lines after a `---` rule in the body close the briefing (the previous briefing's
    link, the agenda reminder) and are laid out small, at the very end of the page."""
    title, headline, sections, cur, tail = "", "", [], None, None
    for raw in body.split("\n"):
        ln = raw.rstrip()
        if tail is not None:
            if ln.strip():
                tail.append(ln.strip())
        elif ln.strip() == "---":
            tail = []
        elif ln.startswith("# ") and not title:
            title = ln[2:].strip()
        elif ln.startswith("## "):
            cur = [ln[3:].strip(), [], [], []]
            sections.append(cur)
        elif ln.startswith("### ") and cur is not None:
            cur[3].append([ln[4:].strip(), ""])
        elif re.match(r"^\s*[-*] ", ln) and cur is not None:
            if re.match(r"^\s{2,}", ln) and cur[2]:
                cur[2][-1] += SUB + ln.strip()[2:]      # a sub-line: a meeting card's detail
            else:
                cur[2].append(ln.strip()[2:])
        elif ln.strip() and not ln.startswith(">") and not ln.startswith("<!--"):
            if cur is None:
                headline = (headline + " " + ln.strip()).strip()
            elif cur[3] and not cur[3][-1][1]:
                cur[3][-1][1] = ln.strip()
            else:
                cur[1].append(ln.strip())
    return title, headline, sections, tail or []


DONE_TAG = re.compile(r"\s*<!--\s*done:\s*(.+?)\s*-->\s*$")


def item(text, vault, date=""):
    """One list item; an item with sub-lines (a meeting's prep) folds open on the page. An item
    ending in `<!-- done: <ref> -->` (For you) gets a done button, shown only when the page is live."""
    text, *subs = text.split(SUB)
    ref = ""
    t = DONE_TAG.search(text)
    if t:
        ref, text = t.group(1), text[:t.start()]
    done = False
    m = re.match(r"^\[( |x|X)\]\s+(.*)$", text)
    if m:
        done, text = m.group(1) in "xX", m.group(2)
    m = re.match(r"^(\*\*.+?\*\*)\s*(.*)$", text)
    inner = f"{inline(m.group(1), vault)} <span class=\"rest\">{inline(m.group(2), vault)}</span>" if m else \
        f'<span class="rest">{inline(text, vault)}</span>'
    if subs:
        rows = "".join(f"<li>{inline(x, vault)}</li>" for x in subs)
        inner = f'<details open><summary>{inner}</summary><ul class="prep">{rows}</ul></details>'
    if ref:
        b = "reopen" if done else "done"
        inner += (f'<span class="acts-t"><button type="button" data-done="{"1" if done else ""}">{b}</button></span>'
                  '<span class="tick-msg" role="status"></span>')
        attrs = f' class="todo{" done" if done else ""}" data-ref="{html.escape(ref)}" data-date="{html.escape(date)}"'
        return f'<li{attrs}><div>{inner}</div></li>'
    cls = ' class="done"' if done else ""
    return f'<li{cls}><div>{inner}</div></li>'


TICK_STATE = {"approve": "ticked: approve", "reject": "ticked: reject", "hold": "ticked: hold", None: "not ticked"}


SERVER = "Augment Cloudflare Connector"
BUTTONS = "".join(f'<button type="button" data-mark="{m}">{m}</button>' for m in ("approve", "reject", "hold", "clear"))


def three_item(text, vault, date=""):
    """One line of Your three: its state as the note holds it, then the line as written; a boxed
    line carries its id, revision and date and four tick buttons, shown only when the page is live."""
    text = text.split(SUB)[0]                        # the owner's sub-bullets are theirs, not the page's
    t = _ticks.parse_item(text)
    if t is None:
        return item(text, vault)
    if t["boxed"] and t["mark"] not in _ticks.MARKS:
        label, cls = "unrecognised mark", "open"
    elif t["boxed"]:
        label, cls = TICK_STATE[t["verdict"]], t["verdict"] or "open"
    else:
        label, cls = _ticks.SWEEP, "sweep"
    rest = inline(t["rest"], vault)
    attrs = acts = ""
    if t["boxed"]:
        attrs = f' data-id="{html.escape(t["id"])}" data-rev="{html.escape(str(t["rev"]))}" data-date="{html.escape(date)}"'
        acts = f'<span class="acts-t">{BUTTONS}</span><span class="tick-msg" role="status"></span>'
    return (f'<li class="tick"{attrs}><div><span class="st st-{cls}">{html.escape(label)}</span>'
            f'<code>{html.escape(t["id"])} r{t["rev"]}</code> <span class="rest">{rest}</span>{acts}</div></li>')


def three_section(name, paras, items, vault, date=""):
    """The Your three section as the page lays it out, with where to answer."""
    out = [f"<section><h2>{html.escape(name)}</h2>",
           '<p class="note" id="three-where">Tick them in Obsidian, or answer in a sweep.</p>']
    out += [f'<p class="note">{inline(p, vault)}</p>' for p in paras]
    if items:
        out.append('<ol class="three">' + "".join(three_item(i, vault, date) for i in items) + "</ol>")
    out.append("</section>")
    return "\n".join(out)


REACTION = """<section id="reaction"><h2>Your reaction</h2>
<textarea id="reaction-text" aria-label="Your reaction to this briefing" placeholder="A thought on this morning's briefing"></textarea>
<div class="row"><button id="mic" type="button" hidden aria-pressed="false">dictate</button><button id="send" type="button" disabled>Send</button>
<p id="reaction-status" role="status"></p></div></section>"""

# The page's logic. Read-only until the connector answers; connector values go in with textContent only.
SCRIPT = r"""
(async () => {
  const meta = JSON.parse(document.getElementById("briefing-meta").textContent);
  const STATE = {approve: "ticked: approve", reject: "ticked: reject", hold: "ticked: hold", clear: "not ticked"};
  const BOX = {"x": "approve", "X": "approve", "-": "reject", ">": "hold", " ": "clear"};
  const lines = Array.from(document.querySelectorAll("li.tick[data-id]"));
  const text = document.getElementById("reaction-text");
  const send = document.getElementById("send");
  const mic = document.getElementById("mic");
  const status = document.getElementById("reaction-status");
  const say = (msg) => { status.textContent = msg; };
  const errMsg = (e) => (e && e.message) ? String(e.message) : "the connector did not answer";
  function setState(li, mark) {
    const st = li.querySelector(".st");
    st.textContent = STATE[mark] || "unrecognised mark";
    st.className = "st st-" + (mark && mark !== "clear" ? mark : "open");
  }
  function payloadText(r) {
    const p = r && r.payload;
    if (typeof p === "string") return p;
    if (p && Array.isArray(p.content)) return p.content.map(c => c && c.text || "").join("\n");
    if (p && typeof p.text === "string") return p.text;
    return p == null ? "" : JSON.stringify(p);
  }
  // A tool result flagged isError is a refusal, handled exactly as a rejected call.
  function checked(r) {
    if (r && (r.isError || (r.payload && r.payload.isError))) throw new Error(payloadText(r) || "the connector refused");
    return r;
  }
  // The boxed lines of Your three only (to the next "## " heading or "---"), as _ticks.py and setMark read them.
  function threeTicks(note) {
    const out = [];
    let inside = false;
    for (const raw of note.split("\n")) {
      const ln = raw.replace(/\r$/, "");
      if (inside) {
        if (ln.startsWith("## ") || ln.trim() === "---") break;
        const m = /^[-*+][ \t]+\[([^\]]*)\][ \t]+(\S+)[ \t]+r(\d+)\b/.exec(ln);
        if (m) out.push([m[1], m[2], m[3]]);
      } else if (ln.trim() === "## Your three") inside = true;
    }
    return out;
  }

  // Dictation is resolved at load, so start() runs synchronously inside the click.
  let dict = null, listening = false, micGone = false;
  claude.use("dictation").then((d) => {
    if (!d || micGone) return;
    dict = d;
    d.onPartial(({text: t}) => { if (listening) say(t ? "\u2026 " + t : "Listening\u2026"); });
    d.onFinal(({text: t}) => {
      if (!t) return;
      text.value = (text.value && !/\s$/.test(text.value) ? text.value + " " : text.value) + t;
      update(); if (listening) say("Listening\u2026");
    });
    d.onState(({state, reason}) => {
      if (state === "listening") { listening = true; mic.textContent = "stop"; mic.setAttribute("aria-pressed", "true"); }
      else if (state === "idle" || state === "stopped" || state === "error") {
        listening = false; mic.textContent = "dictate"; mic.setAttribute("aria-pressed", "false");
        if (reason === "not_granted") hideMic();
      }
    });
    mic.hidden = false;
  }).catch(() => {});
  function hideMic() { micGone = true; dict = null; mic.hidden = true; }
  mic.addEventListener("click", () => {
    if (!dict) return;
    if (listening) {
      listening = false; mic.textContent = "dictate"; mic.setAttribute("aria-pressed", "false"); say("");
      dict.stop().catch(() => {});
      return;
    }
    let p;
    try { p = dict.start(); } catch (e) { say(errMsg(e)); return; }
    listening = true; mic.textContent = "stop"; mic.setAttribute("aria-pressed", "true"); say("Listening\u2026");
    Promise.resolve(p).catch((e) => {
      listening = false; mic.textContent = "dictate"; mic.setAttribute("aria-pressed", "false");
      const code = e && (e.code || e.message);
      if (code === "not_granted") { hideMic(); say("Dictation is not allowed on this page."); }
      else if (code === "dismissed") say("");
      else say(errMsg(e));
    });
  });

  let sending = false;
  function update() { send.disabled = sending || !text.value.trim(); }
  text.addEventListener("input", update);

  let mcp = null;
  try { mcp = await claude.use("mcp"); } catch (e) { mcp = null; }
  if (!mcp) return;                                   // no connector: the page stays read-only
  const call = async (tool, input) => checked(await mcp.callTool(meta.server, tool, input));
  for (const li of lines) {
    const msg = li.querySelector(".tick-msg");
    const buttons = Array.from(li.querySelectorAll("button[data-mark]"));
    for (const b of buttons) b.addEventListener("click", async () => {
      buttons.forEach(x => { x.disabled = true; });
      msg.textContent = "";
      try {
        await call("briefing_tick", {date: li.dataset.date, id: li.dataset.id, rev: Number(li.dataset.rev), mark: b.dataset.mark});
        li.dataset.tickedSinceLoad = "1";
        setState(li, b.dataset.mark);
      } catch (e) {
        msg.textContent = errMsg(e);
      } finally {
        buttons.forEach(x => { x.disabled = false; });
      }
    });
  }

  for (const li of document.querySelectorAll("li.todo[data-ref]")) {
    const b = li.querySelector("button[data-done]"), msg = li.querySelector(".tick-msg");
    b.addEventListener("click", async () => {
      const on = !li.classList.contains("done");
      b.disabled = true; msg.textContent = "";
      try {
        await call("briefing_done", {date: li.dataset.date, ref: li.dataset.ref, done: on});
        li.classList.toggle("done", on);
        b.textContent = on ? "reopen" : "done";
      } catch (e) {
        msg.textContent = errMsg(e);
      } finally {
        b.disabled = false;
      }
    });
  }

  send.addEventListener("click", async () => {
    if (sending) return;
    const sent = text.value, body = sent.trim();
    if (!body) return;
    const now = new Date(), pad = (n) => String(n).padStart(2, "0");
    const stamp = now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate()) + " " + pad(now.getHours()) + ":" + pad(now.getMinutes());
    const day = meta.date.replace(/-/g, "");
    sending = true; update(); say("Saving\u2026");
    try {
      await call("capture_note", {
        title: "Briefing reaction " + stamp,
        body: body + "\n\nOn [[augment_wiki/view/briefings/briefing-" + day + "|the briefing of " + meta.heading + "]].",
        authorship: "person"});
      // keep whatever was typed or dictated during the save
      text.value = text.value === sent ? "" : text.value.startsWith(sent) ? text.value.slice(sent.length).trimStart() : text.value;
      say("Saved to the inbox");
    } catch (e) {
      say(errMsg(e));
    }
    sending = false; update();
  });
  document.body.classList.add("live");
  const where = document.getElementById("three-where");
  if (where) where.textContent = "Tick here or in Obsidian, or answer in a sweep.";

  // The note as it is now, so a tick made since render shows.
  try {
    const note = payloadText(await call("vault_read", {path: meta.path}));
    for (const m of threeTicks(note)) {
      const li = lines.find(l => l.dataset.id === m[1] && l.dataset.rev === m[2]);
      if (li && !li.dataset.tickedSinceLoad) setState(li, BOX[m[0]]);
    }
  } catch (e) { /* the render-time state stands */ }

})();
"""


def heading(root, path):
    """A briefing's own `# ` heading (its date), else its file name."""
    try:
        for ln in open(os.path.join(root, path), encoding="utf-8"):
            if ln.startswith("# "):
                return ln[2:].strip()
    except OSError:
        pass
    return os.path.basename(path)[:-3]


def write_index(root, files):
    """The index note: today's briefing, then every earlier one. Returns True if it changed."""
    link = lambda p: f"[[{p[:-3]}|{heading(root, p)}]]"
    lines = fm_block(type='"[[hub]]"', status='"#current"', generated_by="augment/render_briefing.py",
                     generated_at=stamp()) + [
        "# briefing", "",
        "The morning briefings, newest first, one note per briefing morning (skills/brief). Generated; do not edit by hand.", "",
        f"Latest: {link(files[0])}", ""]
    if len(files) > 1:
        lines += ["## Earlier", ""] + [f"- {link(p)}" for p in files[1:]] + [""]
    return write_if_changed(os.path.join(root, VIEW), "\n".join(lines))


def link_base(root, b):
    """Where the page's vault links point: the repository's file view on GitHub when
    `briefing.repo_url` is set or the origin remote is on github.com, so a link opens
    inside the artifact; else the Obsidian vault."""
    url = str(b.get("repo_url") or "").strip()
    if not url:
        try:
            import subprocess
            r = subprocess.run(["git", "remote", "get-url", "origin"], cwd=root, capture_output=True, text=True, timeout=10)
            m = re.match(r"^(?:https://github\.com/|git@github\.com:)([^/]+/[^/]+?)(?:\.git)?/?$", r.stdout.strip())
            url = f"https://github.com/{m.group(1)}" if m else ""
        except Exception:
            url = ""
    if url.startswith("https://"):
        return url.rstrip("/") + "/blob/" + urllib.parse.quote(str(b.get("repo_branch") or "main")) + "/"
    return str(b.get("obsidian_vault") or os.path.basename(root.rstrip("/")))


def render(root, cfg, path, files):
    b = cfg.get("briefing") or {}
    vault = link_base(root, b)
    page_title = str(b.get("title") or "Morning Briefing")
    fm, body = split_note(open(os.path.join(root, path), encoding="utf-8").read())
    title, headline, sections, tail = parse(body)
    m = re.search(r"(\d{4})(\d{2})(\d{2})\.md$", path)
    date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else ""
    acts, lists = [], []
    for name, paras, items, subs in sections:
        if subs and not acts:            # the first section with ### subsections is the project strip
            acts = subs[:3]
            rest = subs[3:]
            if rest or items:
                lists.append((name, [], [f"**{s}** {t}" for s, t in rest] + items))
            continue
        lists.append((name, paras, items + [f"**{s}** {t}" for s, t in subs]))
    out = [f"<title>{html.escape(page_title)}</title>",
           '<meta name="claude:viewport-fit-sides" content="cover">',
           '<link rel="preconnect" href="https://fonts.googleapis.com">',
           '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,600&display=swap">',
           f"<style>{CSS}</style>",
           '<header class="band top"><div>',
           f'<p class="date">{html.escape(title)}</p>',
           f"<h1>{inline(headline or title, vault)}</h1>"]
    if acts:
        out.append('<div class="rule"></div><div class="acts">')
        for s, t in acts:
            out.append(f'<div class="act"><b>{inline(s, vault)}</b><p>{inline(t, vault)}</p></div>')
        out.append("</div>")
    out.append('</div></header><main class="band bottom"><div>')
    line = calendar_line(fm.get("calendar"))       # the agenda's place, first in the note; shown even when its sections are absent
    if line:
        out.append(f'<p class="note">{html.escape(line)}</p>')
    for name, paras, items in lists:
        if not paras and not items:
            continue
        if name == _ticks.HEADING[3:]:
            out.append(three_section(name, paras, items, vault, date))
            continue
        out.append(f"<section><h2>{html.escape(name)}</h2>")
        out += [f'<p class="note">{inline(p, vault)}</p>' for p in paras]
        if items:
            out.append("<ol>" + "".join(item(i, vault, date) for i in items) + "</ol>")
        out.append("</section>")
    def when(v):
        try:
            return datetime.datetime.fromisoformat(str(v)).strftime("%-d %b %H:%M")
        except ValueError:
            return str(v)
    w = f"{when(fm.get('window_since', ''))} to {when(fm.get('window_until', ''))}"
    out.append(REACTION)                             # the reaction box sits above the footer
    out += [f'<p class="foot">{inline(t, vault)}</p>' for t in tail]
    out.append(f'<p class="foot">From the vault at {html.escape(str(fm.get("vault_commit", "")))}, covering {html.escape(w)}.</p>')
    earlier = [p for p in files if p != path][:EARLIER]
    if earlier:
        out.append('<p class="foot">Earlier briefings: ' + ", ".join(
            inline(f"[[{p[:-3]}|{heading(root, p)}]]", vault) for p in earlier) + ".</p>")
    out.append("</div></main>")
    meta = json.dumps({"date": date, "path": path, "server": SERVER, "heading": title}).replace("<", "\\u003c")
    out.append(f'<script type="application/json" id="briefing-meta">{meta}</script>')
    out.append(f"<script>{SCRIPT}</script>")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vault")
    ap.add_argument("--file", help="a dated briefing to lay out instead of the newest")
    ap.add_argument("--out")
    a = ap.parse_args()
    root = os.path.abspath(a.vault)
    files = dated(root)
    path = a.file or (files[0] if files else None)
    if not path or not os.path.exists(os.path.join(root, path)):
        print(f"REFUSED: no briefing in {DATED}/; write one first (skills/brief)")
        sys.exit(1)
    out = a.out or os.path.join(tempfile.gettempdir(), "augment-scratch", "briefing.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8", newline="\n").write(render(root, load_config(root), path, files))
    changed = write_index(root, files)
    print(out)
    print(f"index {VIEW} {'rewritten' if changed else 'unchanged'}, {len(files)} briefing(s)")


if __name__ == "__main__":
    main()
