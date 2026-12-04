# The merge request description (design §8)

Written in English unless mdh asks otherwise: mdh reads it and merges. Set it with `glab` or the GitLab API when available, else print it for mdh to paste. Plain sentences, office number format (1.000, 2,5, m²).

## What it holds, in this order

1. **What is promoted.** Per aa file: the augment item or items and their versions, as in the card's `origin`; new card or update.
2. **Destination and why**, as aa's `write` §4 asks: the folder, and why a colleague would look there.
3. **`basis`.** For a contested or superseding card, each position with its own basis.
4. **The strongest alternative** (aa `write` §4): the other destination or wording that was considered, and why it lost.
5. **The content check**: n findings, how many kept, changed or dropped. Never the finding text.
6. **For an update**: what changed in augment since the last promoted version, one or two lines per file; and, if the aa card had changed since the last promotion, how that change was kept.
7. **MR !6**, when a card rests on a partner's position and aa MR !6 is not yet merged: one line naming !6 as the rule it relies on.
8. **The rubber-stamp line**, per aa's duty: "Drafted by Claude from mdh's augment vault and accepted with changes" (or "without change"), and the offer of a `discuss` pass on the card before merging.

## Example

```markdown
Promotes one convention card from augment.

- `aa_memory/30_assets/35_software-tools/spreadsheet-numbers.md`, update. From `augment augment_memory/card/preference/spreadsheet-numbers.md @ 3f9a1c07`.
- Destination: 35_software-tools, where the other spreadsheet conventions sit.
- Basis: mdh, managing partner, 2026-11-24.
- Alternative: a section in the métré card; rejected, since the rule holds for every spreadsheet, not only quantities.
- Content check: 2 findings, 1 changed, 1 dropped.
- Changed in augment since the last promotion: thousands separator fixed as 1.000 in exported CSV as well.
- Relies on the partner-position rule proposed in !6, not yet merged.

Drafted by Claude from mdh's augment vault and accepted with changes. A `discuss` pass on the card is available before merging.
```
