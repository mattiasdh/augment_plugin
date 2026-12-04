---
name: process
description: Use when asked to digest, compile or process sources into the wiki, rebuild a note whose sources changed, harvest dated decisions from project logs, or restyle notes after the writing rules changed. Runs unattended; its rules are hard constraints. Not one named note (mint), nor the night (dream).
---

# Process

Reads sources that resolve to `#to-process`, writes wiki notes. **The one skill that runs with nobody watching, so every rule below is a constraint rather than a preference.**

Confirm the tier before anything else, as `rules/surfaces.md §The gate` sets out: trust the session-start line in Code and Cowork, probe once per conversation in Chat, and stop and ask the person to connect when no tier is reachable. Through the remote connector alone (Chat on the web or the phone) this operation cannot run, since it is built from the plugin's scripts: say so in one line and name the surfaces that can, a Claude Code session on the vault (from the Claude app too), Cowork, or Desktop Chat with the runner. In Tier 2 every script call, file operation and git step below goes through `rules/surfaces.md §Tier 2, Obsidian`.

Read `reference/note-shape.md`, `reference/links.md`, `reference/statuses.md` and `reference/scope-and-index.md`, plus the writing rules for a wiki note as duties: `rules/write-flow.md §0. What this binds`, `rules/write-flow.md §The anchors`, `rules/write-flow.md §2. Pass 1, draft` and `rules/write-flow.md §3. Pass 2, read it back against the sources`, in the one pass `rules/write-flow.md §5. When the passes and anchors run` sets. Run the freshness check first.

## Duties in force

- **Fidelity, not correction.** Represent what the source says, including where it appears wrong. Record the observation, never fix the text.
- **Nothing unsourced.** Every sentence, body or link context, cites a source.
- **One house language.** Sources may be in any language; the note compiled from them is written in the language recorded in `augment_wiki/config.yaml`. Translation is part of compilation, not a change to the source, whose title keeps its own language in the citation. Keeping the wiki monolingual is what settles conceptual identity across languages at the point where meaning is read directly, rather than leaving it to a downstream similarity measure that is blind to the same concept in another tongue.
- **Reject empty labels and redundancy.**
- **Never resolve a contradiction.** Open a tension note instead.

## Pre-flight, before writing anything

Verification is not a later pass. A note failing any of these is not written, and the failure is logged for the sweep.

1. Every link target exists, or is being created in this same pass. **A link to a note that does not exist is a fabrication**, not a placeholder.
2. Every link context carries its source.
3. Every link type is one of the three in `reference/links.md`.
4. The title is ten words or fewer.
5. The note cites at least one source.
6. The status tag is one of the defined set.

Checks 1 and 2 exist because a composed link reads exactly like a considered one, and nothing downstream can tell them apart.

## Modes, and the reference each reads

Read the mode's reference when that mode runs, and only then; each is the procedure, and the duties, pre-flight and Never list here bind it.

| Mode | Runs | Read |
|---|---|---|
| **Extend** | on every pass, over sources resolving to `#to-process` | `references/extend.md` |
| **Rebuild** | on notes whose input set changed: `#stale` notes, and hubs past their threshold | `references/rebuild.md` |
| **Harvest** | on project logs declared for it, pulling dated decisions into the project entity without minting concepts | `references/harvest.md` |
| **Restyle** | when the writing rules change rather than the sources, from `restyle_queue.py` | `references/restyle.md`, with `references/rebuild.md` |

## Record every write

Each mode records the sources and notes it wrote with `note_record.py`, one ledger line each as it goes, then runs `compact_index.py` and `sync_source_state.py`; its reference gives the exact lines and the exceptions (a harvest log yielding no decision is not recorded). A source's `augment:` status follows from the index through `sync_source_state.py` and is never tagged by hand.

## Cost discipline

Link resolution and backlink upkeep are mechanical, done by pattern matching with no model call. Only extraction, context-writing and rebuilding are semantic. The existence check deserves the most thinking, since it decides whether a concept already exists under another name, which is a judgement about conceptual identity rather than string similarity, and it is the single check standing between a backlog and a wiki full of near-duplicates.

## Never

- Write into the body of a source note. Setting its declaration is metadata and is permitted; nothing else in the source may be touched.
- Rewrite a source file to change its status. A status write edits the frontmatter block only, giving a bare-form file a fenced block if it needs one, and never reads and rewrites the body, whose bytes and newline convention the hash depends on. The processed status is written by `sync_source_state.py` from the index, any other key with `source_write.py set`, never by hand or through a note-writing API.
- Process an `#excluded` source.
- Rewrite a body during extend. Mark it stale and let rebuild do it.
- Invent a link, or a link context, to fill a gap in the sources.
- Correct an error found in a source. Record it and move on.
