# Surfaces

**Every operation runs on a confirmed tier, and both tiers can do everything.** The method does not change with the surface; only the hands it works through do. A skill never starts vault work on an unconfirmed tier, and never falls back to a partial mode that quietly skips a script, a ledger write or a push.

Read the gate, then the one section for the tier it confirms: `Tier 1, the filesystem`, `Tier 2, Obsidian` or `The connector`. Each says how every step a skill names is done there.

## The gate

Run it before the first vault operation. How often depends on the surface.

- **Code and Cowork.** A SessionStart hook has already put one line in context: `AUGMENT TIER 1: …` or `AUGMENT: no local vault …`. Trust it for the session. The second form means no vault on disk, not no vault: go on to the connector, below. A second hook has loaded the memory cards that apply (`reference/memory.md`). Probe again only if a vault call fails.
- **Chat.** Hooks do not run there, so the first vault operation in a conversation probes, or the person starts with `activate`, which also loads the memory: call `augment-runner` `status`, then read `augment_wiki/config.yaml` through the Obsidian MCP. Both must succeed. Later operations in the same conversation rely on that result and re-probe only on a failure.
- **Which tier.** A shell plus the vault on disk is Tier 1, and Tier 1 wins whenever it is available. No shell, with `status` READY and Obsidian answering, is Tier 2.
- **The connector.** When neither answers and the augment connector's tools are in the session (Chat on the web or the phone, or any session opened away from the vault), its `activate` is the probe: it names the commit it reads and loads the memory. From then on every operation works through the connector's section below. Tier 1 first, then Tier 2, then the connector: a local tier, when there is one, runs the scripts the connector cannot.

**When the gate fails, stop and ask the person to connect.** The gate fails only when no tier answers, the connector included. Say which piece is missing and the one step that fixes it, then wait, and resume only when the person confirms. The missing piece is one of these:

- The augment connector is not connected to this conversation: Settings, Connectors in claude.ai, then a new conversation. If it is connected but tools are missing from the list, claude.ai holds a stale copy of its tools: reconnect it.
- Obsidian is not running, or its Local REST API plugin is off.
- The Obsidian MCP is not configured in Desktop.
- `augment-runner` is absent from the conversation. In Chat it is never supplied by the plugin: it must be registered in `claude_desktop_config.json`, then Desktop quit fully and a new conversation opened, since connectors attach when a conversation starts. There is no toggle to enable it otherwise.
- The runner reports no vault: `AUGMENT_VAULT` in Desktop's config (Chat) or the plugin's `vault_path` (Code, Cowork) is unset or wrong.
- PyYAML is missing for the exact Python that runs the runner. On macOS that is usually `/usr/bin/python3`, and the fix is `/usr/bin/python3 -m pip install --user pyyaml`; pipx does not make it importable.

Do not start the operation, and do not answer from memory or from an earlier read, since that is the stale read the freshness rule exists to prevent.

## Tier 1, the filesystem

A shell next to the vault: Claude Code opened on the vault (on the person's machine or in the cloud), Claude Code in another project with the plugin's `vault_path` set, or Cowork with the vault folder attached. Everything the skills name is done as written:

- Scripts run as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<script>.py" <vault> …`; a scratch file is any file outside the vault.
- Files are read and written directly; notes on a topic are found with `vault_query.py <vault> "<words>"`.
- Git runs in the vault: `git pull`, `git commit` + `git push`, and `git fetch` + compare (freshness) through `check_freshness.py`.
- Every ledger line goes through its command (`note_record.py`, `record_rename.py`, `run_marker.py`, `sweep_queue.py`, `observe.py`), never by hand.

**Usage is the one write a read-only operation makes, on every surface.** In Tier 1 a hook records each wiki note and memory card read, and the Stop and SessionEnd hooks commit them as one `USAGE:` commit touching only `augment_wiki/usage.pending/`; the skills add what they cited or applied. Nothing in a note, a card or the index is written by it.

A writing operation closes with `compact_index.py` and `sync_source_state.py`, the views regenerated, `conformance.py`, then the commit and push. A `LEDGER LOSS` advisory from conformance is handled as `Tier 2, Obsidian` sets out, since an editor-side merge is its usual cause.

## Tier 2, Obsidian

No shell, as in the Desktop Chat tab. Two MCP servers stand in for it, on the person's machine:

- **Obsidian's Local REST API MCP**, set up by the person in Desktop (`docs/getting-started.md`): reads, searches, writes whole notes, and runs Obsidian commands, which is how git is reached, through the Obsidian Git plugin.
- **`augment-runner`**, a script in this plugin (`scripts/runner_mcp.py`): runs the pinned scripts beside the vault, appends to the ledger, and holds scratch files. **Chat never starts a plugin's own MCP server**, so there the person registers the runner by hand in Desktop's `claude_desktop_config.json`, beside the Obsidian entry, pointing at a clone of the plugin and giving the vault as `AUGMENT_VAULT` (`docs/getting-started.md`). The plugin starts it itself only in Code and Cowork, where it reads the plugin's `vault_path` setting.

Each step a skill names, done in Tier 2:

| The step (as Tier 1 writes it) | In Tier 2 |
|---|---|
| `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/X.py" <vault> args` | `augment-runner` `run_script`, `script: "X"`, `args: [".", …]`. Paths in arguments are relative to the vault. |
| A scratch file, such as a draft to put through `release_check.py` before it is written | `augment-runner` `scratch_write`, then pass `scratch/<name>` as the argument. |
| Read a file, list a folder | `vault_read`, `vault_get_document_map` |
| Find notes on a topic (`vault_query.py`) | `run_script vault_query [".", "<words>", …]`; `search_simple`, or `search_query` for structured queries, to grep full text |
| Write a whole wiki note, new or rebuilt | `vault_write` with the complete content |
| Capture a **new** source note (WRITE capture) | `vault_write` to a path that does not exist yet, frontmatter included |
| Set a source's `augment:`, `created:`, `updated:`, `assisted_by:` | `run_script source_write [".", "set", path, key, value]`; a processed source's `augment:` and `wiki:` only through `run_script sync_source_state` |
| Put a `[!ai]` or `[!note]` callout on a source (WRITE comment) | `run_script source_write [".", "callout", path, "--kind", …]` |
| Change a skill's rule (`reference/skills.md`) | `vault_write` of the reference file, its CHANGELOG line with it |
| Write a ledger line: a source or note, a rename or deletion, a run marker | `run_script note_record`, `record_rename`, `run_marker` (script names without `.py`); a line no command builds through `augment-runner` `append_history`. Each checks the write profile and refuses a malformed line. Then `run_script compact_index`. |
| Apply, remove or dismiss a convergence pair; write aliases | `run_script apply_keywords [".", "--reason", …, "--run", id, pairs…]`, `run_script dismiss_pairs [".", "--note", …, pairs…]`, `run_script apply_aliases [".", slug, …, "--reason", …]` |
| Add, answer, hold or resolve a queue item or an observation, write the run log; log a system observation | `run_script sweep_queue [".", "answer", id, "approve", "--channel", "sweep"]` (likewise `resolve`, `resolve --observation`, `log --text`); `run_script observe [".", "add", "--where", …, "--what", …, "--fix", …]` |
| Close a sweep | `run_script sweep_close [".", "--summary", …, "--no-commit"]` (everything up to the marker, committing nothing), then `obsidian-git:commit-and-sync` |
| `git pull` | `command_execute` `obsidian-git:pull` |
| `git commit` + `git push` | `command_execute` `obsidian-git:commit-and-sync` |
| `git fetch` + compare (freshness) | `run_script check_freshness` (it fetches locally, and never pulls) |
| Write, confirm or supersede a memory card | `run_script memory_write [".", "add", …]`, never `vault_write` into `augment_memory/` |
| Record usage (which notes were opened, cited, applied) | Opens are not visible to the plugin through Obsidian's MCP; citations through `run_script usage_log [".", "--kind", "cite", "--op", "answer", slugs…]`, then `run_script usage_log [".", "--flush", "--end"]` before `obsidian-git:commit-and-sync` |
| Read or rewrite a skill's own memory (`<skills root>/<skill>/MEMORY.md`) | `run_script skill_memory [".", "get", skill]`; `run_script skill_memory [".", "set", skill, "--body", text]` |
| Save, read or find a session record (`augment_sessions/`) | `run_script record_write [".", "write", …]`, `[".", "get", id]`, `[".", "search", words…]`; never `vault_write` into `augment_sessions/` |
| The morning briefing | `run_script gen_briefing`, write the note with `vault_write`, `run_script render_briefing`, then publish where an Artifact tool is in the session |
| Search memory, load it at the start of a conversation | `run_script memory_search [".", words…]`; `run_script memory_context [".", "--project", name]` |

**Never do these in Tier 2.** They rest on this rule, where the connector refuses each in code:

- Write an existing source with `vault_write`, `vault_patch`, `vault_append` or `vault_edit`. Rewriting the file is exactly the read-and-rewrite of the person's text the method forbids. Source writes go through `source_write.py` only, which is also the Tier 1 path.
- Edit `history.jsonl`, `index.jsonl` or the curated tail of `verify-queue.md`. Ledger lines go through the commands in the table, the queue through `sweep_queue`.
- Delete or move anything (`vault_delete`, `vault_move`). Nothing is deleted, and a rename is the person's act.
- Write into a folder `config.yaml` ignores, rules out or has not ruled on, except the declared skills root and the inbox.
- Run `obsidian-git` commands beyond pull and commit-and-sync. Branch, reset, amend and raw-command commands rewrite history the ledger depends on.

**Freshness and the one writer.** Freshness is owed per task, as in `rules/freshness.md`:

1. Run `run_script check_freshness`.
2. If it reports behind, `obsidian-git:pull`, then re-run the check.

A writing operation also closes the same way in both tiers:

1. Run `compact_index` and `sync_source_state`.
2. Regenerate the views.
3. Run `conformance`.
4. Run `obsidian-git:commit-and-sync`, then confirm with `check_freshness` that the working copy is no longer ahead.

Obsidian Git is the only thing that commits in Tier 2. The runner never runs git beyond the fetch inside `check_freshness`, so the repository has one writer on that machine.

**A merge on the editor side can drop the remote's work without a conflict marker.** On 2026-09-24 an Obsidian Git merge kept the local tree whole and lost a pushed PROCESS pass, twelve ledger lines included. `ledger_guard.py`, which conformance runs, reports any commit whose `history.jsonl` lost lines from a parent. A `LEDGER LOSS` advisory goes to the person before anything else:

1. Re-record what the commit dropped, or rule it unnecessary.
2. Record the acknowledgement: `run_marker.py <vault> repair --field acknowledges=<sha>` (`run_script run_marker` in Tier 2).

## The connector

The remote connector (`connector/`, for Chat on the web and the phone) does the same actions under the same rules, over GitHub. It has every file primitive Tier 2 has; what it lacks is a script runner, since a Cloudflare Worker cannot run the plugin's Python. The two script writers every write path depends on, `source_write.py` set and callout, are ported into it and held to the Python by parity tests, as `memory_write.py` is.

Each step a skill names, done through the connector:

| The step (as Tier 1 writes it) | Through the connector |
|---|---|
| Any script, `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/X.py" …`, and the scratch files passed to one | Not available. Say so, and name the surfaces that can: a Claude Code session on the vault (also from the Claude app, in the cloud), Cowork, or Desktop Chat with the runner. |
| Read a file, list a folder | `vault_read`, `vault_list` |
| Find notes on a topic (`vault_query.py`) | `vault_search`, the same scoring (titles, aliases, keywords, summaries, and source paths unless `include_sources` is false; not full text; no type, status or source filter) |
| Write a whole wiki note, new or rebuilt | `vault_write`; in practice only inside process or mint, which need scripts |
| Capture a **new** source note (WRITE capture) | `vault_write` to a new path, frontmatter included, or `capture_note` for the inbox |
| Set a source's `augment:`, `created:`, `updated:`, `assisted_by:` | `source_set`, which checks the `augment:` value as the script does |
| Put a `[!ai]` or `[!note]` callout on a source (WRITE comment) | `source_callout`, which also parks the comment's ledger entry |
| Change a skill's rule (`reference/skills.md`) | `vault_edit` (one exact passage) or `vault_write`, with `changelog`: one commit |
| Write a ledger line | `append_history` only, checked against the same profile and parked in `augment_wiki/history.pending/` because GitHub cannot append; `compact_index.py` merges it at the next script-capable run, recording the file in `history.jsonl.merged` (usage files in `usage.jsonl.merged`), committed with the ledgers. The commands are not available. |
| Apply, remove or dismiss a convergence pair; write aliases; close a sweep | Not available (scripts). |
| Add, answer, hold or resolve a queue item or an observation | Not available: the queue is written only by scripts. Name the decision in the reply for the next sweep. |
| `git pull`, `git commit` + `git push` | Not needed: every read is the GitHub head, and every write is one commit, made against the head it read. |
| `git fetch` + compare (freshness) | Not needed; edits not yet synced from Obsidian are not visible, and `activate` says so. |
| Write, confirm or supersede a memory card | `memory_add`, `memory_seen`, `memory_update`, `memory_supersede`, never `vault_write` into `augment_memory/` |
| Record usage (which notes were opened, cited, applied) | Opens recorded by `vault_read` and `memory_get` themselves; citations and applied cards through `usage_cite` |
| Read or rewrite a skill's own memory (`<skills root>/<skill>/MEMORY.md`) | `skill_memory_get`; `skill_memory_update` |
| Save, read or find a session record (`augment_sessions/`) | `record_write`, `record_get`, `record_search`, never `vault_write` into `augment_sessions/` |
| The morning briefing | Not available (scripts); read the last one with `vault_read augment_wiki/view/briefing.md`. The published page ticks a line of Your three through `briefing_tick`, which writes one box per call in a dated briefing only (`vault_write` and `vault_edit` refuse briefings), and marks a For you item done through `briefing_done`, the one connector write that changes a line of a source: only the line the briefing's `<!-- done: <ref> -->` names, its box ticked or ` ✅ <date>` added, as the owner would in Obsidian |
| Search memory, load it at the start of a conversation | `memory_search`; `activate` |

**The connector refuses these in code**, as Tier 2 must by rule:

- Write an existing source with `vault_write` or `vault_edit`; source writes go through `source_set` and `source_callout`, the ports of `source_write.py`. One exception, checked in code: an inbox draft Claude captured may be replaced while it is still `#to-process`, carries `assisted_by:` and was last changed by the connector itself, since then no text in it is the person's.
- Edit `history.jsonl`, `index.jsonl` or the curated tail of `verify-queue.md`.
- Delete or move anything.
- Write into a folder `config.yaml` ignores, rules out or has not ruled on, except the declared skills root and the inbox.

## Which surfaces load what

- **Skills** load in Code, Cowork, and Chat on the web and in Desktop.
- **Hooks** run in Code and Cowork only, which is why Chat probes from the skill.
- **Local MCP servers** from the plugin, `augment-runner` among them, run in Code and Cowork only, never in Chat. Desktop Chat reaches a local server only through Desktop's own config, which is why the runner is registered there by hand.

So Tier 2 is a Desktop surface built from two hand-registered servers, and the web Chat has no local tier. The remote connector (`connector/`) serves the web and the phone with the same file primitives and rules as Tier 2, over GitHub, without the script runner. Script-built operations from the phone go to a Claude Code session on the vault, which runs as Tier 1 in the cloud.
