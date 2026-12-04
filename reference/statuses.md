# Statuses

**The source layer is the person's. The system maintains a source's status line and nothing else:** its body is never edited, and an `#excluded` source is never processed, with no reasoning around it. Wiki statuses, by contrast, are build states the system owns outright.

## Source notes

The first two are the person's declared intent. The rest are written by the system.

| Tag | Meaning | Set by |
|---|---|---|
| `#to-process` | queued for processing | person |
| `#excluded` | never process, permanent exclusion | person |
| `#held` | the person's hold on a source in the backlog: it waits, and does not wake the nightly consolidate phase | person |
| `#processed #linked` | processed, and at least one wiki note cites it | `process`, through `sync_source_state.py` |
| `#processed #unlinked` | processed, but no wiki note cites it | `process`, through `sync_source_state.py` |
| `deleted` (index only) | the file was removed from the source tree by the person | `record_rename.py`, nightly or at the sweep |
| `renamed` (index only) | the path was retired on a rename; a fresh entry carries the new path | `record_rename.py`, nightly or at the sweep |

The status carries two dimensions so both are filterable at a glance: a **lifecycle** tag and, for a processed source, a **linkage** tag. The linkage mirrors what the index already knows and is duplicated onto the source only so the person can filter unlinked material directly in their editor.

**Holding a backlog source is a ruling written on the source.** `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/source_write.py" <vault> set <path> augment "#held"` (the connector's `source_set` does the same); the nightly plan then counts it as held, not as work, and a held or excluded source is reported apart from the unprocessed. Removing the tag, or setting `#to-process`, releases it. An open or held queue item that names the source holds it too, but only while the item lives; the tag is what lasts.

`#excluded` is the confidentiality escape hatch. Client-sensitive material is excluded by declaration, not by hoping the compiler behaves.

**Writing a source's frontmatter is metadata, not a content edit.** The rule that the system never writes into a source governs the body, the words the person wrote, not the block above it. The frontmatter is excluded from the content hash whole, so setting a status changes nothing the wiki depends on. Write it in a fenced `---` block; a file carrying only bare declaration lines, the older form, is given a block on its next write, which the hash does not see.

## Backlinks

**A cited source carries a `wiki:` line directly under `augment:`, naming the notes that cite it**, as wikilinks in the same form a wiki note uses for its own `sources:`. It mirrors the index's `produced` list exactly as `#linked` mirrors whether that list is empty, and exists for the same reason: so the person can see from inside the source, in any editor, what the wiki made of it. A source nothing cites carries no line, since `#unlinked` on the line above already says so.

The line is written by `scripts/sync_source_state.py` (formerly `sync_backlinks.py`), never by hand and never by a compiling operation directly: the cycle runs it after compaction, and it adds, rewrites or removes the line wherever the mirror has fallen out of step. The same script writes the `augment:` line above it from the index (`#processed #linked` when the source has citing notes, `#processed #unlinked` when it has none), so a source never carries a backlink without its status; a value whose first tag is `#processed` is the system's own and is corrected, while a status the person set that disagrees with the index (`#excluded`, `#to-process`) is kept as the person set it and reported as a `CONFLICT`, while the `wiki:` line is still mirrored. It is the one downward link a source carries, and it is the system's, in the system's own block, which is why it does not breach the upward-only rule in `layout.md`.

## Renames and deletions

**A source the person renames keeps both paths in the ledger.** The new path gets a fresh entry carrying the old one's hash, processed date and produced list, so nothing reprocesses over a move that changed no content, and the old path is recorded `renamed` with a pointer to the new one rather than dropped. An id here is a path, so a rename is a new id, and recording only the new one would lose the fact that the archive ever held the old. Every note citing the old path is repointed in the same write, and where the basename changed its citation text is rewritten too, so no note is left citing a retired path; conformance reports one that does as a defect.

**A source the person deletes is recorded `deleted`, not dropped.** This is an index state only, since there is no file left to carry a tag, and the entry keeps its last known hash, processed date, produced list and a deletion date. Removing the entry would be the one thing the system never does, because the ledger's value is that it can say what the archive held and when.

**Both are recorded by one command, `scripts/record_rename.py`, and never by hand.** A file leaves this vault only because the person deleted or moved it, mostly in Obsidian, so the nightly cycle, which first sees it gone, records it unattended (`--from-detect --auto --run <run-id>`), each write carrying the run id and listed for the sweep's audit:

- **an exact rename**, a missing source whose hash matches exactly one unindexed file under the same scope path;
- **an edited rename**, one candidate keeping at least 80% of the old file's lines, when git also shows the move; the new hash is recorded and the citing notes are marked `#stale`, for the same night's rebuild;
- **a move across scope folders**, no candidate under the scope path but exactly one unindexed file anywhere in the vault carrying the hash, when git shows the move and config declares the new folder in scope; any other vault-wide match (no git evidence, out of scope, several) is listed for the sweep, never a deletion;
- **a deletion**, a missing source with no exact-hash candidate anywhere in the vault, its citing notes keeping the citation as a record of what was read.

**An exceptional deletion is recorded and signalled**: a declared folder or subfolder emptied, five or more sources gone in one night, or a source wiki notes cite. The command queues the signal itself, a `Q` item the cycle copies into its report and the next briefing, naming the commit that removed the files and the `git restore --source=<commit>^ --worktree -- <paths>` line that brings them back unstaged, so a mistaken bulk delete is noticed while it is cheap to undo. **Only an uncertain rename is queued for the person**: several candidates, an edited rename git does not show (as on a shallow clone), or a vault-wide match git does not show or that lies out of scope. Recording it follows their answer (`record_rename.py <vault> 'OLD' '=>' 'NEW'`, the line the command prints for a single match).

A recorded write is reversed by recording the reverse, never by editing the ledger, since the disk still shows the move: `undo_run.py` prints the commands for a night's renames and deletions; none of them stages anything, and `sweep_close.py` commits the files the ledger records as moved, restored or deleted. A recorded path back on disk is reported `REAPPEARED` and re-activated with `--restore PATH`.

Where a deleted source **produced wiki notes**, the citation kept overnight is the least destructive of three honest options, and the sweep may still choose another: keep the note and let its citation stand as a record of what was read, rebuild it from the remaining sources, or supersede it (`--deleted OLD --keep|--rebuild|--supersede`). The derived layer must not quietly repair itself around a source the person chose to remove.

## Undeclared

**A source carrying no status tag is undeclared only where no folder rule reaches it.** A `default:` on a scope rule is a declaration the person made for every file under that path, taken once at the folder level instead of file by file, so a file inheriting it is declared and is read without looking for an inline tag. An explicit tag on the file always wins over the default, so a source that must be treated differently from its folder says so on its own line.

What is genuinely undeclared is a source no rule resolves: one in a folder that is in scope but sets no default, or in a folder nobody has ruled on.

Undeclared is never processed and never quietly reclassified. Treating it as `#to-process` would sweep material into the wiki that nobody chose to expose, which in an archive holding client work is the more dangerous error. Treating it as `#excluded` is safer but still wrong, because it converts "not yet considered" into "deliberately excluded", and those two must stay distinguishable.

**Absence of a decision is not a decision.** Count undeclared sources and report them rather than acting on them. Declaration happens in bulk at the sweep, alongside the addresses the person is already assigning.

This matters most at the start. An existing archive is entirely undeclared, so pointing the cycle at one must produce a report of how many sources await declaration, never silence.

## Wiki notes

Build states, not approval states. Nothing here records human endorsement, because there is none.

| Tag | Meaning |
|---|---|
| `#current` | compiled from its sources as they now stand |
| `#stale` | an input changed after compilation, rebuild queued |
| `#flagged` | the person raised an issue, correction pending |
| `#contested` | a tension, deliberately unresolved |
| `#superseded` | replaced, links to the replacement |
