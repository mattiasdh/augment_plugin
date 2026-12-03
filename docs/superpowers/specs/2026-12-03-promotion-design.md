# Promotion to aa: a repeating, checked, one-way sync from the vault to the office memory

Date: 2026-12-03. Owner: mdh. Status: draft, awaiting mdh's approval. Project 4 of 4 (reliability, rules alignment, cost and speed, promotion to aa). Builds on Project 1 (every vault state write through `scripts/ledger.py`) and fits Project 3 (conducted night, prepared decisions in the sweep queue, three tickable actions in the briefing, `verify` renamed `sweep`, `vault_query.py`). Project 3 is being built on another branch; this design names its commands by their new names (`sweep_queue.py`, `sweep_close.py`) and depends on its prepared-decision lines (Project 3 design §3).

## Intent

mdh works on office matters in augment first. When an item is ready, it should reach aa, the office memory colleagues read, as an aa card proposed by merge request. Today that happens by hand: office conventions exist twice, as augment memory cards or wiki notes and as aa cards on the same subjects (spreadsheet conventions, SfB IDs, métré structure, draw.io organigrams, RACI tables, deliverables matrix), linked only by a free-text `basis` such as `aa+ vault note "…", 2026-11-24`. Nothing records which augment version an aa card reflects, so later work in augment does not reach aa, and nobody can tell whether the two have drifted.

## Decided by mdh

From the programme conversation (2026-12-03) and this design's questions (2026-12-03):

1. **Work happens in augment; aa receives it when mdh judges it ready.** Promotion is a repeating one-direction sync augment → aa, not a one-off move: later work on a promoted item lands in augment first and is promoted again.
2. **Two kinds of content are promotable:** (a) project knowledge, wiki notes and project decisions; (b) conventions, which may be developed internally, drawn from sources but adapted to office methods and standards, becoming aa convention cards whose `basis` names what they were drawn from (a partner's recorded position counts as a decision when the basis names who, in what role and when: aa MR !6, open at the time of writing).
3. **Sources: basis reference only.** An aa card names its source in `basis` (the meeting or document, its date, who took the decision, in what role). Source files and excerpts are not copied into aa. This keeps aa's rule that documents and minutes stay on the office server (`aa_plugin/skills/write/references/project-folder.md`) and means "nothing unsourced" holds in aa through `basis`, as for every card written there today. *Consequence named:* a colleague cannot verify a promoted claim without the server file; the card's `basis` must therefore be specific enough to find it.
4. **Language: asked per promotion.** Each promotion proposes a language for the aa card (the language of the source it rests on) and mdh confirms or overrides in the pre-MR check. `keywords` stay NL, FR and EN as aa requires.
5. **aa changes only by merge request, merged by mdh.**
6. **mdh decides what is ready; Claude may suggest candidates** as prepared decisions in the sweep queue.
7. **A pre-MR content check:** before an MR opens, the promotion lists what the drafted card and its `basis` hold that may not belong in aa (aa is in the office's GDPR Art. 30 register); mdh strips or excludes before anything is pushed.
8. **Origin on both sides:** the aa card carries where it came from in augment and which version; augment records the aa path. A later promotion sends only what changed, through the same check, as a new MR.
9. **When the aa card changed since the last promotion** (someone else's merged edit), promotion stops for that card and shows the aa change next to mdh's; mdh decides in the session (fold the aa change into the update, or drop the update). Nothing flows back into augment automatically.
10. **The night keeps compiling promoted items as today and flags drift:** when a promoted item changes after its last promotion, the night queues a "promote the update?" prepared decision. augment stays the one place work happens.
11. **Approach A: augment owns promotion.** A new augment skill `promote` with its scripts works in a local clone of aa and pushes a branch with merge-request push options. aa's own format references are read at run time and never copied. aa receives one small MR documenting the `origin` key.

Not confirmed by mdh, therefore not in this design: colleague edits flowing back into augment as notes.

## Goals

1. A promotion turns a chosen augment item into a valid aa card (or project folder files), checked, in the confirmed language, on a branch with an MR whose description says what was promoted, from which version, and what the check removed.
2. Every promoted item is traceable both ways: aa card → augment path and version; augment item → aa path, MR and state.
3. A re-promotion sends only what changed since the last promoted version, and never overwrites an aa change it has not shown mdh.
4. The night notices drift and offers re-promotion; the sweep and the briefing can carry promotion candidates; neither ever opens an MR on its own.
5. The existing hand-promoted pairs are linked once, so they enter the sync instead of drifting.

## Non-goals

- Copying source files or source excerpts into aa (decided: basis only).
- Sync aa → augment, or colleague edits returning as notes.
- Changing aa's card format beyond documenting `origin`; changing aa's `write`, `store` or rules.
- Promoting from surfaces without a clone and a shell (Desktop Chat, the connector, Tier 2): promotion runs in a Claude Code session, as process and dream do.
- Merging MRs, or any automatic MR from the nightly routine.
- Promoting augment's own method (skills, memory cards about Claude's tools that only matter because Claude does the work): aa's add-ons have their own lessons cards and that path stays manual.

## Anti-goals (failure even if it technically works)

- An MR opened before mdh saw the content check, or with a flagged item mdh did not clear.
- A re-promotion that silently overwrites a colleague's merged change.
- An aa card whose `basis` does not let a colleague find the decision or document (no date, no who).
- Personal data, fees, contract disputes, third-party opinions or private contact details reaching aa because the check was pattern-only.
- A promoted card that copies aa's format wrongly because augment carried its own stale copy of the format.
- Candidate suggestions that become noise: the same declined item proposed again, or more than a handful per week.
- Rubber-stamping by construction: a Claude-drafted card merged unchanged without the MR saying so.

## Constraints

- augment: append-only ledger through `ledger.py` and new kinds declared in `schema/write-profile.json`; Python 3.9 to 3.13, stdlib plus PyYAML; `_cli` conventions; public repository, so no vault content in tests, docs or evals.
- aa: private, UNLICENSED; CI runs `validate.py`, `build_index.py --check` and unit tests on every MR; changes to `aa_plugin/` need a version bump and CHANGELOG entry; `aa_memory/` changes do not. Cards follow `aa_plugin/skills/write/references/cards.md` and `project-folder.md`; aa's `cognition.md` has a 1.200-word cap enforced by a test (this design adds nothing to it).
- aa's writing rules apply to promoted text: professional contacts by name, firm and role only; no private personal data; no client dossiers; nothing from JD domains 60 and 90.
- Office number format in every card: 1.000, 2,5, m², m³; Belgian Dutch and Belgian French.
- Memory cards have no ledger (`reference/memory.md`); wiki notes and sources do. Promotion records must cover both.
- Project 3 owns the queue and briefing formats; this design adds an item type and its commands, not a new channel.
- Pushing to GitLab needs credentials in the session (injected in cloud environments that list gitlab.com; `glab` or a git credential on the Mac).

## Approaches considered

- **A. augment owns promotion** (skill + scripts in augment, aa clone as working copy, aa format read at run time, one aa doc MR). One plugin changes; colleagues' plugin does not grow a feature only mdh uses.
- **B. Package and import:** augment exports a promotion package, aa's `write` imports it. Cleaner ownership, two plugins change, colleagues carry an import path they never use.
- **C. Manual assist:** a checklist and a diff script. Cheapest; repeat syncs stay hand work, which is what fails today.

**Chosen by mdh: A.**

## Design

### 1. What can be promoted, and to what

| augment item | aa result |
|---|---|
| A memory card of type preference or procedure, scope global, that is an office convention | A convention card in the domain folder a colleague would look in (`30_assets/35_software-tools`, `40_library/41_standards`, …) |
| A wiki concept (kind procedure, standard, method, principle) or theme that states an office way of working | A convention card, as above |
| A wiki project entity: its identity | `10_projects/<code>_<slug>/PROJECT.md` from aa's template (created at the first promotion of that project) |
| A wiki project entity: one line of its `## Decisions` | One decision card `10_projects/<code>_<slug>/decisions/YYYY-MM-DD_slug.md` from aa's `assets/decision.md`, plus the `PROJECT.md` update aa's `project-folder.md` requires (three most recent decisions, `updated`) |
| A wiki concept or entity that is project knowledge but not a decision | A project convention card under `conventions/`, or declined (aa holds only what Claude needs to work on the project) |

The unit of promotion is one aa file. A wiki note may yield several (an entity's decisions), and an aa card may merge several augment items (a convention drawn from a memory card and a concept note): the record (§3) is per (augment item, aa file) pair, so both directions stay traceable.

*Convention adapted to office methods (decision 2b).* The drafted card may differ from the augment text: narrowed to the office case, aligned to an aa card it extends, or translated. The augment item is not rewritten to match. The record stores the augment version the card was drawn from, so the next promotion diffs augment against augment, not augment against the adapted card.

**Mapping a project.** The vault names projects by its own numbering (for example `235 Name`); aa uses `P-AAAA-NN_Slug` (`C-` candidature, `R-` research). The first promotion of a project asks mdh for the aa code (never invented) and records it; later promotions reuse it.

### 2. The `origin` key in aa

Every promoted aa card carries one optional frontmatter line:

```
origin: augment augment_wiki/concept/<slug>.md @ <hash12>; augment augment_memory/card/preference/<slug>.md @ <hash12>
```

One `augment <path> @ <hash>` per augment item drawn from, separated by `; `. The hash is the first 12 hex characters of the content hash of the augment item's promoted version (§3). aa's `validate.py` ignores unknown keys today, so the line is valid at once; the aa MR (§9) documents it in `cards.md` ("written by promotion from mdh's augment vault; leave it as it is when editing the card") and adds a validator pattern check. Colleagues editing the card keep the line; a later promotion uses it to see what version the card last reflected.

*Why visible in aa:* the vault path is the only stable handle mdh has; it names a note, not its content, and carries no personal data. The pre-MR check (§5) still reads it.

### 3. The record in augment: ledger kind `promotion`

A new ledger kind, written only by `promote_record.py` through `ledger.py`, one line per change of state of one (augment item, aa file) pair:

- `id`: `promotion-<aa path slug>`; `kind`: `promotion`;
- `item`: the augment path (wiki note, memory card) and, for a decision, the decision line's date and its key (`decision: 2026-11-24#3` or a stable slug of the line);
- `aa_path`: path under `aa_memory/`;
- `item_hash`: content hash of the promoted version (wiki: the note body as `hash_source.py` hashes it; memory card: body plus title and summary; decision: the normalised line text);
- `vault_commit`: the vault commit the version was read at, so the next promotion can show `git diff` of the item since then;
- `aa_blob`: the git blob id of the aa file as pushed, to detect later aa edits (§6);
- `state`: `queued` | `proposed` | `merged` | `closed` | `declined` | `linked`; `mr`: the MR URL when one exists; `lang`; `ran`.

The pointer mdh sees in Obsidian is a generated view, `augment_wiki/view/promotions.md` (one line per pair: item, aa path, state, last promoted, drift yes/no), regenerated with the other views. Wiki notes and memory cards are not edited to carry the pointer: memory has no ledger and the night rewrites wiki notes, so a frontmatter pointer would be lost or churn.

### 4. The `promote` skill and its scripts

Invoked as `/augment:promote` with an item, a project, or no argument (then it starts from the queued list, §7). Runs in Claude Code with a shell, on the vault, with an aa clone.

**Setup.** `config.yaml` gains `promote.aa_clone` (path of the clone; on a cloud session the skill clones `https://gitlab.com/architectesassoc/aa.git` into the session's working area when absent) and `promote.projects` (vault project name → aa code, filled at first promotion). The clone is updated as aa's `access.md` freshness section says (fetch `origin main`, branch from it).

**Steps, per promotion run:**

1. **Plan** (`promote_plan.py <vault> <item…> --aa <clone> --json`): for each item, the target aa path (existing record, or a proposed destination following aa's "where a card goes"), whether it is new, an update (augment hash differs from the record) or unchanged (stop), and whether the aa file changed since the record's `aa_blob` (§6). Read-only.
2. **Read aa's format** from the clone at run time: `write/SKILL.md` §1–3, `references/cards.md`, and for projects `references/project-folder.md` and `assets/`. Never from a copy in augment.
3. **Check against aa** as aa's `write` step 2 does: the destination `INDEX.md`, related cards; extend rather than duplicate; on a contradiction draft a contested card as aa's rules say (the merge request is the judgement queue).
4. **Draft** each aa file: for an update, start from the current aa card and apply only what changed in augment since `vault_commit` (shown to mdh as the augment diff and the resulting aa diff). Propose the language (decision 4). Write `basis` per decision 3: meeting or document, date, who and role; when the augment item does not say who, ask mdh, and do not draft without it. Set `origin`.
5. **Check** (§5), mdh clears or strips.
6. **Propose:** branch `promote/<yyyymmdd>-<slug>` from `origin/main`; write files; run aa's `build_index.py` and `validate.py` in the clone; commit; push with `-o merge_request.create -o merge_request.target=main` and a description (§8). Report an MR only from the push output that returned it.
7. **Record:** `promote_record.py` writes `proposed` lines with the MR URL, `aa_blob` and hashes.

One run may carry several items; by default one MR per run, grouped by aa domain folder if mdh asks (*builder's choice of the grouping flag*).

### 5. The pre-MR content check

`promote_check.py <file…> --json` flags, per line of each drafted aa file (body and frontmatter, including `basis` and `origin`):

- e-mail addresses, phone numbers, IBAN/BIC, postal addresses, national register numbers, dates of birth;
- amounts with a currency and fee vocabulary (honoraires, erelonen, fees, tarif, dagprijs, korting, remise…);
- dispute vocabulary (litige, geschil, dispute, mise en demeure, ingebrekestelling, réclamation, claim, avocat, advocaat);
- names of people the vault knows as person entities, and every capitalised name pair, so the role and firm can be checked against aa's "professional contact by name, firm and role";
- third-party opinion markers (thinks, vindt, estime, according to, volgens, selon) next to a name.

Patterns only flag; they do not decide. The skill then reads every drafted file itself against aa's `access.md` Writing section and CONTRIBUTING's "What never goes in", adds what patterns cannot see (a judgement about a person, a client dossier detail, JD 60 or 90 content), and shows mdh one list: per finding, the line, why it may not belong, and a proposed rewrite or removal. mdh answers per finding (keep, rewrite, drop) or excludes the file from the run. Nothing is pushed while a finding is unanswered. The list of findings and answers goes into the record line (`check: n flagged, n kept, n changed`) without their text.

*Why both:* a pattern-only check is an anti-goal; a model-only check is not repeatable. The script makes the floor testable; the model covers the rest.

### 6. When aa changed since the last promotion

`promote_plan.py` compares the aa file on `origin/main` with the record's `aa_blob` (and, if the MR is still open, with the MR branch). Cases:

- **Unchanged:** the update applies to the current aa card.
- **Changed** (a colleague's merged edit, or mdh edited in aa directly): the plan marks the item `aa-changed`; the skill stops for that item and shows the aa change (diff since `aa_blob`) beside the augment change. mdh chooses: fold the aa change into the update (the draft starts from the current aa card, so the colleague's edit is kept) or drop the update for now. No automatic overwrite, and nothing written back to augment.
- **Superseded or contested in aa:** treated as changed; the skill also says the card's state and does not reactivate it.
- **Deleted or moved in aa:** reported; the record gets `closed` only if mdh confirms.
- **Previous MR still open:** a new update is not stacked on it; the skill offers to update the open MR's branch instead, or to wait.

### 7. Candidates, drift and the night

Promotion never runs at night. The night prepares decisions; mdh answers them; a `promote` session does the work.

- **Merge state.** Each night (script phase, no model), `promote_status.py` fetches `origin main` of the aa clone (when configured and reachable) and moves records from `proposed` to `merged` when the aa file on main carries the recorded `origin` hash, or to `closed` when the MR was closed unmerged (read from the GitLab API when reachable; otherwise left `proposed` and reported). Unreachable aa never fails the night.
- **Drift.** The same script lists records `merged` or `linked` whose augment item's current hash differs from `item_hash`. Each becomes a queue item (Project 3 §3) of type promotion: `recommendation` (approve when the change touches the promoted substance, hold when cosmetic), `on-approve: promote_record.py queue <item> <aa_path>`, `on-reject: promote_record.py hold <item> <aa_path> --hash <current>` (so the same version is not offered again; a later change offers again), `signals`.
- **Candidates.** The phase 8 subagent (Sonnet) may add at most **3 new promotion candidates per week**, from: memory cards of type preference or procedure, scope global, whose subject matches an aa domain; wiki concepts of kind procedure or standard citing office sources; project entities with new decisions for projects already mapped in `promote.projects`. Each candidate's `on-reject` writes a `declined` record, never offered again unless mdh reopens it in a sweep.
- **Approve means queue, not push.** Ticking approve on a drift or candidate item writes a `queued` record. The next `/augment:promote` with no argument starts from the queued list. The briefing may therefore tick these items (the work behind the tick is deferred to a session with mdh, which keeps decision 7 intact).
- **Sweep.** The sweep answers the same items like any other, and its health section reports: records `proposed` for more than 14 days, `queued` for more than 14 days, drift items held, and pairs whose aa card was superseded.

### 8. The merge request description

In English unless mdh asks otherwise (it is read by mdh, who merges):

- what is promoted: per aa file, the augment item(s) and versions (`origin`), new or update;
- destination and why (aa `write` §4);
- `basis`, and for a contested or superseding card each position with its basis;
- the strongest alternative (aa `write` §4);
- the content check: n findings, how many changed or dropped (no finding text);
- for an update: what changed in augment since the last promoted version, in one or two lines per file; and if the aa card had changed, how that change was kept;
- "Drafted by Claude from mdh's augment vault and accepted [with changes | without change]", per aa's rubber-stamp duty, with the offer of a `discuss` pass.

### 9. Linking the existing pairs (once)

`promote_link.py <vault> --aa <clone>` proposes pairs between existing aa cards and augment items: aa cards whose `basis` names a vault note or vault memory cards, then title and keyword overlap (`vault_query.py`), then the aa cards listed in the audit's duplicate subjects. It writes nothing; the `promote` skill shows the pairs and mdh confirms each in one sitting. A confirmed pair gets a `linked` record with `item_hash` empty and `aa_blob` of the current aa card, so the first drift check offers every linked pair once, and its first promotion shows the full difference between the two and adds `origin` to the aa card. Unconfirmed pairs are not recorded.

### 10. The aa merge request

One MR to aa, opened by the builder for mdh to merge, touching only `aa_plugin/skills/write/references/cards.md` (document `origin`), `aa_plugin/scripts/validate.py` (pattern check of `origin` when present: `augment <path> @ <12 hex>` items separated by `; `) and its test, with the version bump and CHANGELOG entry aa's contract requires. Its own description says it is Project 4's counterpart and that `origin` is written only by promotion. It does not depend on MR !6; if !6 is merged first, the branch is rebased.

## Testing

- augment, pytest on synthetic vaults and a synthetic aa clone (a bare repo built in the test with aa's folder layout and a minimal `validate.py` stub; no aa content in the public repository): plan cases (new, update, unchanged, aa-changed, superseded, deleted, open MR), record lines validated by `ledger.py`, content-check patterns (each class, NL/FR/EN, office number formats not flagged as phone numbers), status transitions (proposed → merged, closed; unreachable aa), drift and candidate queue items with their on-approve and on-reject commands, link proposals, the view.
- aa: the validator test for `origin` (valid, malformed, absent).
- Rehearsal on a clone of the vault and a fork-free test branch of aa (pushed, MR opened, then closed unmerged): one convention update on a linked pair, one new decision card on a mapped project, one aa-changed stop. The rehearsal MR is closed by mdh, not merged.

## Success criteria

- Every aa card that came from augment carries `origin`, and `augment_wiki/view/promotions.md` lists it with its state.
- After the link pass, no duplicate subject from the audit is left without a record.
- A changed promoted item appears as a prepared decision within one night; ticking approve leads to an MR in the next `promote` session with only the change in it.
- No MR opened with an unanswered check finding; no aa change overwritten without being shown.

## Deferred

- Colleague edits returning to augment (not confirmed by mdh).
- Promotion from the connector or Desktop Chat.
- Excerpts or source files in aa (decided against; revisit only if colleagues cannot find sources from `basis`).
- Automatic translation memory between the augment text and its aa language versions.

## Left to the builder

The `promotion` record's exact field names within §3; the hash normalisation per item type (reusing `hash_source.py` where it fits); the branch and MR title format; the check's pattern lists beyond the classes in §5; the grouping flag for one MR per domain; the candidate selection signals' weights; the view's columns; how the skill splits into `SKILL.md` and `references/` within Project 3's size targets (`promote` under 7 KB).
