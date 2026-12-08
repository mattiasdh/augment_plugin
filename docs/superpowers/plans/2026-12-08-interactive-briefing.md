# Interactive Briefing Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The published morning-briefing page lets the owner tick the "Your three" lines and leave one written or dictated reaction, both landing in the vault through the Augment connector.

**Architecture:** A new connector tool, `briefing_tick`, is the only write the connector allows under `augment_wiki/`: it sets the box of one tick line in one dated briefing note, nothing else. `render_briefing.py` lays the page out as before and adds tick buttons and one reaction box (with dictation) that call the viewer's connector through the page's `mcp` capability; a reaction is saved with the existing `capture_note` (authorship `person`) into the inbox. Without the capability (outside claude.ai, or not granted) the page stays exactly today's read-only page.

**Tech Stack:** Connector: TypeScript on Cloudflare Workers, vitest. Renderer: Python 3 (stdlib), pytest. Page: plain JS against the Claude artifact runtime (`claude.use("mcp")`, `claude.use("dictation")`, contract 0.2.107).

**Spec:** this plan carries it (section "Spec" below); it was decided in conversation on 2026-12-08: option A, one reaction box at the bottom with dictation, the connector may write briefing ticks into dated briefings only.

## Spec

1. Each boxed line of `## Your three` gets three buttons, approve / reject / hold, plus clear. A click writes the box mark (`[x]`, `[-]`, `[>]`, `[ ]`) of that line in `augment_wiki/view/briefings/briefing-YYYYMMDD.md`, exactly as a tick made in Obsidian, so `apply_ticks.py` needs no change.
2. Sweep-only lines (no box, `· answer in a sweep`) get no buttons.
3. A tick carries the revision the page showed; the connector refuses it when the note's line carries another revision or id, so a tick never lands on a changed item.
4. One reaction box at the bottom of the page: free text, a microphone button for dictation, a Send button. Send saves one inbox note through `capture_note` (authorship `person`), titled `Briefing reaction YYYY-MM-DD HH:MM`, its body the text plus a wikilink to the briefing note.
5. The connector's only new write right is (1): no other path under `augment_wiki/` becomes writable, and `vault_write` / `vault_edit` keep refusing wiki notes, briefings included.
6. With no `mcp` capability the page is today's read-only page; with no `dictation` the mic button is hidden and typing still works.

## Global Constraints

- Tick grammar is `scripts/_ticks.py` verbatim: line `- [<mark>] <ID> r<rev> · ...` at column 0 inside `## Your three`; marks `x`/`X` approve, `-` reject, `>` hold, ` ` none.
- Briefing path regex: `^augment_wiki/view/briefings/briefing-\d{8}\.md$`. Nothing else under `augment_wiki/` is written.
- Commits by the connector carry its usual `Assisted-by:` trailer (as `commitFresh` already does).
- Connector values reach the page as data: set with `textContent`, never `innerHTML`.
- `brief/SKILL.md` stays under 7000 bytes (`tests/test_skill_text.py::test_size_targets`).
- Commit trailer for the plugin repo: `Co-Authored-By` line as the session gives it; never a model identifier in code or docs.
- Connector display name in the page declaration: the name the owner's claude.ai shows for the connector (in this session's tool names, `Augment_Cloudflare_Connector`, i.e. `Augment Cloudflare Connector`); Task 3 checks it against `listTools()` live before claiming success.

## Review Focus

1. The owner edited the line in Obsidian (a note after it, a different mark) before clicking: the tick replaces only the box, the rest of the line and the owner's sub-bullets stay byte for byte. Test in Task 1.
2. Two clicks in quick succession (approve, then hold): the second wins and the file holds one mark; a moved head is retried by `commitFresh`. Test in Task 1 (sequential calls).
3. The same item id appears twice in the note (owner copied a line elsewhere, or indented): only the column-0 line inside `## Your three` is touched; an id outside the section is never written. Test in Task 1.
4. A briefing file that does not exist (a weekend date, a typo): refused with "no briefing for <date>", nothing created. Test in Task 1.
5. Reaction text that is empty or only whitespace, or contains `<script>`: Send is disabled for empty text; markup is stored as plain text and never rendered as HTML on the page. Test in Task 2 (renderer escapes; JS uses textContent; button disabled state in markup).

---

### Task 1: Connector tool `briefing_tick` (model: opus)

**Files:**
- Create: `connector/src/briefing.ts`
- Modify: `connector/src/mcp.ts` (register the tool next to `source_callout`)
- Test: `connector/test/briefing.test.ts`

**Interfaces:**
- Produces: MCP tool `briefing_tick` with input `{ date: string /* YYYY-MM-DD or YYYYMMDD */, id: string, rev: number, mark: "approve" | "reject" | "hold" | "clear" }`, returning a one-line confirmation string `ticked <id> r<rev> <mark> in <path>`.
- Produces: `export async function tick(repo: Repo, a: { date: string; id: string; rev: number; mark: string }, by: string): Promise<string>` in `briefing.ts`; `export function setMark(text: string, id: string, rev: number, mark: string): string` (pure, throws `Refused`).

- [ ] **Step 1: Write the failing tests** in `connector/test/briefing.test.ts`, using `FakeRepo` from `test/fake.ts` with a note at `augment_wiki/view/briefings/briefing-20261208.md` holding the three lines of the 8 Dec briefing (one boxed `- [ ] Q-261206-2 r2 · ...`, two sweep-only):
  - `setMark(note, "Q-261206-2", 2, "approve")` changes `- [ ] Q-261206-2 r2` to `- [x] Q-261206-2 r2` and nothing else (`diff` of lines = exactly one).
  - `reject` → `[-]`, `hold` → `[>]`, `clear` → `[ ]`; a line already `[x]` then `hold` → `[>]` (Review Focus 2).
  - Owner text after the line and an indented sub-bullet under it are kept byte for byte (Review Focus 1).
  - Refused: rev 3 ("Q-261206-2 is at r2 in the note, the page showed r3: reload the page"); a sweep-only id ("answer in a sweep"); an id absent from the section; the same id at column 0 outside `## Your three` is not touched (Review Focus 3).
  - `tick(repo, {date: "2026-12-12", ...})` refuses "no briefing for 2026-12-12" and writes nothing (Review Focus 4); `date: "../x"` refuses.
  - `tick` on the fixture commits one change to exactly that path.
  - `w.edit` and `w.write` on `augment_wiki/view/briefings/briefing-20261208.md` still refuse (Spec 5).

- [ ] **Step 2: Run to verify they fail**
Run: `cd connector && npx vitest run test/briefing.test.ts`
Expected: FAIL, cannot resolve `../src/briefing`.

- [ ] **Step 3: Implement `setMark` and `tick` in `connector/src/briefing.ts`**, and register `briefing_tick` in `mcp.ts` (description: "Tick one line of Your three in a dated morning briefing, as the owner would in Obsidian: approve, reject, hold or clear. Only the box of that line changes; the line must carry the id and revision the page showed."). Port the column-0 bullet and box regexes from `scripts/_ticks.py`; section ends at the next `## ` heading or `---`. Use `commitFresh` (export it from `write.ts` if needed) for the one-file commit, message `TICK: <id> r<rev> <mark> in briefing-YYYYMMDD`.

- [ ] **Step 4: Run the connector suite**
Run: `cd connector && npm run typecheck && npm test`
Expected: all pass.

- [ ] **Step 5: Cross-check with Python**: add one test that runs `python3 -c` with `_ticks.parse_item` on the line `setMark` produced and asserts the parsed mark is `approve` (skip when python is absent, as `write.test.ts` does). Run the suite again; commit.

```bash
git add connector/src/briefing.ts connector/src/mcp.ts connector/test/briefing.test.ts
git commit -m "FEAT: connector briefing_tick writes one box of Your three in a dated briefing, and nothing else under augment_wiki/"
```

### Task 2: Interactive page in `render_briefing.py` (model: opus)

**Files:**
- Modify: `scripts/render_briefing.py` (`three_item`, `three_section`, `render`, module docstring "The page never writes a tick")
- Test: `tests/test_briefing_daily.py` (or new `tests/test_briefing_page.py` using the same `write_briefing` / `page` helpers)

**Interfaces:**
- Consumes: Task 1's tool `briefing_tick` and its input names; existing connector tools `capture_note` (`title`, `body`, `authorship`) and `vault_read` (`path`).
- Produces: page markup contract used by Task 3's declaration: each boxed tick `<li>` carries `data-id`, `data-rev`, `data-date` (YYYY-MM-DD) and four `<button data-mark="approve|reject|hold|clear">`; one `<section id="reaction">` with `<textarea>`, `<button id="mic" hidden>`, `<button id="send" disabled>`, `<p id="reaction-status">`; one inline `<script>` holding the logic, and a JSON block `<script type="application/json" id="briefing-meta">{"date": ..., "path": ..., "server": ...}</script>` with every `<` written as `<`.

- [ ] **Step 1: Write the failing tests** (Python, on the rendered HTML of the fixture briefing with one boxed and one sweep-only line):
  - the boxed line's `<li>` has `data-id="Q-261206-2" data-rev="2" data-date="2026-12-08"` and four buttons with those `data-mark` values; the sweep-only line has none.
  - the page holds exactly one `id="reaction"` section, a textarea, `id="mic"` with `hidden`, `id="send"` with `disabled`.
  - `briefing-meta` parses as JSON with `path == "augment_wiki/view/briefings/briefing-20261208.md"` and the connector server name.
  - a line text containing `<script>alert(1)</script>` appears escaped (`&lt;script&gt;`) (Review Focus 5).
  - the inline script contains `claude.use("mcp")`, `claude.use("dictation")`, `briefing_tick`, `capture_note`, and no `innerHTML`.

- [ ] **Step 2: Run to verify they fail**
Run: `python3 -m pytest -q tests/test_briefing_page.py`
Expected: FAIL on the missing `data-id`.

- [ ] **Step 3: Implement.** The script, in order: render nothing interactive until `await claude.use("mcp")` resolves non-null (buttons and reaction section stay hidden by a `.live` class on `<body>` until then); on load call `vault_read` for the briefing path and set each line's state label from its box (so a tick made since render shows); a button click calls `briefing_tick` and on success updates the label, on a `tool_error` shows the connector's message in that line with `textContent`; Send calls `capture_note` with title `Briefing reaction YYYY-MM-DD HH:MM` (local time) and body `text + "\n\nOn [[augment_wiki/view/briefings/briefing-YYYYMMDD|the briefing of <heading date>]]."`, then clears the box and shows "Saved to the inbox"; Send is enabled only when the trimmed text is non-empty. Dictation: if `claude.use("dictation")` is non-null, unhide `#mic`; click calls `d.start()` synchronously from the handler, `onFinal` appends text, `onPartial` shows a live guess in `#reaction-status`, a second click calls `d.stop()`; `not_granted` hides the mic for the session. The read-only wording "tick them in Obsidian, or answer in a sweep" becomes "tick here or in Obsidian, or answer in a sweep" only when live. Update the module docstring.

- [ ] **Step 4: Run tests**
Run: `python3 -m pytest -q tests`
Expected: all pass (833 + new).

- [ ] **Step 5: Commit**

```bash
git add scripts/render_briefing.py tests/test_briefing_page.py
git commit -m "FEAT: the briefing page ticks Your three and takes one reaction (typed or dictated) through the connector, read-only without it"
```

### Task 3: Skill text, declaration, release notes, and live check (model: sonnet, medium effort; live check by the conductor)

**Files:**
- Modify: `skills/brief/SKILL.md` (step 5), `skills/dream/references/phase-9-brief.md`, `rules/surfaces.md` (connector column: `briefing_tick`), `connector/README.md` (tool list), `docs/scheduling.md` (page paragraph), `CHANGELOG.md` (Unreleased)
- Test: `tests/test_skill_text.py`

**Interfaces:**
- Consumes: Task 1 tool name, Task 2 `briefing-meta.server` value.
- Produces: the page declaration, stated once in `skills/brief/SKILL.md`: `capabilities: {mcp: {servers: [{server: "<connector display name>", tools: ["vault_read", "briefing_tick", "capture_note"]}]}, dictation: {}}`, declared with `declare_capabilities` before the first publish of the interactive page, and checked with `read_declaration` on later publishes (declare again only when it differs).

- [ ] **Step 1: Write the failing test** `test_brief_declares_the_interactive_page`: `skills/brief/SKILL.md` contains `briefing_tick`, `capture_note`, `dictation`, `declare_capabilities`; `rules/surfaces.md` contains `briefing_tick`; existing size test still enforces < 7000 bytes.
- [ ] **Step 2: Run it**: `python3 -m pytest -q tests/test_skill_text.py` — FAIL.
- [ ] **Step 3: Edit the texts** (brief step 5: declare, then publish; never declare for a page that has none of these tools available; surfaces.md: the connector writes one box per call in dated briefings only). Add the CHANGELOG entry, including the owner's deploy step (`cd connector && npm run deploy`).
- [ ] **Step 4: Run the full suite**: `python3 -m pytest -q tests && (cd connector && npm run typecheck && npm test)` — all pass. Commit.
- [ ] **Step 5: Live check (conductor, after the owner deploys the connector):** declare the capabilities on artifact `cf15228a-c3f0-4de7-83b1-e71019ffa8f6`, publish today's page rendered by the new script, and confirm in the page that `listTools()` lists `briefing_tick`; tick then clear one line and confirm the vault commit pair on `main`; send one test reaction only with the owner's agreement. Report what was and was not verified.

## Self-review notes

- Spec 1–6 map to Tasks 1 (1, 3, 5), 2 (1, 2, 4, 6), 3 (declaration, docs). Apply_ticks is untouched by design.
- Names used across tasks: `briefing_tick`, `capture_note`, `vault_read`, `briefing-meta`, `data-id/data-rev/data-date/data-mark`: consistent.
- Open risk named, not hidden: the connector's display name in the declaration must match the owner's claude.ai; Task 3 step 5 verifies it live.
