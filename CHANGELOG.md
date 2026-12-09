# Changelog

Dated releases. The semver field in `plugin.json` carries the same date as `year.month.day` so tooling can order it; the form below is the one used for the git tag. A second release on the same day adds a revision letter: `v2026-09-29 Rev. A` here, `2026.9.29-revA` in `plugin.json`.

## v2026-12-09 Rev. B

### New

**For you items can be marked done from the briefing page.** `gen_briefing.py` gives every task, action candidate and line a `ref` (`<path>#<hash>` of the line as it reads undone), and the briefing ends each open For you item with `<!-- done: <ref> -->` (`brief/references/note.md`). The page shows a done button on those items; a new connector tool, `briefing_done`, ticks that one line in the source note (`- [ ]` becomes `- [x]`; a plain line gets ` ✅ YYYY-MM-DD`, the Tasks plugin's done date) and the briefing's own line, in one commit, and `reopen` undoes both. It accepts only a ref the briefing names, a source under `notes/`, and a line that hashes the same as when the briefing was written; otherwise it refuses and the person marks it in Obsidian. The brief skill's declaration adds `briefing_done`. Owner's step: deploy the connector, reconnect it once in claude.ai, and add `briefing_done` to the page's declaration.

## v2026-12-09 Rev. A

### Changed

**The briefing page is always light, and a ticked line shows its answer.** The page drops dark mode for a warm pale-yellow ground. The tick buttons are coloured (approve green, reject red, hold amber), as are Send and dictate. On a ticked line the status label fills with the answer's colour and the buttons step back to coloured outlines, still clickable to change it. The reaction box sits above the footer of earlier briefings.

## v2026-12-09

### New

**The briefing page is interactive.** The page ticks a line of Your three through a new connector tool, `briefing_tick`, which writes only that line's box in `augment_wiki/view/briefings/briefing-YYYYMMDD.md` (`vault_write` and `vault_edit` refuse briefings); the next night's `apply_ticks.py` applies it as before. The page also sends reactions and dictation to the inbox through `capture_note`, and reads with `vault_read`. The `brief` skill declares `vault_read`, `briefing_tick`, `capture_note` and `dictation` for the "Augment Cloudflare Connector" with `declare_capabilities` before the first publish and checks `read_declaration` on later ones. Owner's step: `cd connector && npm run deploy`, then reconnect the connector once in claude.ai so the tool list includes `briefing_tick`.

### Fixed

**The ranking file takes the briefing's morning, from a script.** `gen_briefing.py <vault> --ranking-path` prints the file the rank phase writes: this morning in `briefing.timezone`, even for a run that started before midnight. `dream/references/rank.md` names it and no longer says "tomorrow". A nightly run that named the file by hand once wrote the next day's date, so that morning's Your three fell back to the day before's ranking.

**An unattended briefing loads the Artifact tools before it calls publishing unavailable.** They are deferred in a scheduled session; the brief skill and phase 9 now load them with ToolSearch first, and a page that still cannot be published opens the run's final message as a failure instead of passing as one line. The routine prompt in `docs/scheduling.md` says the same, so a newly created routine behaves this way from its first night.

## v2026-12-08

### Changed

**A promoted card is written in its source's language.** The aa card takes the language of the source the promoted item rests on: a French meeting note gives a French card, mdh's own position written in English an English one. The language is no longer asked per promotion.

### Fixed

**Merge state and descriptions in a cloud session.** There the GitLab API answers 404 for the private aa project, since the proxy adds credentials to git only. When `promote_status.py` reports GitLab unreachable, the skill reads each open merge request's state through the GitLab connector, and it sets descriptions through the connector, never through push options, which cannot carry line breaks.

**A card promoted but unrecorded in this vault is found again.** `promote_link.py` now pairs an aa card that carries `origin` but has no promotion record with the item its `origin` names, and only that item; a decision card's proposal carries its decision key. The rehearsal of 2026-12-04 left one such card in aa.

## v2026-12-04 Rev. B

### New

**Promotion to aa, the office memory.** Work stays in augment; when mdh judges an item ready, `/augment:promote` turns it into an aa card proposed by merge request. A wiki concept or theme, a memory card of an office convention, a project's identity or one of its decision lines can be promoted. The skill reads aa's own card format from a local aa clone on every run and keeps no copy of it, asks the card's language each time, and writes a `basis` that names the meeting or document, its date, who decided and in what role, asking mdh when the item does not say who. It opens the merge request with git push options and reports it only from the push output. mdh merges; promotion never does, and never pushes to aa's `main`.

**Nothing is pushed before mdh has seen the content check.** `promote_check.py` flags, in Dutch, French and English, e-mail addresses, phone numbers, bank and national numbers, postal addresses, dates of birth, an amount beside a client or firm name, dispute vocabulary, person names and opinions attributed to someone; office number formats (1.000, 2,5 m²) are not read as phone numbers, and fee vocabulary alone is not flagged. The skill then reads each drafted card itself, and every finding needs keep, rewrite or drop before a push. The check runs once more on the final staged files and the merge request description immediately before every push.

**Each promoted pair is recorded both ways.** The aa card carries an `origin` line naming the augment path and version; augment records the pair in a new ledger kind, `promotion`, written only by `promote_record.py`, with its state (queued, proposed, merged, closed, held, declined, linked, moved), the merge request and the aa blob. `view/promotions.md` lists every pair with its state and whether it has drifted. A later promotion sends only what changed since the promoted version, and stops to show both changes when someone else edited the aa card in the meantime; nothing is overwritten unseen and nothing flows back into augment. Renamed wiki notes and memory cards that changed type are followed, never guessed.

**The existing hand-promoted cards are linked once.** `promote_link.py` proposes which vault item each aa card came from, starting with cards whose `basis` names the vault; aa's `prose-*` cards are left out. mdh confirms each pair; a confirmed pair is recorded as `linked`.

**The night watches promoted items, and the queue carries them.** A new script phase, `promote-status`, runs every night once `promote.aa_clone` is set in `config.yaml`. It moves proposed pairs to merged or closed when the aa clone and GitLab can be read, and says so in one line when they cannot; it never fails the night. A promoted item that changed, or a pair whose item went missing, moved or whose decision line changed, becomes a prepared `PR-` item in the sweep queue. The ranking may add candidates from global convention cards, procedure and standard concepts, and new decisions of mapped projects. Drift and candidates share a cap of 3 new `PR-` items a week, drift first. Approving queues the pair for the next promote session and pushes nothing; rejecting holds that version, or that situation, so it is not offered again until it changes, and a declined candidate is never offered again unless a sweep reopens it. The sweep's health section reports pairs proposed or queued for more than 14 days, held drift and cards superseded in aa.

### Change

`PR` is a new queue type (not a gate), and `promote_record` joins the scripts a prepared command may run. The night plan's text header still reads quiet night when promotion is its only extra phase. The routing evals gain four cases (promote in Dutch, French and English, and a capture that names the office memory and must not promote), and a local test checks that every case is well formed; the evals README records 53 cases, not yet run on the paid suite.

### Before you update

**Redeploy the connector.** It bundles the write profile, which gains the `promotion` ledger kind and per-state patterns; until it is redeployed, the connector and `ledger.py` no longer judge ledger lines alike. Redeploy it with this release.

**aa needs its counterpart.** aa MR !7 documents the `origin` key in aa's card format and adds its pattern check to aa's validator. Merge it before the first promotion; aa MR !6 (partner positions as a basis) is independent, and the skill warns while it is open.

## v2026-12-04 Rev. A

### Bug fix

**Your three no longer vanishes on a quiet night.** A quiet night skips the ranking phase and writes no `ranking-YYYYMMDD.json`, so the briefing found none and left the section out. `your_three`, and the check that keeps a tick off an item the ranking marks not tickable, now read the newest ranking file dated on or before the briefing morning; an entry whose item is no longer open or has changed revision is still dropped.

**An item added the day the ranking is dated is ranked.** The night plan compared an item's birth date with `>` the ranking's date, so such an item never woke the ranking phase; it now uses `>=`.

**Briefings are written on weekdays, holidays included, and the look-ahead skips holidays.** The one check that served both "is this a briefing day" and "next working day" is two: `briefing.days` (mon to fri by default; the all-seven default of the first release is reverted) decides whether a briefing is written, and a holiday or closure does not stop one. The look-ahead, and with it the conductor's calendar window, goes to the next listed day that is no holiday or closure. This corrects the v2026-12-04 entry, which said briefings no longer skip weekends and holidays.

**Conformance judges the model's words in a tick line.** Only the middle-dot separators of a tick line are exempt from the typography check, so an em dash or an unpaired en dash in the line's text is flagged; the owner's own lines in "Your three" (a note or sub-bullet under a tick, free prose) are not judged.

**A mark changed after it was applied is reported.** When the owner edits the mark on an item an earlier briefing already applied, `apply_ticks.py` prints `IGNORED ... already applied as <verdict>` instead of saying nothing; nothing runs twice. A rebase conflict in the queue, its archive or the ledger during the tick phase stops it, names the item id and is never resolved by hand.

**A cached "behind" freshness result exits as the fetch that made it did.** The freshness check's cache stores the exit code with the result.

**The public repository carries no names from the owner's vault.** The adoption checklist no longer names the vault's files and queue ids, and test fixtures and examples use invented names.

### Change

The per-item loops of consolidation and rebuild stop starting new items at about 75% of the session budget (it was 90%), so convergence, the report, the ranking, the briefing and the run marker still fit. The conductor's sentence that ranking always runs now says it runs when the plan says so. The midnight edge (item-id dates come from the machine clock, ranking and briefing dates from `briefing.timezone`) is documented in `gen_briefing.py`. The evals README records 49 cases.

## v2026-12-04

### New

**The night checks what it has to do before it does it.** `night_plan.py` reads the vault and decides, phase by phase, which parts of the nightly cycle are needed, and says why in one line each (`3 drift, 1 rename`, `no tick to apply`). A quiet night skips the model phases that have nothing to work on; the cheap script phases, the report, the briefing (on its weekdays) and the run marker always run. It runs no git and writes nothing. Sources you have already ruled on (`#held`, `#excluded`, or named by an open or held queue item) no longer wake consolidation every night.

**The nightly cycle is a short conductor with the phases in references.** `dream` now holds the order, the checks and the rules, and loads each phase's reference only when that phase runs. Each phase names its model: scripts for fold, record, census, compact, conformance and regenerate; the main model, one item at a time, for consolidating, rebuilding, restyling and minting; Sonnet for harvest, convergence, the memory pass, ranking and the briefing. A phase that fails is reported as a critical error and the report, ranking, briefing and run marker still happen. The run marker now records which phases ran or were skipped, the model per phase and the duration.

**The weekly queue arrives prepared, and the daily briefing ends with "Your three".** Every item the night may not decide alone is queued with a recommendation and the exact commands approving it runs (`rev`, `state`, `on-approve`, `on-reject`). The briefing ends with the three most important open items as tick lines: `[x]` approves, `[-]` rejects, `[>]` holds, and an unticked line stays open. The next night applies each tick once, through the same queue answer a sweep uses (`sweep_queue.py answer ID approve|reject|hold --channel tick|sweep`), so the first answer wins and a second one reports the item already settled. A tick applies only to the revision it showed; an item that changed since, or an unreadable mark (`[ -]`, `[xx]`), is never applied, and a newer unreadable mark stops an older tick on the same item from applying in its place. Items that need a conversation (a split's targets, a supersession's wording) carry no box and end `answer in a sweep`. `ranking-YYYYMMDD.json` records the night's choice. Prepared commands are limited to a short list of plugin scripts, run without a shell, from the vault root.

**The briefing is written on weekdays, holidays included, and a calendar that does not work says why.** The nightly run writes it on every day `briefing.days` lists (mon to fri by default) and no longer skips a holiday or closure; those only steer the calendar look-ahead, which lands on the next listed day that is neither (Friday looks ahead to Monday, the day before a holiday past it). A calendar lookup that fails is diagnosed, not hidden: `not-attached` (the connector is not attached to the nightly routine), `expired` (the Microsoft 365 sign-in has run out; reconnect it in claude.ai Settings, Connectors) or `error:<class>` (for instance `error:wrong-account`). Each prints one plain line at the top of the page with the fix; a fully working calendar prints nothing. The briefing is complete either way.

**`verify` is now `sweep`.** Claude has its own verify command, so the weekly review is `/augment:sweep` and its closing script is `sweep_close.py` (commit prefix `SWEEP YYYY-MM-DD:`, run marker `sweep-run-<date>`). `verify_close.py` and `verify_queue.py` stay as deprecated wrappers for one release; `gen_verify_queue.py` keeps its name, as the live generator of the queue's header. A sweep now opens with the decisions, answers the prepared list, then runs the checks. A close with `--id` writes its marker for answers given in the sweep even when nothing else changed, and a second close the same day counts only a new answer.

**`#held` is an allowed source status.** `source_write.py <vault> set <path> augment "#held"` marks a source you have ruled on and want left alone for now; the night counts it as ruled and reports `N held, M excluded`. Removing the tag, or setting `#to-process`, releases it. The connector's `source_set` accepts it too.

**Reads go through `vault_query.py`.** `answer`, `discuss`, `write`, `brief` and the other reading steps ask a ranked query (the Python twin of the connector's `vault_search`, same scoring, same order, pinned by a shared test) instead of loading all of `index.jsonl`, about 97k tokens a question on this vault. A real question returns 0.8 to 1.1k tokens. It lists matching sources with the notes and widens a query that finds nothing once before saying the wiki holds nothing.

### Change

**Skills are lean and their descriptions are short.** Branch-only content moved from the always-read skill bodies into each skill's own `references/` (the sweep body is 8.0 KB, the conductor 6.0 KB), the shared rules are cited by section, and every skill description is a short trigger statement that is no longer cut off in the skill list. The routing evals pass 49 of 49 at this release.

**The hooks are light.** The freshness check fetches at most every two minutes, stays silent when the clone is current and says so once when it is ahead or cannot confirm; the writing-rules reminder fires once per session and again after compaction instead of on common words; the session-start memory list is capped.

**`rules/surfaces.md` is restructured by tier.** It is organised Tier 1, Tier 2 and Connector, so a skill reads one column, and it gained the sweep `answer` row (`sweep_queue.py answer ID approve|reject|hold --channel sweep`) and the `vault_query` row. This file is shared with the other plugin that carries it: that plugin should take the same two rows.

**Convergence runs every night on a slice of 7** (it was a fixed 20), read from `convergence.slice` in `augment_wiki/config.yaml`; the night plan lists apply_ticks first so an approved rebuild is tonight's work.

### Bug fix

**A briefing's tick lines no longer fail conformance.** The tick lines are joined by a middle dot, which the typography check on wiki notes refused, so the first briefing with "Your three" would have failed the nightly conformance phase and the sweep close. Tick lines are now left out of that check; a middle dot in the briefing's prose is still flagged.

### Adoption checklist for the vault owner

These are changes in your vault. Make them, or approve them; the plugin does not.

1. Set `plugin_version: v2026-12-04 Rev. A` in `augment_wiki/config.yaml`.
2. Keep `briefing.days` at mon to fri (the default; the briefing is written on those days only). A holiday or closure does not skip the briefing: `briefing.holidays` and `briefing.closed` only keep the calendar look-ahead off those days. To go without a briefing on certain days, take them out of `briefing.days`; no setting skips a single date.
3. Set `convergence.slice: 7`.
4. Add `augment_wiki/*.lock` to the vault `.gitignore` before the first sweep (`.ledger.lock` and `.queue.lock` are written while a command runs, and a sweep closes with `git add`).
5. Update the vault `CLAUDE.md`: say sweep where it says verify (the working agreements name `/augment:wiki` routing to `verify`).
6. Update the nightly routine's prompt to the conducted cycle, with your go-ahead (it is not changed for you), and attach the Microsoft 365 connector to the routine if you want the agenda.
7. Tag `#held` on the sources the rehearsal report lists (kept outside this repository), once you confirm them. Each is counted as unprocessed work by the night plan, so it wakes consolidation every night until tagged. Sources that need `#excluded` instead are named there too, and filed captures are tagged only if you say so.
8. Deploy the connector: `cd connector && npm ci && npx wrangler deploy`. `#held` and the search output changed.

## v2026-12-03 Rev. A

### Change

**2026-12-03: the writing and cognition rules defer to an installed house style and catch more patterns.** A house style's typography and language cards override a language's own conventions for numbers, units, quotation marks and regional variant, and its protected constructions and borrowings override Clarity, Restraint and the translate-borrowings rule; prescribed tender and regulatory structure is apparatus; a negation frame is rephrased as the positive claim; the cut list adds stacked hedges, rhetorical questions, symmetric triads, manufactured fragments, template repetition and hollow copulas; weight pointers join the counterfeit cleft in the rule and in `conformance.py`'s advisory; SWOT is offered, not forced; the person's own note is a record of their position, a figure's stated reliability is part of it, a regulatory threshold or deadline is quoted or reported missing, a content-carrying scaffold question is the substance, and a failed freshness update is disclosed; `release_check.py` also flags an unpaired en dash, a hyphen spaced as a dash, a plain space between number and unit, and, in a document marked French, a missing space before `; : ? !`.

## v2026-12-03

### New

**Every write of vault state goes through one validated writer.** `schema/write-profile.json` defines the shapes new ledger lines must meet (source, wiki note, run marker, event, tooling), and `scripts/ledger.py` builds and validates them: it names every problem, writes nothing if any entry fails, and appends under a lock. Strict on write, lenient on read: compaction and replay still accept every line the ledger has ever carried, name a torn line by number and report, never drop, what the legacy schema refuses. The Tier 2 runner's `append_history` and the connector's `append_history` check against the same profile, and the connector's `source_set` now validates the `augment` value too.

**A rename, a deletion or a restore is one command.** `record_rename.py` records the pair, repoints every citing note's ledger line and citation text, compacts, syncs source state and runs conformance; `--deleted` and `--restore` cover the other two, a rename recorded by mistake is undone by recording the reverse, and `--from-detect --auto --run ID` is the nightly path, signalling exceptional deletions with their restore command. `detect_changes.py` now prints `RENAME  OLD => NEW`, and `--json` gives one object per finding. Conformance fails on a note that cites a retired source and names the `record_rename.py --repoint` that repairs it.

**A sweep closes with one command, and the queue has one owner.** `verify_close.py --summary` runs freshness, compaction, source state, views and conformance, archives resolved items, writes the `verify_run` marker and commits `VERIFY <date>: <summary>` (`--no-push`, `--no-commit`, `--trailer`, `--accept-defect 'substr -- reason'`). `verify_queue.py` (formerly `queue.py`) owns the curated tail: `add`, `hold`, `resolve` (`--observation`), `list`, `archive [--all-resolved]`, `log`, with one id grammar and blank-line separation kept. `observe.py` logs a System observation, `run_marker.py` writes every run marker in one shape (`--next-id`, `--id`), and `note_record.py` writes source and wiki-note ledger lines.

### Change

**Tag and alias writes always reach the ledger.** `apply_keywords.py` and `apply_aliases.py` require `--reason`; `--record-only` records a write already in the note, and `--remove` (with `--no-link` for rejections) records no keep ruling. `undo_run.py` now reverts alias writes, using the written list the ledger line carries, and says what it cannot revert. `sync_source_state.py` writes `augment:` and `wiki:` together from the index, so a harvest no longer leaves a `wiki:` line with no status; `sync_backlinks.py` stays as a deprecated wrapper for one release. The skills and reference call these commands instead of describing hand steps.

### Bug fix

**A python3 without PyYAML stops with one line, and the queue's Skills section stops flagging memories with nothing to promote.** `_gen_util.py` and `detect_changes.py` now exit naming the interpreter and the `pip install --user pyyaml` to run for it, where they crashed on a bare `ModuleNotFoundError`. The Skills section lists but no longer flags a skill that carries `moved_to:` or whose MEMORY.md holds only `PROMOTED` lines.

Final-review fixes:

- A source moved from one declared folder to another is recorded as a rename when git shows the move and the new folder is in scope; any other vault-wide match is listed for the sweep, and a deletion is recorded only when no exact-hash match exists anywhere in the vault.
- The recovery and reversal commands the plugin prints never stage (`git restore --source=<commit>^ --worktree`, `mkdir -p` and `mv`, `rm`), and `verify_close.py` stages the files the ledger records since HEAD as renamed, restored or deleted with the matching hash, so the sweep closes and commits them; a deleted or moved note is listed `(deleted or moved)`, not `(body edited)`; `undo_run.py` prints the vault path absolute.
- A source whose name is stored in NFD on disk (synced from macOS) no longer produces conformance defects after a rename: conformance and the queue's backlog compare source names, citations and ids in NFC, and the undo and restore commands print the name on disk or in git, so they find the file.
- `sync_source_state.py` corrects any `augment:` value whose first tag is `#processed` (a bare `#processed`, an extra tag) instead of reporting it as a `CONFLICT`.
- `note_record.py wiki --set status=...` writes the note's frontmatter `status:` too, through the one status writer `record_rename.py` uses (`scripts/_note_status.py`), which now keeps the newline of an empty `status:`, quotes an unquoted `#status`, passes non-UTF-8 bytes through and inserts after a multi-line `type:` or `kind:`.
- `record_rename.py --from-detect` says `nothing to record` on a quiet night, and a deleted excluded source renamed at the sweep stays `excluded`.
- The vault-wide rename search skips the declared skills root, and an empty-body source (frontmatter only) never has a rename candidate, in scope or vault-wide, so deleting one is recorded as a deletion instead of reappearing nightly as an ambiguous match against every other empty file.
- `verify_close.py --id RUN_ID` writes the marker under the id the sweep fixed with `run_marker.py <vault> verify --next-id`, which the verify skill now passes to every `--run`; the close adds paths literally, and a merge git refuses before starting no longer advises `git merge --abort`.
- `ledger.infer_kind` no longer raises on a `kind` that is a list or an object; the connector's `append_history` description names the write profile; `scripts/README.md` no longer lists `--remove` for `apply_aliases.py` and says `apply_keywords.py` writes frontmatter.

### Release checklist

1. Merge to `main`.
2. Connector: `cd connector && npm ci && npx wrangler deploy` (activate then prints `write profile v1`).
3. In the vault, set `plugin_version` in `augment_wiki/config.yaml`.
4. Run `record_rename.py <vault> --repoint` for each of the two retired citations conformance names.
5. Run `verify_queue.py <vault> archive --all-resolved` once.

## v2026-11-22

### Change

**A vault skill can move into a plugin and keep its lessons in the vault.** A SKILL.md with `moved_to: <plugin>` in its frontmatter marks a folder that now holds only the skill's MEMORY.md and a stub: `package_skill.py --all` and `--check` pass over it, naming it is refused with the plugin's name, and `skill_memory.py` and the connector's `skill_memory_get`/`skill_memory_update` still read and write its lessons. First use: a skill moved to another plugin. Documented in `reference/skills.md`; tests in `tests/test_package_skill_moved.py`.

## v2026-11-03

### Bug fix

**The nightly briefing looks the calendar up before deciding it is absent.** On 3 November the routine had the Microsoft 365 connector attached, yet the briefing reported no calendar: the run never searched for the connector's tools, which a cloud session lists by name only until they are looked up. The brief skill's step 2 and the cycle's phase 9 now load them first (ToolSearch "outlook calendar", "get_me"), and the reminder says whether no calendar tool was found or the one found is signed in as someone else.

## v2026-11-02 Rev. A

### Improvement

**Session records are named for a person browsing the folder, and listed in an index.** A record is now `augment_sessions/<id> <slug>.md`, the slug from its first title and kept when the title changes, and every lookup matches the id prefix; `augment_sessions/index.md` lists every record by status with its project, last update and first open step, rewritten by every RECORD from the plugin, the connector and the Stop hook, and by DREAM's regenerate phase. `migrate_records.py` renames existing records with `git mv` and rewrites the links in the briefings.

## v2026-11-02

### New

**A prep card for each of today's meetings.** `meeting_prep.py` takes the calendar's events (subject, times, location, attendees' domains) and matches each to a project by its title first: the project number, or the folder's name, title or aliases, half its words sufficing, with a tie matching nothing, so a bare client name names no project. Only when the title names none, it matches by the attendees' email domains: those declared in `briefing.project_domains`, then those found in the project's notes, leaving out the office's own (`briefing.own_domains`) and public mail providers; domains are used for matching and never written. For a matched meeting it returns the last `briefing.prep_meetings` (3) meeting notes by the date in their file name (`2026-10-27`, `2025_01_07`, `220_240507_`), the project note's decisions since the oldest of them, the open items (unticked tasks and action-marked lines, merged across meetings, with `open_since`, dropped when a later note ticks or marks them done, `mine` when they name the person) and the items to discuss, and an agenda link that opens a new conversation drafting the agenda from those notes. The brief skill turns it into a card under Today: links to the last meetings, one sentence from the decisions, at most three open items (the person's own first) and two to discuss, and the agenda link; the page shows it as a fold-out block. Every project folder with a number now counts for matching, not only those with a wiki note.

## v2026-10-31 Rev. A

### Improvement

**The plugin reacts when one of its scripts breaks, instead of checking every night.** `bug_signal.py`, a hook on every Bash run in Code and appended by `runner_mcp.py` elsewhere, names the script, line and error of a traceback and asks for a System observations item with a proposed fix; DREAM's phase 0a is removed and `self_check.py` now runs before a plugin fix is released.

**The briefing lists only the sessions recorded in its window, and its page links open on GitHub.** `gen_briefing.py` drops the list of every open record; `render_briefing.py` points each vault link at `briefing.repo_url` (default the origin remote on github.com) in a new tab, since `obsidian://` links do nothing inside an artifact, and the note keeps its wikilinks.

## v2026-10-31

### Bug fix

**`render_briefing.py` parses on Python 3.11 again.** A backslash inside an f-string expression, valid only from 3.12, stopped the nightly cycle from rendering the briefing page in the cloud container.

### Improvement

**The plugin checks its own scripts at the start of every nightly cycle.** `self_check.py` compiles every script under the running interpreter and confirms every script a hook, skill, rule or reference names exists; DREAM runs it as phase 0a and records any finding as a system observation, and the sweep's health check reports it.

## v2026-10-30

### New

**The briefing looks ahead to today's and the next working day's calendar, when a calendar is connected.** `gen_briefing.py` gives `look_ahead`: the briefing morning, headed Today, and the next working day, headed Tomorrow or by its date (Friday looks ahead to Monday). A working day is one `briefing.days` lists that is not a holiday: `briefing.holidays: BE` computes the Belgian public holidays (Easter by the Gregorian computus) and `briefing.closed` adds the office's closures; the nightly run also skips those mornings. With a calendar connector in the session, the brief skill lists both days' events, all-day first, each linked to its project's wiki note where its subject names one (`project_names`), with a prep line from an open action on that project; attendees, bodies and join links never reach the vault. Without one, both sections are left out and one small line at the very end says how to connect it. `briefing.calendar_account` names the account the connector must be signed in as; a calendar read as anyone else is treated as not connected, so an empty admin calendar never reads as a free day. `briefing.calendar: false` drops both. The note's closing lines, under a `---` rule, now render small at the foot of the page.

## v2026-10-29 Rev. B

### Bug fix

**`package_skill.py --check` reports `<` or `>` in a skill's name or description.** claude.ai refuses such an upload as containing XML tags, which the check did not catch, so a package built cleanly and failed only at upload.

## v2026-10-29 Rev. A

### New

**The briefing opens sessions, and a recorded Code or Cowork session keeps its record current.** A record carries `session_url`: derived from a Code session's `cse_` id (`https://claude.ai/code/session_<suffix>`), pasted once by the person in Chat or Cowork, where Claude cannot see the conversation's address (the first RECORD asks, optionally), and kept by later records. Each session in the briefing gets "open session" when the link is known and "resume in a new chat" always (`https://claude.ai/new?q=`, a prompt that restores the record). `record_hook.py`, opt-in by a session's first RECORD: the Stop hook asks for one re-record turn when the record is older than `sessions.auto_minutes` (30) and work has moved, or the conversation was compacted since (a hook cannot make Claude act before compaction, only at the next stop); SessionEnd appends the commits and changed paths since the last record to Touched with no model call. `sessions: auto: false` turns it off; off the record, it is silent.

## v2026-10-29

### Improvement

**Briefings are dated, kept, linked, and written on weekday mornings only.** Each briefing is its own note, `augment_wiki/view/briefings/briefing-YYYYMMDD.md`, dated the morning it is read, and `augment_wiki/view/briefing.md` becomes the index of all of them, rewritten by `render_briefing.py`, whose page now links the seven before it. Nothing prunes them; `briefing.keep_days` is reserved for when a retention rule is decided. `gen_briefing.py` puts a `link` on every fact with a note behind it (session records, memory cards, the review queue, the project's wiki entity from the index, the previous briefing), and the brief skill links all of them. `briefing.days` (Monday to Friday by default) sets the mornings the nightly cycle writes one: `gen_briefing.py --scheduled` prints SKIP on any other day, while a briefing asked for by hand runs on any day. Monday's window reaches back to Friday's briefing, so the weekend is covered.

### Bug fix

**`augment_sessions/` is not an unruled folder.** `undecided_folders` skipped `augment_wiki` and `augment_memory` at the vault root but not the new session-records folder, so the first nightly run after v2026-10-28 Rev. A asked the sweep to rule on it.

## v2026-10-28 Rev. A

### New

**A morning briefing.** `brief` recaps the vault since the last briefing: the projects and notes the person touched, the actions they wrote down (checkboxes added or ticked, and self-addressed lines in meeting reports and memos, found by `gen_briefing.py` from the git diffs and judged by the model), open session records, Claude's captures, memory learned, and the nightly run with what waits in the queue. It writes `augment_wiki/view/briefing.md` and lays it out as a dashboard page (`render_briefing.py`) published to a fixed artifact (`briefing.artifact_url`). It runs as the nightly cycle's new phase 9 and on demand; `briefing:` in `config.yaml` sets the timezone, owner aliases, action words and the page's title.

**Session records.** `record` saves where a conversation's work stands into `augment_sessions/<id>.md` (goal, state, next steps, what it touched, a resume prompt), so it can be picked up from Chat, Cowork or Code. The first RECORD mints an id (`R-YYMMDD-xxxx`), since Chat shows Claude neither its conversation's id nor its title; later RECORDs in the conversation replace the state, and git keeps the earlier ones. In Code and Cowork the session id is stored too and finds the record again after a compaction. `record_write.py`, and the connector's `record_write`, `record_get` and `record_search`, held to it by a parity test; session start and `activate` list the records not closed. The contract is `reference/sessions.md`.

### Improvement

**The source-context grouping lives in `_gen_util.context_of`**, shared by the sources view and the briefing, so both group a project the same way.

## v2026-10-28

### New

**Every skill keeps its own memory beside its rules, and memory cards sit in folders by type.** A skill's `MEMORY.md` under the skills root holds what its runs learned, read at Preflight and rewritten at the end (`skill_memory.py`, and the connector's `skill_memory_get` and `skill_memory_update`); the sweep's new Skills section lists a memory newer than the references, so settled lessons are promoted into `references/` with the person's approval. Cards now live in `augment_memory/card/<type>/`, every reader also accepting the flat layout until `migrate_cards.py` moves them; a retype moves the file, and `memory_search` finds skill memories too.

## v2026-10-24

### Bug fix

**`hash_source.py` prints the bare hash for one file.** It printed `<hash> <path>`, and a stamp that took the whole line as the hash wrote four wrong hashes to history on 2026-10-16; several files, or `--path`, still print the hash and the path per line.

## v2026-10-21

### Bug fix

**A new project above the numbering threshold is in scope without its own rule, and a new folder at any depth reaches the sweep.** A scope rule can carry `in_scope_from: N` beside `in_scope: false`, opening each entry under it whose 3-digit project number is N or more (in `_gen_util.scope_of` and the connector's `scopeOf`, held to each other by the parity test); a reader that predates the key reads the folder as out, so the threshold fails closed. `undecided_folders` looked only at the vault root, where the source root is always engaged, so a new project folder showed as one more file in the census; it now reports the highest unruled folder at any depth.

## v2026-10-15 Rev. A

### New

**The vault now records which wiki notes and memory cards are used.** Each note or card read is recorded (a Read hook in Code and Cowork, `vault_read` and `memory_get` in the connector), `answer`, `discuss` and `recall` record what they cited or applied (`usage_log.py`, or the connector's new `usage_cite`), and a session commits them as one `USAGE:` file in `augment_wiki/usage.pending/`; the nightly compaction folds that into `augment_wiki/usage.jsonl` and projects a `used` field onto each wiki note's index entry. The sweep gains a Usage section (the flag rate's denominator, and a dormant sample to reach back to), `answer` and `vault_search` mark notes not opened in a while without ranking them lower, and a card used since the decay horizon is no longer proposed for archiving.

## v2026-10-15

### Improvement

**The connector reads the inbox, can fix its own untouched drafts, captures without a doubled header, and names the person at `activate`.** An inbox note is readable though config.yaml ignores the folder, so a capture can be checked; an inbox draft may be replaced only while it is still `#to-process`, carries `assisted_by:` and was last changed by the connector, and it locks as soon as the person edits, files or comments on it. `capture_note` keeps a body's own `# title` and `[!ai]` line instead of adding a second of each, and `activate` reports `author:` from config.yaml.

## v2026-10-12

### Bug fix

**`plugin.json` carries only keys the SDK knows.** Claude Code reported `Plugin 'augment' has unrecognized key in plugin.json: 'metadata'` on every load and stripped the key. The `metadata` block held the human form of the release (`v2026-10-09`) and the note on dated versioning, which conformance read for its release-drift advisory. The block is gone; conformance now derives the human form from `version` (`2026.10.12` is `v2026-10-12`, `2026.9.29-revA` is `v2026-09-29 Rev. A`) and accepts either form in `config.yaml`'s `plugin_version`, so a vault that declares `v2026-10-09` keeps working. The versioning rule is the one stated at the top of this file.

## v2026-10-09

### Bug fix

**A rename that was also edited is reported, and an empty alias answer is remembered.** `detect_changes.py` now reports a missing source as `LIKELY RENAME (edited)` when exactly one unindexed file under its scope path keeps at least 80% of its lines, read from git, and anything ambiguous stays `MISSING`; the exact-hash test could not see a file renamed with lines added. The alias backfill left no mark on a note whose sources offer no second name, so the same notes headed the oldest-first order every night: an empty answer is now recorded in `augment_wiki/aliases_checked.jsonl`, `apply_aliases.py --next` lists the notes still to read, and conformance no longer counts a recorded note until it is recompiled.

## v2026-10-06

### Bug fix

**`--help` is help in every script that takes a vault.** The scripts read their first argument as the vault path, so `detect_changes.py --help` failed on `--help/augment_wiki/index.jsonl` and `gen_relations.py --help` regenerated a view as a side effect. A new shared `_cli.py` makes `-h` and `--help` print the script's own docstring and exit before anything is read or written, and a script that takes only a vault now refuses an unknown leading flag instead of treating it as a path.

## v2026-10-05 Rev. A

### Bug fix

**The connector is a tier.** The tier gate in `rules/surfaces.md` knew only the vault on disk (Tier 1) and Obsidian with the runner (Tier 2). So in a session where the plugin's hooks run, opened away from the vault, "activate" stopped at the hook's "no vault reachable" even with the connector connected and working (2026-10-05).
- The gate now tries Tier 1, then Tier 2, then the connector, whose `activate` is the probe.
- The hook's line now reads "no local vault" and names the connector route.
- `activate` goes on to the connector instead of stopping.
- The gate fails only when none of the three answers, and its list of fixes names connecting the connector.

## v2026-10-05

### Improvement

**The connector's `activate` names every tool it serves**, and tells the model what a missing one means: claude.ai keeps the tool list it read when the connector was added, so tools from a later redeploy stay invisible until the connector is reconnected. A chat on a stale list now asks for the reconnect, where on 2026-10-05 it reached for the Obsidian server's `vault_list` instead.

## v2026-10-03 Rev. A

### Bug fix

**Conformance's stale-stamp advisory no longer reads a moved file as a changed one, and reads accented file names.** A file moved today is now compared with its version at the old path at midnight, found through git's rename detection, so a pure move is silent while a move with an edit, or a plain edit, still reports. Git had been writing accented paths escaped, so an edited note with an accent in its name never matched the check; it now does.

## v2026-10-03

### Bug fix

**`release_check.py` finds the vault from the files it checks, not from where the script sits.** It assumed the plugin lived four folders inside the vault, so every installed copy, and every run through the Tier 2 runner, reported each wikilink as resolving to no file. It now looks above the files, then above the working directory, and with no vault says the wikilinks were not checked.

## v2026-10-02 Rev. A

### New feature

**The connector works under the same rules as every other surface, with the same file primitives as Tier 2.** `rules/surfaces.md` gains a Connector column beside Tier 1 and Tier 2, under one Never list that the connector also checks in code. New tools:
- `vault_list`: a folder's notes and subfolders, as far as the reading rules open it.
- `vault_write`: a whole note; never an existing source.
- `vault_edit`: one exact passage of a skill's file, with its CHANGELOG line.
- `source_set` and `source_callout`: ports of `source_write.py` `set` and `callout`, held to the Python by parity tests on LF, CRLF, BOM, bare-form and untitled files, and to `hash_source.py` for the content hash.
- `append_history`: ledger entries, parked in `augment_wiki/history.pending/`, because GitHub cannot append to a file. `compact_index.py` now merges them first, and DREAM runs it as phase 0.

Every connector write is one commit against the head it read, through GitHub's `createCommitOnBranch`; a memory card and its index now land together. What the connector still cannot do is run scripts, so process, mint and dream say so through it and name the surfaces that can, a Claude Code session on the vault from the Claude app among them.

### Improvement

- The per-prompt recall counts generic vault and tool words ("connector", "write", "file", "note"...) at a third, so they confirm a card but cannot carry it alone. "Can the connector write files" no longer names the Coda card.
- DREAM rebuilds the upload packages of vault-held skills nightly (`package_skill.py --all`).
- Conformance reports parked ledger files.

## v2026-10-02

### New feature

**Every memory card reaches the session, and the ones a prompt is about are named.** Session start (`memory_context.py`, and the connector's `activate`) now lists every active card, project-scoped first, then global, then cards scoped elsewhere. Scope orders the list and labels the card; it no longer filters. Before this, a card scoped to a client or a skill matched no session at all: a Code session is opened on the vault and Chat names no project, so on 2026-10-02 the socials and fee-table cards had never been loaded. `memory_recall.py`, a new UserPromptSubmit hook, names up to three cards the prompt is about by its rare words in their titles, keywords and summaries, and stays silent on a prompt that matches nothing distinctive. In Chat, `activate` and the connector's instructions ask for the same search before any task that names a tool, a format or a skill. Nobody is asked whether to use memory; the card is applied and named.

**Skills can keep their rules in the vault.** `config.yaml` declares a skills root (`skills: root:`). Each skill there has its own folder: a thin SKILL.md, the `references/` it reads live on every use, a CHANGELOG.md of approved rule changes, and `dist/<skill>.skill`, which the new `package_skill.py` builds for upload deterministically. The root stays out of the wiki's scope. The connector's `vault_read` reads it anyway, so a skill on the phone reads the same rules as one in Code. Feedback that changes a rule is proposed as lines and applied on approval: from Code to the file, from Chat as a `memory_offer` correction that the sweep applies. It is never a memory card. Conformance reports skill-folder problems as advisories. `reference/skills.md` holds the convention.

### Improvement

**The memory writers refuse the shapes that turned a card into a second copy of a skill.**
- A body over 3,000 characters is refused, in Python and in the connector alike; every legitimate card in the vault is under it.
- Every card write regenerates `index.md`, from one renderer shared by both writers and pinned by a parity test, so the index never shows a summary the card no longer has.
- `gen_memory_index.py` flags as UNSTABLE a card edited more than three times in seven days, and `verify` rehomes what keeps moving.
- `remember` gains a split act: a lesson that carries a fact becomes a method card plus an offer of the fact.
- Python offers take `--kind` and `--target`, as the connector's do.

**One front door each way.**
- `answer` runs the memory search beside the vault search when a question is also about how the work was done, under its own heading and never as evidence.
- `write` owns a rule the person sets for a skill's output, as an approved edit to that skill's reference file; `remember` sends it there.
- `verify` opens with five lines of what Claude learned that week.
- The routing tests gain three "keep this" cases: one content, one method, one skill rule. On 2026-10-02 the default model routed all 44 correctly. On the first run, the skill-rule case ("keep that rule for the socials") went to `remember`; `write` now owns a rule set for a skill's output, as an approved edit to that skill's reference file.

## v2026-09-29 Rev. A

### New feature

**A capture is checked against the vault before it is filed.** `similar_notes.py --sources` scores a draft against in-scope sources and the inbox as well as the wiki, never reading an out-of-scope, unruled or ignored folder, and WRITE capture runs it as step 0, offering a comment on the existing source instead of a second copy. The source cut-offs were calibrated on the vault itself: an exact copy scores 0.99, a two-sentence paraphrase 0.45, new material under 0.15, and from 0.60 up the best match between existing sources was almost always a real duplicate (a sync-conflict copy, a `-AA-mdh` twin, a v2 beside its v3).

**Wiki notes carry the names their sources use.** `aliases:` holds two to four names, each found in one of the note's own sources, so a note titled in English is found by the Dutch or French its sources use. `apply_aliases.py` is the only writer and refuses a name no source carries; PROCESS sets them on new and rebuilt notes, DREAM phase 6 backfills twenty a night, and conformance counts what is left (185 notes at release).

**A search index for searches that cannot open files.** `gen_search.py` writes `augment_wiki/search.json` at the end of DREAM phase 7: titles, aliases, keywords, a one-line summary and cited sources per note, and the in-scope sources with the notes citing them, already tokenised. The connector's `vault_search` reads it, and its `capture_note` names likely duplicates.

**Routing tests for the skills.** `evals/routing/` holds 41 requests, three or four per skill, phrased the way a person would type them, graded on which skill Claude loads, with the memory/content boundary weighted in: a client's requirement must reach `write` and not `remember`, a tool quirk `remember` and not `write`. Run with `claude plugin eval . --ablation none --tag routing --scaffold`. On 2026-09-29 the default model routed all 41 correctly; Haiku routed 23, confusing the sweep with the nightly cycle, recall with answer, and a client's drawing convention with the person's own. Those descriptions are sharpened in this release, below, and the suite is the check.

### Improvement

**Eight skill descriptions name their neighbours**, against the routing tests: the weekly sweep is `verify`, not `dream`; digesting particular sources is `process`; how Claude did something before is `recall`, not `answer`; a client's or project's requirement is `write`, not `remember`. The default model routes all 41 test requests correctly before and after; Haiku went from 23 to 26.

**Accents fold in the memory tokeniser**, so `réemploi` and `reemploi` are one word; no card's duplicate report changes.

**One resolver for source ids**, `_gen_util.source_path`, used wherever a script opens a source by id. No behaviour change; it is where a later read-only mounted source root would be resolved.

## v2026-09-29

### Improvement

**The sweep sees the memory layer's state even on a night the cycle skips it.** `gen_verify_queue.py` now writes a generated Memory section from `gen_memory_index.py --check`, so `LIKELY SAME`, `DECAY`, `OFFER` and `DEFECT` lines reach the queue on every regeneration; on 2026-09-28 and 2026-09-29 the nightly cycle skipped phase 7b and nothing showed it.

## v2026-09-28

### Bug fix

**Desktop Chat never starts a plugin's own MCP server, so `augment-runner` is registered there by hand.** `rules/surfaces.md`, `activate` and the Desktop section of `docs/getting-started.md` had said the plugin supplied it and sent a missing runner to a connector toggle that cannot exist; they now give the working setup: a clone of the plugin, the runner in `claude_desktop_config.json` with full paths, PyYAML for the exact interpreter with `pip install --user` rather than pipx, and a terminal test before Desktop.

### New feature

**A remote connector for the web and the phone.** `connector/` is a Cloudflare Worker that serves the vault over MCP to Claude on the web and the mobile apps, through GitHub. It loads and writes memory with the same refusals as `memory_write.py`, searches wiki titles and source paths, reads what the vault's own scope rules allow at request time, and captures create-only into the inbox; comments and corrections are parked as offers for the sweep. GitHub sign-in proves identity only, a fine-grained token limited to the one repository does the reading and writing, and tokens are issued only to Claude's callback hosts. The memory and scope logic is ported from the scripts, and parity tests run the Python beside the port. Deploying it changes nothing in the plugin as installed; it shipped ahead of this release, which names it in `rules/surfaces.md` as the route for the web and the phone.

## v2026-09-27

### New feature

**A memory layer for how the work is done, kept apart from what the archive says.** `augment_memory/` sits beside the wiki and holds cards of four types: how a tool, connector or MCP server really behaves, the person's output and file conventions, reusable snippets, and working procedures. The boundary is one test, whether the thing would still matter without Claude; anything that would is content and is offered to the source layer as an assisted note instead, so memory never duplicates the notes. It has no ledger, since nothing is compiled from it, and its generated `index.md` stays separate from the wiki's. The contract is `reference/memory.md`.

**Three skills work it.** `remember` writes a card through `memory_write.py`, which refuses a near-duplicate of an active card and names it, so relearning something reinforces the existing card instead of adding a second. `recall` searches the cards with `memory_search.py`. `activate` does in Chat what the hooks do in Code: confirms the tier, checks freshness and loads the memory, and takes a conversation off the record on request.

**The cards that apply are loaded at session start, and again after a compaction.** `memory_context.py` runs as a second SessionStart hook, puts cards scoped to the project the session is opened on first, then global ones, within a 6,000-character budget. It is silent outside a vault.

**The cycle consolidates memory; the sweep decides what leaves it.** DREAM phase 7b regenerates the index, merges likely-same pairs by supersession and reports decay proposals and waiting offers. VERIFY step 2b routes offers into the source layer through `write` capture, archives what decayed, and proposes a settled preference for the person's standing preferences and a reused snippet as a skill.

### Improvement

**`augment_memory/` is structural, like `augment_wiki/`.** It is never counted as undeclared, never listed as an undecided folder, never a source to conformance, and `source_write.py` refuses to write into it.

### Configuring

An optional `memory:` block in `config.yaml` overrides the defaults: `enabled` (true), `index_cap` (150 index lines), `inject_chars` (6000) and `decay_days` (180). Without it, memory runs on the defaults as soon as the first card is written.

## v2026-09-26

### Improvement

**A near-duplicate is caught before it is minted, not after.** `similar_notes.py` scores a candidate's title and drafted opening against every note with the relations view's own TF-IDF, and PROCESS step 6 and MINT step 2 now run it. The near-duplicate that reached the index on 2026-09-17 scores 0.468 against its original, well past the 0.30 LIKELY SAME line.

**A move that also renamed the file is detected.** When no file keeps the missing source's basename, `detect_changes.py` falls back to a single unindexed file with the same content hash under the same scope path, and still refuses anything ambiguous.

**Procedure-template words no longer count as shared content.** Goal, preconditions, steps and output are in every procedure by construction and kept one generic cluster resurfacing for five nights. Measured against every ruling on record, two more confirmed pairs clear the candidate floor and two fewer declined ones do.

## v2026-09-25

### New feature

**The vault is reachable from Claude Desktop's Chat tab, at full parity.** Chat has no shell, so a Tier 2 (`rules/surfaces.md`) works through two MCP servers on the person's machine. Obsidian's Local REST API reads, searches and writes whole notes, and runs Obsidian Git for pull and commit. `augment-runner`, new and bundled in the plugin, runs the pinned scripts beside the vault, appends to the ledger and holds scratch files. Every operation available in Tier 1 is available there, and the rule maps each one. Setup is in `docs/getting-started.md`.

**The tier is confirmed before any vault work, and a missing one stops the work.** In Code and Cowork, `detect_tier.py` runs as a SessionStart hook and puts one line in context. In Chat, which runs no hooks, the first vault operation of a conversation probes. When neither tier is reachable, the skill names the missing piece and asks the person to connect before going on. A `vault_path` setting lets a Claude Code session opened on another project reach the vault as Tier 1, and the freshness hook follows it there.

**`source_write.py` is the one writer into a person's source, in both tiers.** It sets a system key (status, `created:`, `updated:`, `assisted_by:`) and refuses a write that would move the content hash. It also places a `[!ai]` or `[!note]` callout, and refuses one that would alter existing text. Sessions used to improvise these writes inline, and a surface without a shell could not make them byte-exactly at all.

### Improvement

**Conformance reports a ledger that lost lines.** `ledger_guard.py` checks that `history.jsonl` stayed append-only across the last 200 commits, merges included. The case is not hypothetical. On 2026-09-24 an editor-side merge kept its local tree and dropped a pushed PROCESS pass, twelve ledger lines with it, and no other check could see the loss, because the index recompacted cleanly from what was left. It is an advisory, so the nightly cycle still completes. An entry carrying `"acknowledges": "<sha>"` clears a loss once it is repaired.

### Bug fix

**`rules/write-flow.md` gave `rewrite_check.py` the wrong arguments.** It takes the rewritten file and an optional revision, `HEAD` by default, not an old and a new file.

## v2026-09-24

### Improvement

**The content hash excludes the frontmatter whole.** It used to exclude five named lines, which made every metadata write a hazard: a status write had to be a byte-exact line insert, and giving a bare-form file a fenced block shifted its hash, which happened three times, once reaching the ledger before it was caught. Now the body alone is hashed, so how a source's metadata is written stops mattering. Existing vaults re-stamp once with `migrate_hash_v2.py`.

### New feature

**A cited source carries its backlinks.** `sync_backlinks.py`, run by the nightly cycle after compaction, keeps a `wiki:` line under `augment:` naming the notes that cite the source, mirroring the index as `#linked` does; conformance advises where the two disagree.

### Bug fix

**Conformance reads the bare declaration form**, which it used to flag as untagged, and **its stale-stamp advisory ignores metadata-only edits**, compared by content hash against the file as it stood at midnight, so a status or backlink write no longer reads as the person forgetting to update `updated:`.

### Migrating

Run the cycle first, so no source has drifted, then `migrate_hash_v2.py <vault>` as a dry run, `--apply`, `compact_index.py`, and `sync_backlinks.py`. `detect_changes.py` should report zero drift both after the migration and after the backlinks are written; the second is the test that the writer touched frontmatter only.

## v2026-09-23

### Improvement

**`detect_changes.py` reports a likely rename instead of bare `MISSING`.** Where a missing source's recorded hash matches exactly one current file under its own scope path, it now prints `LIKELY RENAME -> <path>` rather than `MISSING`. This never resolves the rename; recording one stays VERIFY's call. It only saves the sweep from re-deriving the same glob-and-hash check by hand, which an 182-file, 34-source case (2026-09-22) needed a one-off script to do.

**The declared-folder backlog excludes a pending rename's new path.** Without this, a rename's new half could surface as ordinary `#to-process` work and get harvested a second time before VERIFY confirmed the rename, since the old path's `produced` list is never consulted when a different id is read as new.

### Bug fix

**DREAM phase 1 now states a rule for a `#processed` source that drifts with `produced: []`.** It previously had no treatment for this case: the drift-to-`#stale` rule only fires on a non-empty `produced`, and an explicit `#processed` tag sits outside PROCESS's `#to-process` scope regardless of what the content now says, so the source went invisible to every later drift too. Eight occurrences across seven cycles reconstructed the same ad hoc treatment (re-read, decide, re-stamp) from precedent each time. The phase now states it: always re-examine for extraction-worthiness, always re-stamp the hash regardless of the verdict, and report to VERIFY where the content argues for a full re-tag rather than a one-off read.

## v2026-09-16

First release as a plugin. The system ran for two months as a single skill with its contract and operations living inside the vault it governed; this release separates the method from the instance and rebuilds the method around one verb per skill.

### New feature

**Seven skills plus a dispatcher**, each one verb, replacing a router that named ten operations and told the session which prose files to read for each. Three merges: retrieval folded into `answer`, and capture, comment and correction folded into `write`, since all three write into the person's own layer under one set of hard rules and differ only in what they put there.

**Layered loading replaces the tier table.** Each skill names the rules and reference fragments it needs, so a read-only question no longer pays for the compiler's contract. The dispatcher carries the routing table and the hard rules and nothing else.

**Schemas for the ledger.** `index.jsonl`, `history.jsonl` and `config.yaml` now have JSON Schema definitions, so a line can be validated rather than trusted.

**Hooks ship with the plugin**, gated on the vault marker so they exit silently in projects that have no wiki. Previously they lived in one vault's settings and worked only there.

### Improvement

**The contract is decomposed.** What was a single 556-line file covering twelve subjects is seven fragments split on its own section boundaries: layout, note shape, statuses, provenance, links, scope and the ledger, hubs and views.

**The incident record retires.** Its rules were folded into the files that carry them, phrased as rules rather than as dated cases, with a half-sentence of reason only where a rule looks arbitrary without one. Rules superseded since are dropped.

**`config.yaml` gains `plugin_version`**, recording which release last compiled a vault, and conformance compares it against the installed plugin. A mismatch is reported as an advisory rather than compiled over, and a vault declaring nothing is told that a release change cannot be detected for it.

**The layout separates content from method.** Sources move under `notes/`, the wiki becomes `augment_wiki/`, and the two sit beside the plugin at the vault root. `config.yaml` gains `source_root`, which is stripped from every context name and grouping for display, so `sources.md` headings keep the anchors that `further_sources:` points at.

**Three scripts retire.** The skill builder and the skill checker existed to package an unpacked skill into a zip and detect drift between the two; a plugin is the deployable unit, so the class of bug they guarded stops existing. The system exporter filtered a private vault into a public fork of itself, which is what publishing the plugin as its own repository now does structurally.

**The publish guard points at the plugin.** It used to guard a manifest of vault files copied into a public fork. It now guards the plugin tree, which is the surface that actually ships, and the leak terms are still derived at run time from the index rather than written down.

**Conformance becomes a vault check.** The changelog-currency and future-heading checks moved out with the changelog itself, and the write-flow section-reference check reads the rules file from the plugin root while still scanning the vault.

### Bug fix

**The publish guard no longer poisons itself.** It derives part of its denylist from scope-rule paths, so a rule on a structural folder split on the underscore and put the product's own name into the list, after which every published file mentioning it read as a client-identity leak. The product's own name and its directory words are now excluded permanently rather than folder by folder.

**The link example matches the vocabulary.** The contract's own example still showed a link type dropped when the vocabulary went from five types to three. It now uses `related` with the narrower word at the head of the reason line, which is what the rule says to do.

### Migrating an existing vault

Source ids carry the full vault-relative path, so moving the tree rewrites every id in the ledger. **Translate in place rather than starting a fresh ledger**: a genesis snapshot keeps the current state and loses the record of how it got there, which is the one thing an append-only log exists for.

Copy `history.jsonl` aside verbatim first, under a dated name, and never touch it again. Then translate the live copy by whole path values only, never by substring, so a path mentioned inside a `note` field stays as the record of what was written at the time. Append one marker line recording the rule, the archive's hash and its line count.

Three checks say whether it worked. The inverse translation must reproduce the archive byte for byte. `compact_index.py` must rebuild the translated index from the translated history exactly, which is an independent agreement between two files translated separately. And `detect_changes.py` must report **zero drift**: paths changed, content did not, and a single drifting hash would mean a source was touched when it should only have moved.
