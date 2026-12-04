# Process: rebuild

Read when rebuild runs. The skill body's duties, pre-flight and Never list bind every step here.

Runs on `#stale` notes and on hubs past their threshold.

Gather the union of all sources cited anywhere in the note and **rebuild the body from that union**. Preserve the title unless the concept genuinely moved, since a changed title breaks inbound links. Preserve any decisions block verbatim, because it is harvested rather than compiled, and any back-link into the sources view the same way.

Re-derive link contexts, dropping any whose source no longer supports them. Reset the note's compiled-from set and stamp it, and **re-stamp any source whose file hash changed** to its current hash and date, `note_record.py <vault> source --id <path> --hash <hash> --processed <date>`, which keeps its `produced`, so an edited source is not flagged as drift on the next detect pass and its notes are not re-staled needlessly.

Run pre-flight again and set `#current` only if it passes. **If the rebuilt body cannot hold the material coherently, do not force it**: report a split candidate and leave the note `#stale`.
