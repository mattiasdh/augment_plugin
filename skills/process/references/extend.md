# Process: extend

Read when extend runs, which is every pass over `#to-process` sources. The skill body's duties, pre-flight and Never list bind every step here.

**1. Scope.** Sources resolving to `#to-process`, whether by explicit tag or folder default. A folder-default source carries no inline tag, so do not look for one. Skip `#excluded` unconditionally. The guard against reprocessing is the index, a matching hash and processed date, never the presence of a tag.

**2. Detect changed inputs first.** Compare each in-scope source's hash against the index; where it differs, mark every note compiled from it `#stale` and queue a rebuild. Do this before extracting anything.

**3. Extract atomic units.** The smallest indivisible thing worth a note, one per note. A unit is a concept (an idea, principle, method, procedure or claim) or an entity (a person, place, organisation, product, tool or project). Classify it, because type and kind decide the folder, the body shape and the test it must pass. Ordered, tool-bound how-to is a `procedure` concept carrying a steps block, not a prose `method`.

**4. Rank by significance, deduplicate, then shorten.** Merge overlapping items before writing anything.

**5. Reject label-only items.** A concept must state what the idea is and by what mechanism it works. An entity must state what role it plays in the archive and what it connects. A unit answering neither test is a label, so drop it. For entities, resist biography: only what a source establishes belongs in the note, and general knowledge no source supports is a fidelity breach. A source that only enumerates named tools or links rarely supports a standalone concept and usually contributes as a secondary source to an entity note.

**6. Check existence.** Search the wiki for the concept, and score the candidate against it before writing anything:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/similar_notes.py" <vault> --title "<candidate title>" --text "<drafted opening>"
```

Pass the drafted opening, not the title alone: a title under-reads, since a different word form (under-occupied, occupancy) shares no token. A note scored LIKELY SAME is read before anything is written. The score informs the judgement and never replaces it, and a low score shows only that the wording is new.

Prefer extending an existing note over creating a near-duplicate. Where uncertain, say so rather than guessing, since a wrong merge costs more than a flagged doubt.

**7. Write or extend.** A new unit becomes a new note in its type's body shape, `#current`. An existing concept gaining a new source gets the citation added and is marked `#stale`, because its input set changed. A hub gaining a new source gets the link and an incremented unincorporated count, and is not marked stale. Give a new or rebuilt concept or entity its aliases in the same pass, two to four names its sources use in their own language, as `reference/note-shape.md` sets out:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_aliases.py" <vault> <slug> "name one" "name two" --reason "names the sources use"
```

The script refuses any alias no source carries; take that as a sign the name was translated rather than found, and drop it.

**8. Write link contexts** in the shape `reference/links.md` gives, each with its source. If the reason cannot be traced to a source, do not write the link.

**9. Record observations.** Where a source appears factually wrong, internally inconsistent, or contradicted by another, log it for the sweep. Do not alter what the note says.

**10. Record the source and every note written**, one ledger line each, then compact. The source's `augment:` status, `#processed #linked` where a note now cites it and `#unlinked` where none does, follows from the index through `sync_source_state.py`; it is never tagged by hand.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" <vault> wiki --rel <note path> --note "<what this write did>" --set compiled=<date> --set 'compiled_from=[{"source": "<path>", "hash": "<hash>"}]'
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/note_record.py" <vault> source --id <path> --kind <kind> --hash <hash> --status processed --processed <date> --produced <note paths>
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/compact_index.py" <vault> && python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sync_source_state.py" <vault>
```
