#!/usr/bin/env python3
"""Regenerate augment_wiki/view/promotions.md, the promotion pointer (design §3).

One line per promotion pair (augment item, aa file): the augment item as a wiki
link, the aa path, the state, the date of that state, and `drift yes` or `drift no`.
The state of a pair is its last promotion line (`ledger.promotion_state`); pairs
whose last line is `moved` are skipped, since the new id carries on from there.

Drift and attention come from `promote_status.condition`, the night's own logic, so the
view and `promote_status.py` never disagree: `drift yes` for a `merged` or `held` pair
whose item hashes differently from the last promoted version and from every held version;
`needs attention: <kind>` when the item is missing, has moved, or its decision line no
longer matches (renamed sources followed); else `drift no`. Declined and closed pairs
always read `drift no`.

For a decision the item is the entity, so the line shows the entity's link and the
decision key. Fields are separated by ` | `. Nothing is written into a note: the view is
a pointer only.

Always writes the file, even when empty, so `[[promotions]]` never dangles.
Run from the vault root in DREAM phase 7, with the other views.
"""
import _cli
import os
import ledger
import promote_status
from _gen_util import write_if_changed, fm_block, stamp

ROOT = _cli.vault_arg()
STAMP = stamp()


def _base(path):
    return os.path.splitext(os.path.basename(path))[0]


def condition(rec, ctx):
    """`drift yes`, `drift no` or `needs attention: <kind>` for one pair."""
    if rec.get("state") in promote_status.QUIET_STATES:
        return "drift no"
    kind, _ = promote_status.condition(ROOT, rec, *ctx)
    if kind is None:
        return "drift no"
    return "drift yes" if kind == "drift" else f"needs attention: {kind}"


def line(rec, ctx):
    link = f"[[{_base(rec['item'])}]]"
    if rec.get("key"):
        link += f" decision `{rec['key']}`"
    return f"- {link} | `{rec['aa_path']}` | {rec['state']} | {rec.get('date', '')} | {condition(rec, ctx)}"


def main():
    state = ledger.promotion_state(ROOT)
    history = promote_status._history(ROOT)
    ctx = (state, history, promote_status._held_hashes(history))
    pairs = [e for e in state.values() if e.get("state") != "moved"]
    pairs.sort(key=lambda e: (e.get("item", ""), e.get("aa_path", ""), e.get("key", "")))
    body = [line(e, ctx) for e in pairs] or ["No promotions recorded yet."]
    head = fm_block(generated_by='augment/gen_promotions_view.py', generated_at=STAMP,
                    type='"[[hub]]"', status='"#current"') + [
        "# promotions", "",
        "Promotion pairs, one line each: augment item, aa file, state, date, and whether the "
        "promoted substance has drifted since it was promoted or held, or needs attention. Generated from the promotion lines of "
        "`history.jsonl` (design §3). Do not edit by hand.", ""]
    path = os.path.join(ROOT, "augment_wiki/view/promotions.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_if_changed(path, "\n".join(head + body + [""]))
    shown = [condition(e, ctx) for e in pairs]
    print(f"regenerated promotions: {len(pairs)} pairs, {shown.count('drift yes')} with drift, "
          f"{sum(1 for c in shown if c.startswith('needs'))} needing attention")


if __name__ == "__main__":
    main()
