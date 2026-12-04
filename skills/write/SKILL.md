---
name: write
description: Use when the person wants to note something down or capture it in their notes, file a memo, record a client's or project's requirement, comment on a source, say a wiki note is wrong, or set a rule for a skill's output (a voice, a banned word). Writes sources, not wiki notes. Not lessons (remember).
---

# Write

**Everything the system writes into the person's own layer comes through here, and none of it ever touches prose they wrote.** The wiki is compiled output, so a correction or an observation written there is destroyed by the next build and lives only in a derived file nobody treats as authoritative. Routing it to the source preserves it, attributes it, and improves every future compilation rather than one paragraph.

Confirm the tier before anything else, as `rules/surfaces.md §The gate` sets out: trust the session-start line in Code and Cowork, probe once per conversation in Chat, and stop and ask the person to connect when no tier is reachable. Through the remote connector, use `rules/surfaces.md §The connector`: the same rules, the source writes as `source_set` and `source_callout`. In Tier 2 every script call, file operation and git step below goes through `rules/surfaces.md §Tier 2, Obsidian`.

Read `rules/freshness.md §Freshness` and run the check first. Read `rules/write-flow.md §Write flow: how prose is written` as duties before drafting any prose, the whole file, since this skill writes into a layer whose existing text must never be touched and an assisted source note is a published document (`rules/write-flow.md §5. When the passes and anchors run`).

## Which mode

| The situation | Mode |
|---|---|
| Material worth keeping that has no source note yet | **capture**: read `references/capture.md` |
| A source is not wrong but incomplete: a caveat, a scope boundary, a cross-reference, a question | **comment**: read `references/comment.md` |
| A wiki note is wrong, and the fault is in the synthesis | **correct**: read `references/correct.md` |
| A wiki note is wrong, and the fault is in the source | Neither. The person edits their own source; the changed hash re-queues it. |
| A skill's rule is wrong or missing: a brand voice, a channel convention, a partner handle, a checklist line | **skill rule**, none of the three. It is an edit to that skill's reference file under the skills root, proposed as the exact lines and applied only on the person's approval, with a CHANGELOG line (`reference/skills.md`). Those files are a skill's rules rather than sources, so the append-only rule below does not reach them, and the approval does its work. |

## Hard rules, all three modes

**Append, never edit.** The person's prose in their own sources is untouchable, at capture time, in a comment and in a correction pass alike. The test is authorship, not location.

**Set the declaration, and nothing else of the system's.** `augment:` carries the state tag, with `created:` written once at first write and `updated:` on every later edit, both read from the clock rather than typed. The person's own frontmatter fields are read, never written or reordered.

**A status write stays inside the frontmatter.** Never a read-and-rewrite of the whole file, which can silently normalise the body's line endings, change the content hash and re-stale everything compiled from that source. The block itself is outside the hash, so giving a bare-form file a fenced block is safe. The write is `source_write.py set`, the one writer of a source's system keys in either tier; it refuses any write that would move the hash.

**Identify every addition at the moment it is written.** `assisted_by:` in frontmatter as `<producer>/<version>`, read from the runtime, never a bare product name and never copied from an example. Model-written prose sits in a `> [!ai]` callout; the person's own transcribed words sit in `> [!note]`. Neither is ever mistaken for the other, because the next compilation calibrates them differently.

**Default to `#to-process`.** Use `#excluded` when the person says so, or when the material is client-confidential and they have not said to process it, and ask rather than assume.

## Never

- Edit, rephrase, reorder or delete the person's existing prose in a source.
- Edit a wiki note in response to any of this.
- Alter a source to make the wiki come out differently.
- Add a comment unprompted, or use one to smuggle a correction. A false source is a correction, which outranks; a comment only adds.
- Write an unmarked passage into a source, or mark the person's dictated words `[!ai]`.
- Present an outside-the-vault claim as if the source established it.
- Assign an address in the source tree. The person does that.
- Discard a flag once the reprocess is done. The log is the metric.
