# Sweep: health and the filter-bubble check

Read at every sweep, for step 7, after the decisions and the audit: the health check, the promotion section (when promotion is configured) and the filter-bubble check.

## Health check

**Report the harvest state first**, from the generated section at the top of the queue: files processed of total per declared folder, and by how much any folder falls short. It leads because harvest is the one place the derived layer can silently lag the sources, and because the cycle no longer withholds it, a standing backlog is not a held decision but simply work the next cycle still has to run.

Then echo the current scope, so what the system may read stays visible rather than becoming invisible configuration.

Read the queue's Usage section with them: sessions that read the vault, notes opened and cited, cards applied. It is the flag rate's denominator, so report the flag rate against it rather than alone.

Three numbers, as trends rather than snapshots. **Flag rate**, corrections raised per week, the primary quality signal now that there is no endorsement step; rising means synthesis is not trustworthy. **Stale backlog**, the proportion of notes stale; persistently high means either the cadence is wrong or the concepts are badly cut. **Processed but unlinked**, sources producing nothing.

The honest reading matters more than the numbers. Flag rate rising while the backlog consolidates means the system is producing material faster than it produces value, and the correct response is to propose slowing the consolidation or narrowing its scope, not to add machinery. **Flag rate near zero is not automatically good**: it may mean the wiki is accurate, or that nobody is reading it closely enough to notice errors. If usage is low, say so rather than reporting the zero as a success.

## Promotion to aa

Only when `promote.aa_clone` is set in `config.yaml`. Read it from `promote_status.py <vault> --aa <clone> --json` (drift and needs-attention; `--fetch` first when the clone is there) and `promote_plan.py <vault> <item>... --aa <clone> --json` (the aa card's state), `promote_record.py <vault> list` for the records. Report in a few lines, one per kind, naming the pair (item and aa file):

- pairs `proposed` for more than 14 days (the merge request waits for mdh or for a review), and pairs `queued` for more than 14 days (ticked, never taken up by a `/augment:promote` session): say how long, and offer to run one;
- drift held: pairs `held` whose item has changed since the version that was held, which the night offers again as a `PR-` item (a held pair with no change is not reported);
- pairs whose aa card is `superseded` (or contested) in aa: the augment item may now disagree with aa's current card, which promotion never reactivates; offer a `discuss` pass;
- `PR-` items answered in this sweep: a promotion item with no `on-approve` (an item missing, or a decision line that no longer matches) is answered here, the pair repaired or recorded (`promote_record.py move`, `closed`), then the item is resolved; rejecting it holds that situation (`promote_record.py hold`), so it is not offered again until it changes.

Nothing here gates the sweep: a pending promotion blocks nothing.

## Filter-bubble check

A wiki curated by the person and written by a please-seeking agent entrenches their priors by construction, and fidelity guarantees a faithful mirror rather than an open one. Each sweep, surface and **offer** a `discuss` pass on untested consensus, a standing position or convergence cluster carrying no contradiction and never argued against, and on rubber-stamped synthesis, concepts or links the agent proposed and the person only ever confirmed. The Usage section's dormant sample is a second place to start: notes nobody has opened or cited in months, which a pass can reach back to instead of only the recently compiled ones. The offer is the whole intervention. It never gates, rejects or withholds, and "just tell me" ends it.
