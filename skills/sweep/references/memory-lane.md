# Sweep: the memory lane

Read when the cycle's report or the queue's Memory and Skills sections list anything for the sweep: an offer, a skill whose memory is newer than its references, an UNSTABLE card, a decay proposal, a settled preference or a reused snippet. Read `reference/memory.md` with it. Each item is a decision the cycle may not take alone, and the skill body's duties bind every answer.

**Work the memory lane**, from the memory lines in the cycle's report:

- **An offer** in `augment_memory/offers/` with `kind: correction` and a `target:` under the skills root: a change to a skill's rules, proposed from Chat. Show the person the lines it changes in that reference file; on approval apply it, add the dated line to the skill's CHANGELOG.md and run `package_skill.py <vault> <skill>`, and tell them to upload the new package (`reference/skills.md`). Remove the offer either way.
- **A skill whose memory is newer than its references**, from the queue's Skills section: read its `MEMORY.md` against `references/`, propose the settled lessons as exact lines for the reference files, and on approval apply them with their CHANGELOG line and `package_skill.py`, then rewrite MEMORY.md without what was promoted (`skill_memory.py set`). Lessons still being tested stay in MEMORY.md.
- **An UNSTABLE card**, edited more than three times in a week: what keeps changing is usually content or a skill's rules growing inside a card. Move it where it belongs (the notes, or the skill's references), and cut the card back to the lesson and a pointer.
- **An offer** in `augment_memory/offers/`: content found while working. Capture it through `write` into `_inbox/` or the address the person names, carrying its `assisted_by:` and its prose in an `[!ai]` callout, or discard it. Either way remove the offer file once decided, which is the one deletion in the memory layer the sweep makes, and only because the content has moved or been refused.
- **A decay proposal**: archive the card, or keep it because the person says it still holds.
- **A settled preference**, active and seen three or more times: propose it as a line for the person's standing preferences, which load on every surface, and archive the card once they have added it.
- **A reused snippet or procedure**, seen three or more times: propose it as a skill, or as a script in the project it serves. The card stays until the skill exists.
- **A card the person says is wrong**: correct it with `update`, or archive it.
