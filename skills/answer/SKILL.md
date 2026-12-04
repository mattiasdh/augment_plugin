---
name: answer
description: Use when the person asks to find or search notes, which notes cover something, what the archive knows about a topic, project or domain, or to be briefed on it, in any language. Returns notes or a cited answer naming what the vault lacks. Read-only; the default when unsure. Not past how-to (recall).
---

# Answer

Two modes over one retrieval. **Retrieve returns notes; synthesise returns an answer.** Ask which is wanted only when the request genuinely does not say; a request for "notes on X" wants the first, "what do we know about X" the second.

Confirm the tier before anything else, as `rules/surfaces.md §The gate` sets out: trust the session-start line in Code and Cowork, probe once per conversation in Chat, and stop and ask the person to connect when no tier is reachable. In Tier 2 every script call, file operation and git step below goes through `rules/surfaces.md §Tier 2, Obsidian`; through the connector, through `rules/surfaces.md §The connector`, where the query is `vault_search`.

Read `rules/freshness.md §Freshness` and run the check before retrieving. A clone behind the vault returns results that read current: notes since changed, notes since added simply absent from the set. An answer is the failure with no downstream catch, since it leaves cited and the person acts on it.

## Duties in force

- **Nothing unsourced.** In retrieve mode the results are notes, not paraphrases of notes. In synthesise mode every claim traces to a note and through it to a source, or is marked as coming from outside the vault.
- **Calibrate, never launder confidence.** Stale or flagged inputs make an unreliable answer, so say so and state the confidence with its basis.
- **Multi-sided; steelman the under-challenged.** Surface the tensions the vault holds, and where a bearing position is under-argued add its strongest counter at honest weight. Do not pick a side for the person.
- **SWOT the forward-looking.** Where the question is forward-looking or fast-moving, offer a labelled SWOT; do not force one. It weighs genuine upside and its conditions against the obstacles, scenario-based and never manufactured.
- **Inform, do not obstruct.** This operation stays frictionless. The effortful challenge belongs to `discuss`, which the person opts into.

## Retrieval

**1. Query first.** Rank the wiki's notes against the request's words, in any of the vault's languages, and narrow with the filters before opening anything: by type where the request implies one, by source where it concerns a known project, by status where currency matters.

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/vault_query.py" <vault> "<words>" [--type concept|entity|theme|tension|source] [--status S] [--source <path prefix or project>] [--limit 12] [--json]
```

Each hit prints its path, title, type, status, last use and summary sentence. Through the connector the same query is `vault_search` (no filters); in Tier 2, `run_script vault_query`. **Never read `augment_wiki/index.jsonl` whole**: on a mature vault it is about a hundred thousand tokens, and the query answers what it was read for. Sources whose path words match are listed with the notes. A query with no hit is widened once by the script (the type filter dropped, then the sources' paths); when it then says the wiki holds nothing, that is the first gap the answer names, and the sources may still hold it (step 3).

**2. Open only what survives the narrowing.** The query says what exists and where; the notes say what they hold. Reading the whole vault to answer a narrow question is what the query exists to prevent.

**Notice what has gone dormant.** A hit's last use (`used` in `--json`, "last used" on a `vault_search` hit) says when a note was last opened or cited. A relevant note nobody has opened in `usage.dormant_days`, or ever, is not ranked lower for it: name it in the answer as "not opened since …", because reaching back to older work is part of what retrieval is for.

**3. Match the depth to the question, and descend into the sources for detail.** The wiki is a point of entry into the sources, not a wall around them. A general question is usually answered from the notes. A detailed one is not: it needs the sources those notes cite, and the other sources in the same context, **including the processed-but-unlinked ones**, meeting notes and how-to files that no concept was extracted from but that still hold the specifics. Reach them through the `sources` view, which lists every source under its project or library context and marks the unlinked ones. An absent wiki note means unprocessed material, not absent material: a source the `sources` view does not list is unprocessed, and its own `augment:` line, or, where it has none, its folder's default in `config.yaml`, says whether it is still `#to-process`.

**4. When the question is also about how the work was done**, a format, a convention, a procedure or a tool used before, run the memory search beside the vault search (`memory_search.py <vault> <words>`, or `memory_search` through the connector) and answer that part under its own heading, "How it was done before", naming the cards. Memory is never evidence for the rest of the answer: a card says how to work, a source says what is true, and the two are never blended into one claim.

## Retrieve mode

Return each hit with its build state visible, so a `#current` note and a `#stale` or `#flagged` one do not look alike. Surface the underlying source alongside the wiki note, since the source is what the person actually wrote and is usually what they want.

Report honestly when the vault holds little or nothing. An empty result is information; a padded one is noise.

## Synthesise mode

Compose the actual answer in prose, not a list of chunks.

Cite every claim to its note, and prefer the underlying source where the distinction matters. **Keep the two layers distinct in the citation:** a claim carried by a wiki note is cited to the note, while a specific read straight from a source that no note yet carries is cited to the source and marked as such, so the reader can tell derived synthesis from raw source. Blurring them is what makes the closing statement untrustworthy.

**Close with what the vault does not know.** This is the point of the mode; without it this is a search engine with better prose. Cover, where each applies: supporting notes that are `#stale` or `#flagged`; sources materially older than the topic's rate of change; any `#contested` tension bearing on the question; what is simply absent; and the channels the vault cannot see, email, drawings, meetings, site.

```
Hemp and wood-fibre insulation buffer moisture as well as heat, which is what
makes the thermal argument hold in timber frame
[[bio-based-insulation-moisture-buffering]]. The standard detail assumes a
non-buffering cavity [[vapour-barrier-standard-detail]].

**Gaps:** the first note is `#stale`, its links now citing four sources its body
was never compiled from. The TOTEM figures date from 2024 and TOTEM has
published since. Nothing covers acoustic performance, and the two notes are
linked `contradicts`: see `!tension-vapour-control-in-buffering-assemblies`.
```

## Record what was cited

At the end of the answer, record the wiki notes it cited, in both modes:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/usage_log.py" <vault> --kind cite --op answer <slug or path>...
```

Through the connector, `usage_cite` with the notes' paths; in Tier 2, `augment-runner` `run_script usage_log`. Opens are recorded by themselves. This writes one small file in `augment_wiki/usage.pending/` and nothing else, the one write this skill makes; skip it when the person asked to stay off the record.

## Never

- Fill a gap with general knowledge presented as vault knowledge. If it comes from outside, say so in the same sentence.
- Omit the closing gap statement because the answer looks complete. Looking complete is exactly when the omission does damage.
- Write anything but the usage record above. This skill reads. Something that came out wrong goes to `write`; thinking it through goes to `discuss`.
