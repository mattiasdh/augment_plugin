---
name: promote
description: Promote to aa, naar aa, promouvoir vers aa, office memory, kantoorgeheugen. Turns a ready vault item (wiki note, project decision, memory convention) into an aa card proposed by merge request, checked first and recorded both ways; re-promotes on change; links the existing pairs once.
---

# Promote

**augment is where the work happens; aa receives it when mdh judges it ready.** Promotion is a repeating one-way sync: an item promoted once is promoted again when it changes in augment, as a new merge request carrying only the change. aa changes only by merge request, and mdh merges.

Promotion runs in Claude Code with a shell, on the vault (`rules/surfaces.md §Tier 1, the filesystem`), with a local clone of aa. From Chat or the connector, say it cannot run there and point to a Code session on the vault. Run the freshness check first (`rules/freshness.md §Freshness`). Read `rules/write-flow.md §1. Before drafting: know the reader` and the passes after it before drafting: a card is prose the person will sign off.

## What is asked

`/augment:promote` with an item, a project, or no argument:

- **An item**: a wiki path, a memory card path, or `<entity path>#decisions` for a project's decisions.
- **A project**: its entity, for the identity pair (`PROJECT.md`) and its decision lines.
- **No argument**: start from the `queued` records, the pairs mdh approved for promotion. The night offers drift and candidates as `PR-` items in the sweep queue, and approving one (a tick or a sweep answer) queues the pair; mdh can also ask for one, queued with `promote_record.py queue`.
- **"Link the existing cards"**: the one-off link pass, `references/link.md`. aa's `prose-*` cards are excluded from linking: they keep their manual path.

## Setup

`config.yaml` holds `promote.aa_clone` (the clone's path) and `promote.projects` (vault project name to aa code, phase and status). On a cloud session without a clone, clone `https://gitlab.com/architectesassoc/aa.git` into the session's working area for this session only; never write that path into `config.yaml`. Fetch `origin main` before planning and branch from it, as aa's `access.md` freshness section says.

**At a project's first promotion**, ask mdh for the aa project code (`P-AAAA-NN_Slug`, `C-` for a candidature, `R-` for research), and for `PROJECT.md`'s `phase` and `status`. Never invent a code; record the answers under `promote.projects` and reuse them.

## The run

The full steps, with the exact commands, are in `references/procedure.md`. In outline:

1. **Merge state first.** `promote_status.py <vault> --aa <clone> --fetch` moves `proposed` pairs to `merged` or `closed`, lists drift, and lists the pairs that need attention (item missing or moved, decision line changed).
2. **Plan.** `promote_plan.py <vault> <item...> --aa <clone> --json`, read-only. Record any move it reports with `promote_record.py move` before anything else.
3. **Read aa's format from the clone, on every run:** `aa_plugin/skills/write/SKILL.md`, its `references/cards.md`, and for a project `references/project-folder.md` and `assets/`. Never from a copy in augment, and never from memory of an earlier run.
4. **Check against aa** as aa's `write` does: the destination `INDEX.md` and related cards; extend rather than duplicate; draft a contested card when the two disagree.
5. **Draft.** An update starts from the current aa card and applies only what changed in augment since the recorded version.
6. **Content check**, `references/check.md`.
7. **Propose**: branch, aa's own checks, the last content check on the staged files and the MR description, commit, push with merge-request push options.
8. **Record**: `promote_record.py propose`, then `refresh-blob` for every aa file the push touched.

## Duties in force

- **Language: the source's own.** Write the card in the language of the source it rests on (French note, French card; mdh's English position, English card), never asked per promotion and never translated away from it. `keywords` stay NL, FR and EN, as aa requires.
- **`basis` names the source, never copies it** (decision 3): the meeting or document, its date, who took the decision, in what role, specific enough for a colleague to find it on the office server. An old `basis` that reads "aa+ vault note …" or "aa+ vault memory cards on …" is rewritten on the card's first re-promotion (decision 11); where the convention is mdh's own position, `basis` reads "mdh, managing partner, <date>" (decision 13). **When the augment item does not say who, ask mdh, and do not draft without it.**
- **Partner positions and MR !6.** Before drafting a card that rests on a partner's position, check the state of aa MR !6 (`references/procedure.md`) and warn mdh while it is open: the card relies on the rule !6 adds, and mdh merges !6 first or with it.
- **Stop on aa-changed.** When the plan says `aa-changed` or `aa-superseded`, stop for that card and show both diffs side by side: the aa change since the last promotion (`aa_diff`) and the augment change (`augment_diff`). mdh chooses: fold the aa change into the update, or drop the update for now. Never overwrite a colleague's change unseen, and never reactivate a superseded card.
- **An open MR is not stacked on.** For `mr-open`, offer to update that MR's branch (`references/procedure.md`, "mr-open") or to wait.
- **Never push while a check finding is unanswered.** Every finding gets keep, rewrite or drop from mdh, or the file leaves the run.
- **Check again immediately before every `git push`**: after aa's `validate.py` and `build_index.py` fixes, `promote_check.py` runs on the final staged files and the MR description text (`references/check.md` §5), for a new MR and for an update of an open MR's branch alike.
- **Never run `build_digest.py`.** It writes inside aa's core plugin and would force a version bump; a card with `applies` is valid without a digest rebuild.
- **aa's own checks need Python 3.10 or later.** Check the version before running aa's `build_index.py` and `validate.py`; on an older Python, push without them, rely on aa's CI, and say so to mdh.
- **The MR is reported only from the push output.** Open it with git push options, keep the IID the output gives, and never report an MR link the push did not print.
- **Refresh the blob after every push**, so promotion's own edits (a decision promotion touching `PROJECT.md`) never read as someone else's change.
- **Nothing flows back into augment.** The augment item is not rewritten to match the adapted card.

The merge request description follows `references/mr-description.md`.

## Never

- Open a merge request before mdh has seen the content check, or merge one.
- Copy a source file or an excerpt into aa: documents and minutes stay on the office server.
- Write a promotion line by hand: `promote_record.py` is the only writer.
- Promote augment's own method (skills, cards about Claude's tools) or aa's `prose-*` cards.
- Push to aa's `main`.
