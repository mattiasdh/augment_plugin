# Dream phase 6: enrichment (anchoring, convergence, aliases)

Runs as: one subagent on Sonnet, every night. Reads `reference/links.md` and `reference/views-and-hubs.md`. The work it cannot settle comes back in its summary as queue items for the conductor to add. It compiles no note: a node a cluster deserves comes back as a line `MINT | <member notes> | <proposed node>`, and the conductor hands those to a subagent on the main model with the `mint` skill.

Its candidates come from the relations script, run from the vault root; the view it writes is `augment_wiki/view/relations.md`, whose lanes cap their display, so read the lists from the script:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gen_relations.py" <vault> --anchor-list
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/gen_relations.py" <vault> --priority-list
```

**6. Enrichment.** The work that benefits from running while nobody is waiting.

**Anchoring first, over the notes this cycle wrote.** The anchor list gives, for each note compiled tonight, the anchors whose members it matches above the membership floor, ranked, five at most. Read them and attach the note to the ones it genuinely belongs to, applying the tag in the same pass. This runs before the slice below because it is the phase's highest-value work: a note compiled tonight used to sit unanchored until it happened to rank inside the slice, which for a peripheral note could take many sweeps. **Attach to what the note is about, not to everything it grazes.** A note matching five anchors is usually a note with a broad subject, and three of those five will be buckets; the cap is a reading bound, not a target to fill.

**Convergence overlay.** The relations view ranks unlinked pairs into a reproducible candidate net, and `reference/links.md` governs what any of them may become. What this phase decides is how much of the net a cycle works and which verdicts it writes rather than reports.

The pass runs every cycle and what bounds it is **the slice, `convergence.slice` items (default 7)**, drawn in a fixed order of precedence; `config.yaml` sets `convergence.slice`, and `gen_relations.py` draws that many. **Oversized anchors first, then clusters, before any pair is judged**: where a content note is already keyword-tagged by seven or more notes that hang together, read the members rather than their scores, because the cosine says these notes sit near each other and only reading says what they sit near. Then mint the missing node, split the overloaded note into its claim plus a bare anchor, or leave it. Minting is autonomous (here a `MINT` line; the main-model subagent compiles the node) and the sourcing rule does not relax for it; splitting is queued, because it rewrites a note that already says something; and the absorption a mint implies is queued, because absorbing a tag is a removal. A cluster, one note carrying three or more of the slice's pairs, is an anchor question answered before the pairs it would absorb, which are then not also judged.

**Then the priority lane to exhaustion**, every candidate touching a note compiled in the last week, pairs before memberships, strongest first. Freshly processed material is where a proposal is worth most, because the person can still judge it against a source they remember, and where the ranking serves it worst, since a note compiled today enters a net of hundreds and sorts on cosine like any other. Read the full lane from the script rather than the view, which caps its display for readability.

**Then the backlog**, filling whatever remains of the slice, weighted roughly sixty percent coverage to forty percent convergent so the harvest widens across the graph instead of deepening one corner. Against a net this large a slice of seven is a many-sweep burn-down, and the report says so plainly rather than letting the scale go unstated. The cosine only orders what is read first, so judge the candidates semantically, catching the paraphrase and synonymy the ranking misses, and scan titles and opening glosses as a recall net.

**Apply what you can argue for; hold what you cannot.** The verdict is three-way: apply, hold, or dismiss. A candidate whose reason the cycle can state in one sentence is applied tonight. One that needs the person's own knowledge to settle, that turns on whether a source says something the cycle cannot check, or that the cycle finds itself arguing both sides of, is **held** and listed in the report as an open question. **Holding is not a delay to be minimised. It is what buys the autonomy**, and a cycle that holds nothing over many runs is not being careful, it is being careless faster.

**For the convergence pass this means the audit, not the queue**: the writes land tonight, and what must stay inside the reading budget is the list of them at the next sweep, which is why the slice is a fixed size rather than whatever the net holds.

Write every verdict through the script and give it a reason, never by hand: a cycle applying twenty tags and then hand-writing twenty ledger lines will eventually write nineteen.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_keywords.py" <vault> --auto --run <run-id> --reason "why this pair, in one sentence" slugA::slugB
```

Write each tag in one direction, naming the note that gains it, since a keyword is directional by default; the symmetric case is real but the exception and is argued rather than assumed.

A pair the cycle rules out, or that the sweep declines, goes to the dismissal sidecar through `dismiss_pairs.py` so it is judged once and never resurfaces. The same file carries the opposite verdict, a declined removal, and the two are read into separate sets, since declining to create an edge and declining to destroy one are opposite answers about one pair and must not cancel.

**Alias backfill**, while conformance reports notes without aliases. Up to twenty concept and entity notes a night: take them from `apply_aliases.py <vault> --next 20`, which lists the oldest-compiled notes with no aliases and no recorded empty answer. Read each note's sources for the names they use in their own language and write two to four through the script, which refuses any it cannot find in them. A note whose sources share its title's language and offer no other name gets none, which is an answer, not a gap: pass it with an empty list in the batch and the script records it in `augment_wiki/aliases_checked.jsonl`, so the next night's list skips it until the note is recompiled.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/apply_aliases.py" <vault> --from-file <batch.json> --auto --run <run-id> --reason "names the sources use"
```

List them in the applied-writes section like any other unattended write.

**Also in this phase**: near-duplicate detection queued as merge candidates; contradiction detection proposing a tension note; the decay lane, read from the overlay phase 7 regenerated last night (tonight's rebuilds reach it tomorrow), queued as removal proposals rather than applied; chronic rebuild, notes recompiling every cycle, queued as split candidates; unstable synthesis, notes whose body changes materially without their sources changing, exempt under a restyle marker; and the counts of undeclared sources and of sources that produced nothing, a rising figure in the latter being evidence the consolidation is not earning its keep.
