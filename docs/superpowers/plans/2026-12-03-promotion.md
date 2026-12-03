# Promotion to aa Implementation Plan

> **For agentic workers:** implement task by task, one subagent per task on the model named in its header; the controller reviews each task's diff and test run before the next starts. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A `promote` skill and its scripts that turn chosen augment items into aa cards proposed by merge request, recorded both ways (`origin` in aa, a `promotion` ledger kind in augment), re-promoted on change, never overwriting an aa change unseen, with drift and candidates offered as prepared decisions.

**Architecture:** Scripts decide and record (hash, plan, check, record, status, link, view); the skill drafts, runs the content check with mdh and pushes the MR. aa gets one MR documenting and validating `origin`. Integration with Project 3's queue and night plan waits until Project 3 is merged into `main` (Phase B).

**Tech Stack:** Python 3.9 to 3.13 (stdlib plus PyYAML), pytest; TypeScript connector, vitest (ledger kind parity only); aa: Python 3.10+, unittest.

**Spec:** `docs/superpowers/specs/2026-12-03-promotion-design.md` (approved by mdh 2026-12-03). Read it before any task; § and decision numbers refer to it.

**Model per task:** named in each header; reviews one tier up; final whole-branch review on Opus.

## Global Constraints

- Every write of vault state goes through `scripts/ledger.py`; promotion lines only through `scripts/promote_record.py`. The ledger is append-only.
- Python 3.9 compatible in augment; no new third-party dependency; `_cli` conventions (vault first, `-h` prints the docstring).
- Public repository: synthetic test content only; no vault content, no aa content (tests build a synthetic aa clone as a local git repo).
- Never run aa's `build_digest.py` from promotion code.
- Office number format in any example text: 1.000, 2,5, m², m³.
- Branch `claude/promotion-to-aa`; never push to `main` of either repository; aa changes only on a new aa branch with an MR (Task 10).
- Run with `python3 -m pytest tests -q`; `python3 scripts/self_check.py` prints `OK`.

## Review Focus

1. **The night's own rewrites are not drift:** a harvest adding a Decisions line, a links rewrite, a `seen` bump leave the identity and concept hashes unchanged (Task 2).
2. **Promotion's own aa edits are not "aa changed":** a decision promotion touching `PROJECT.md` refreshes the identity pair's `aa_blob` (Tasks 3, 5).
3. **Nothing is pushed with an unanswered check finding** (Task 8, skill text test).
4. **Moves:** a renamed wiki note and a memory card whose type changed are followed, not lost and not guessed (Task 5).
5. **Ledger parity:** Python and connector infer the same kind for a promotion line; a malformed one is refused on both (Task 1).

---

## Phase A: independent of Project 3

### Task 1: Ledger kind `promotion`

**Model:** Sonnet, high effort.

**Files:**
- Modify: `schema/write-profile.json` (new kind `promotion`), `schema/history-entry.json` (read schema accepts it), `scripts/ledger.py` (`infer_kind`: `kind == "promotion"` before the id fallback), `connector/src/profile.ts` (`inferKind` mirror), `scripts/compact_index.py` (skip promotion lines like run markers)
- Test: `tests/test_ledger.py` (extend), `tests/test_compact_index.py` (extend), `connector/test/` (parity case)

**Interfaces:**
- Produces: a valid line `{"id": "promotion:<aa path>#<item key>", "kind": "promotion", "item": str, "aa_path": str, "item_hash": 8-hex|"" , "vault_commit": str, "aa_blob": str, "mr": str, "mr_iid": count, "state": enum, "lang": str, "check": object, "date": date}`; `state` ∈ queued, proposed, merged, closed, held, declined, linked, moved; `item_hash` may be empty only when `state` is linked (a `when` rule); `ledger.promotion_state(vault) -> dict[id, entry]` (last line per id, promotion lines only).

- [ ] **Step 1: Tests:** valid line accepted; unknown key refused; empty hash refused unless linked; 9-hex hash refused; `infer_kind` returns `promotion`; compaction leaves promotion lines out of `index.jsonl`; `promotion_state` keeps the last line per id; connector parity case.
- [ ] **Step 2:** Run, FAIL. **Step 3:** Implement. **Step 4:** Run, PASS; `cd connector && npm test`.
- [ ] **Step 5: Commit** `FEAT: ledger kind promotion`.

### Task 2: `promote_hash.py`

**Model:** Sonnet, medium effort.

**Files:** Create `scripts/promote_hash.py`; Test `tests/test_promote_hash.py`.

**Interfaces:** `item_hash(path, kind) -> str` (8 hex, sha256 of normalised text) for kind ∈ concept, identity, memory; `decision_lines(entity_path) -> list[dict(date, source, text, key)]` parsing `## Decisions` lines (`- YYYY-MM-DD, <area>: <text> [[<source>]]`); `decision_key(date, source, text) -> str` = `<date>|<source>|<hash8 of normalised text>`. CLI: `promote_hash.py <vault> <path> [--kind K] [--decisions]`.

- [ ] **Step 1: Tests:** concept hash ignores `## Links` and frontmatter; identity hash ignores `## Decisions` and `## Links`; memory hash covers title, summary, body and ignores `seen` and other counters; normalisation (trailing spaces, CRLF, NFC) stable; decision parsing on a synthetic entity; key changes when the text changes, not when other lines are added.
- [ ] **Step 2–4:** FAIL, implement (reuse `hash_source.body_lines` where it fits), PASS.
- [ ] **Step 5: Commit** `FEAT: promote_hash.py, hashes of the promoted substance`.

### Task 3: `promote_record.py`, the one writer

**Model:** Sonnet, high effort. Depends on Task 1.

**Files:** Create `scripts/promote_record.py`; Test `tests/test_promote_record.py`.

**Interfaces:** subcommands `queue|hold|decline|propose|merged|closed|link|move <vault> --item P --aa-path A [--key K] [--hash H] [--commit C] [--blob B] [--mr URL --mr-iid N] [--lang L] [--check JSON] [--to NEWPATH]`, each appending one validated line through `ledger.py`; `refresh-blob <vault> --aa-path A --blob B` appends a line for every pair on that aa path (Review Focus 2). Exit 0 written, 2 refused (validation), 3 illegal transition (e.g. `merged` on a `declined` pair). `hold --hash` stores the held version so the same version is not offered again.

- [ ] **Step 1: Tests:** each subcommand writes one valid line; illegal transitions exit 3 and write nothing; `refresh-blob` covers all pairs of one aa path; `move` keeps history (old id gets `moved`, new id gets the carried state).
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote_record.py`.

### Task 4: `promote_check.py`, the pattern floor

**Model:** Sonnet, medium effort.

**Files:** Create `scripts/promote_check.py`, `tests/fixtures/promote/check/*.md` (synthetic); Test `tests/test_promote_check.py`.

**Interfaces:** `check(paths, person_names=()) -> list[dict(file, line, cls, text, why)]`; classes: email, phone, iban, address, national-id, birth-date, amount (only with a client, project or firm name in the same sentence: decision 14), dispute, person-name, opinion. CLI `promote_check.py <file…> [--vault V] [--json]` (with `--vault`, person names from wiki entities of kind person). Exit 0 always (it flags, it does not decide).

- [ ] **Step 1: Tests:** each class found in NL, FR and EN; `1.000`, `2,5 m²`, dates and SfB codes not read as phones; fee vocabulary alone not flagged, an amount next to a firm name flagged; frontmatter `basis` and `origin` lines checked too.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote_check.py`.

### Task 5: `promote_plan.py`

**Model:** Opus, high effort. Depends on Tasks 1–3.

**Files:** Create `scripts/promote_plan.py`, `tests/promote_aa.py` (helper building a synthetic aa clone: bare origin, `aa_memory/` domain folders, one card, git history); Test `tests/test_promote_plan.py`.

**Interfaces:** `plan(vault, items, aa_clone) -> list[dict]` per (item, aa file): `status` ∈ new, update, unchanged, aa-changed, aa-superseded, aa-missing, mr-open, item-missing, decision-changed; `aa_path`, `record` (current state or None), `item_hash_now`, `augment_diff` (git diff of the item since `vault_commit`), `aa_diff` (since `aa_blob`, for aa-changed). Items: a wiki path, a memory card path, or `<entity path>#decisions`. Read-only; never fetches unless `--fetch` (then `git fetch origin main` in the clone). Follows renames through the ledger's rename lines and memory cards by slug across type folders, reporting a `move` to record (the skill calls `promote_record.py move`).

- [ ] **Step 1: Tests:** one per status; a decision promotion updating `PROJECT.md` then planning the identity pair gives `unchanged`, not `aa-changed` (after `refresh-blob`); a renamed wiki note and a retyped memory card are followed; an unknown item reported, never guessed; a decision line whose text changed reports `decision-changed` with the same-date candidates.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote_plan.py`.

### Task 6: `promote_status.py` (merge state and drift)

**Model:** Sonnet, high effort. Depends on Tasks 1–3, 5.

**Files:** Create `scripts/promote_status.py`; Test `tests/test_promote_status.py`.

**Interfaces:** `status(vault, aa_clone=None, api=None) -> dict(merged=[...], closed=[...], still_open=[...], drift=[...], unreachable=str|None)`. Merge state: a `proposed` pair is merged when the aa file on `origin/main` carries its `origin` hash; closed when the GitLab API (`/projects/architectesassoc%2Faa/merge_requests/<iid>`, read through `urllib` with the session's proxy, injectable for tests) says closed. Writes transitions through `promote_record.py` unless `--dry-run`. Drift: `merged` pairs whose item hash now differs and which are not held at this hash. aa unreachable or no clone: merge part skipped with one line; drift still computed. `--json`.

- [ ] **Step 1: Tests:** merged, closed, still open, unreachable (no network: the API stub raises), drift found, held-at-this-hash not re-offered, linked pairs not drift.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote_status.py`.

### Task 7: The promotions view

**Model:** Haiku, medium effort. Depends on Task 1.

**Files:** Create `scripts/gen_promotions_view.py` (or extend the existing view generator if one owns all views: check `scripts/gen_*.py`); Modify `reference/views-and-hubs.md` ("Three are defined" → four, with this view's definition), the hub index generator so the view is listed, `skills/dream` phase that regenerates views (only the command list); Test `tests/test_promotions_view.py`.

- [ ] **Step 1: Tests:** written when empty; one line per pair with item, aa path, state, date, drift flag; `type: "[[hub]]"`.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promotions view`.

### Task 8: The `promote` skill

**Model:** Opus, high effort. Depends on Tasks 2–7.

**Files:** Create `skills/promote/SKILL.md` (< 7000 bytes; description ≤ 300 characters, triggers first: "promote to aa", "naar aa", "promouvoir vers aa", "office memory", "kantoorgeheugen"), `skills/promote/references/procedure.md` (§4 steps in full), `references/check.md` (§5 review and how to present findings), `references/mr-description.md` (§8), `references/link.md` (§9); Modify `schema/config.json` (`promote.aa_clone`, `promote.projects` with code, phase, status), the skill dispatcher's routing and `reference/skills.md`, `README.md` (skills list), `tests/test_skill_text.py`.

**Content musts (tested where textual):** reads aa's `write/SKILL.md`, `references/cards.md`, `project-folder.md` from the clone each run; asks for the aa project code, `phase` and `status` at a project's first promotion; asks the language per promotion (decision 4); `basis` per decisions 3, 11, 13, asks who when unknown; never pushes while a check finding is unanswered; stops on aa-changed and shows both diffs (decision 9); never runs `build_digest.py`; Python ≥ 3.10 check before aa's scripts, else rely on CI and say so; MR via push options, IID kept, reported only from the push output; refresh-blob after every push; checks MR !6 state and warns while open; prose cards excluded from linking; no argument → start from `queued` records.

- [ ] **Step 1: Tests (skill text):** every command named exists; the musts above present; size targets; description length.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote skill`.

### Task 9: `promote_link.py`

**Model:** Sonnet, medium effort. Depends on Tasks 1, 2, 3.

**Files:** Create `scripts/promote_link.py`; Test `tests/test_promote_link.py`.

**Interfaces:** `propose_links(vault, aa_clone) -> list[dict(aa_path, item, reason, score)]`: aa cards whose `basis` names a vault note or vault memory cards, then title/keyword overlap (`vault_query.query` when present, else a token overlap fallback, since Project 3's query script may not be on this branch yet; memory cards via `memory_search`); skips `prose-*` cards; writes nothing. `--json`.

- [ ] **Step 1: Tests:** basis match ranks first; prose cards skipped; no pair proposed twice; nothing written.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promote_link.py`.

### Task 10: aa merge request for `origin`

**Model:** Sonnet, medium effort. Independent.

**Repository:** aa clone, new branch `promotion/origin-key` from `origin/main`.

**Files:** `aa_plugin/skills/write/references/cards.md` (document optional `origin`: written by promotion from mdh's augment vault; keep it when editing), `aa_plugin/scripts/validate.py` (when present, `origin` matches `augment <path> @ <8 hex>` items separated by `; `; new rule code after the last), `aa_plugin/tests/test_validate.py`, `aa_plugin/.claude-plugin/plugin.json` (version bump per CONTRIBUTING), `aa_plugin/CHANGELOG.md`; `aa_plugin/rules/access.md` only if the Writing section must name git push options; digest and packs refreshed as `aa_plugin/docs/PLUGINS.md` requires for a core bump.

- [ ] **Step 1:** Tests (valid, malformed, absent). **Step 2–4:** FAIL, implement, `python3 -m unittest discover -s aa_plugin/tests`, `validate.py`, `build_index.py --check` PASS.
- [ ] **Step 5:** Commit; push with `-o merge_request.create -o merge_request.target=main -o merge_request.title="Document and validate the origin key (augment promotion)"`; description says it is Project 4's counterpart and independent of MR !6. Report the MR link only from the push output. mdh merges.

---

## Phase B: after Project 3 is merged into `main`

Start only when `origin/main` contains Project 3 (`scripts/sweep_queue.py` and `scripts/night_plan.py` exist). Rebase `claude/promotion-to-aa` onto `main` first.

### Task 11: Queue, night and sweep integration

**Model:** Sonnet, high effort.

**Files:** Modify `scripts/ledger.py` (`QUEUE_TYPES` + `PR`, not a gate), `scripts/conformance.py` (its type list), the allowed-scripts list of Project 3's queue command (add `promote_record`), `scripts/night_plan.py` (script phase `promote-status`: drift always, merge state when the clone and credentials exist), `scripts/promote_status.py` (`--queue`: adds drift items through `sweep_queue.py add` with recommendation, `on-approve: promote_record.py queue …`, `on-reject: promote_record.py hold … --hash <now>`, signals; weekly cap of 3 promotion items, drift first), `skills/dream/references/phase-8-*.md` (candidates within the cap, sources per §7, `on-reject` = `promote_record.py decline`), `skills/sweep` health section (proposed/queued > 14 days, held drift, superseded aa cards), `tests/`.

- [ ] **Step 1: Tests:** cap respected across drift and candidates; a declined candidate never re-offered; approve writes `queued`; night plan runs `promote-status` and skips its merge part cleanly without credentials.
- [ ] **Step 2–4.** **Step 5: Commit** `FEAT: promotion items in the queue, the night and the sweep`.

### Task 12: Release and rehearsal

**Model:** Opus, high effort (final whole-branch review first).

- [ ] Whole-branch review against the spec and Review Focus; fix findings.
- [ ] `CHANGELOG.md`, plugin version (`YYYY.M.D[-revX]`), `scripts/release_check.py`, routing evals for `promote` (`evals/`), connector redeploy note.
- [ ] Rehearsal with mdh (design §Testing): a clone of the vault, one linked pair promoted, one decision on a mapped project, one aa-changed stop; the rehearsal MR is closed by mdh, not merged.
- [ ] Hand the branch to mdh for merge; do not merge.
