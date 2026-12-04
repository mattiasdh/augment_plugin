# Dream phase 7: regenerate

Runs as: the conductor, by script. No model. Reads `reference/views-and-hubs.md`.

**7. Regenerate.** The index is already current, so this phase only rebuilds the hubs, views and theme bodies from it: the views first, then each theme's member list from the keyword back-references, then the hubs. All of it is mechanical and overwrites its output wholesale, so a hand edit to a hub, a view or a theme body does not survive. Theme notes are never created or deleted here, since minting and retiring a theme are curation decisions; the script only refills the bodies of themes that exist. A view is written even when empty, so its link never dangles. Last, write the search index the connector and any file-less search read, `gen_search.py <vault>`, so a note's new aliases and today's rebuilds are searchable from the phone by morning, and rebuild the upload packages of skills kept in the vault, `package_skill.py <vault> --all`, so a rule changed through the connector during the day is in its package by morning (`reference/skills.md`); name any rebuilt package in the report, since the person uploads it. Rewrite the session-record index, `record_write.py <vault> index`, so a record written by an older connector is listed too.

Then bring the sources' state lines into step with the compacted index: the `augment:` status (`#processed #linked` or `#unlinked`) and the `wiki:` backlinks are written together, so a source that was processed, or gained, lost or changed a citing note tonight says so in its own frontmatter by morning. This writes into the source layer, and is autonomous only because it is the same class of write as the status tag: frontmatter only, a mirror of the index rather than a judgement, and refused by the script wherever it would move a content hash. A source whose `augment:` carries a status the person set (`#excluded`, `#to-process`, `#held`) against an index that says processed keeps that `augment:` line untouched and is printed as a `CONFLICT` (its `wiki:` line is still mirrored); carry those to the sweep.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/sync_source_state.py" <vault>
```
