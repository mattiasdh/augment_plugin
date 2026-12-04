# Write: comment

Read when the mode is comment: a source that is not wrong but incomplete. The skill body's hard rules and Never list bind every step here.

**Never on its own initiative.** A comment is written only when the person asks for it, or validates it at the sweep. No cycle comments, and no operation adds one because it noticed something. A finding surfaces as an offer; the comment follows the person saying yes. Writing into a source is the one thing the system does to the person's own layer, so it stays under explicit human control, and an unprompted comment is a violation rather than a convenience.

**1. Confirm the target is a source, and in scope.** Never a wiki note, which is compiled and would wipe it. Never an `#excluded` or undeclared source. If the source states something false, this is `correct` instead.

**2. Choose the callout by authorship, then place it at the front.**

The model's own observation, a judgment, caveat, cross-reference or discussion finding:

```markdown
> [!ai] augment/claude-code, 2026-07-25
> The observation in plain prose, one flowing paragraph on one line, marking anything
> drawn from outside the vault as such so the next compilation can calibrate it.
```

The person's own words, dictated and transcribed rather than composed:

```markdown
> [!note] mdh, 2026-08-21
> Their words as given, not paraphrased or reworded.
```

The actor for a `[!note]` is read from `author:` in `augment_wiki/config.yaml` at write time, never hardcoded. **If that key is absent, ask for the name, write it to the config, then proceed.** Never fall back to `[!ai]` for want of the key: a dictated sentence marked `[!ai]` is a false provenance claim that understates its own weight at the next compilation.

A general comment goes at the top of the body after the `# Title` line; a comment on one section goes at the head of that section after its `## heading`. Before the material it qualifies, never after it, and never woven into the prose.

Keep the callout on one line. A paragraph wrapped across several `> ` lines reads as damaged in Obsidian.

Write it with `source_write.py callout`, in either tier, or `source_callout` through the connector, which is the same writer ported. It places the callout, keeps the file's newline convention, refuses anything that would alter existing text and stamps `updated:`. Never insert it by rewriting the file, and never through a note-writing API such as Obsidian's `vault_patch`.

**3. The hash drifts, and that is the point.** A callout is body content rather than an excluded metadata line, so the stored hash no longer matches. Mark the wiki notes compiled from this source `#stale` now, with a byte-preserving write, so the queue shows the rebuild immediately rather than waiting for the nightly detect.

**4. Log it in history:** the source id, the date, and the notes it re-stales. Append-only.

**5. Leave the rebuild to the nightly cycle.** It detects the hash drift as it does for any changed source and recompiles from the source including the comment. Rebuild by hand only on explicit ask.

**A comment that narrows a claim also puts the note's edges in question.** The rebuild re-derives the note's sourced links rather than carrying them across, and re-scores its keyword edges. Where the observation is that a claim reached less far than the wiki thinks, say so in the callout, since that is what the rebuild reads.
