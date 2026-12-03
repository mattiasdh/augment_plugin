#!/usr/bin/env python3
"""Regenerate augment_wiki/view/promotions.md, the promotion pointer (design §3).

One line per promotion pair (augment item, aa file): the augment item as a wiki
link, the aa path, the state, the date of that state, and `drift yes` or `drift no`.
The state of a pair is its last promotion line (`ledger.promotion_state`); pairs
whose last line is `moved` are skipped, since the new id carries on from there.

Drift is only ever asked of a `merged` pair, and means the promoted substance has
moved since it was merged:

  a plain item   the item's promotion hash (`promote_hash.item_hash`) differs from
                 the recorded `item_hash`, or the item is no longer at its path;
  a decision     (a record with `key`) no `## Decisions` line of the entity carries
                 that decision key any more, or the entity is gone.

For a decision the item is the entity, so the line shows the entity's link and the
decision key. Nothing is written into a note: the view is a pointer only.

Always writes the file, even when empty, so `[[promotions]]` never dangles.
Run from the vault root in DREAM phase 7, with the other views.
"""
import _cli
import os
import ledger
import promote_hash as ph
from _gen_util import write_if_changed, fm_block, stamp

ROOT = _cli.vault_arg()
STAMP = stamp()


def _base(path):
    return os.path.splitext(os.path.basename(path))[0]


def drifted(rec):
    """True when a merged pair's promoted substance has moved since it was merged."""
    if rec.get("state") != "merged":
        return False
    path = os.path.join(ROOT, rec["item"])
    if not os.path.isfile(path):
        return True
    if rec.get("key"):
        return rec["key"] not in {d["key"] for d in ph.decision_lines(path)}
    return ph.item_hash(path, ph._infer_kind(rec["item"])) != rec.get("item_hash")


def line(rec):
    link = f"[[{_base(rec['item'])}]]"
    if rec.get("key"):
        link += f" decision `{rec['key']}`"
    return (f"- {link} · `{rec['aa_path']}` · {rec['state']} · {rec.get('date', '')} · "
            f"drift {'yes' if drifted(rec) else 'no'}")


def main():
    pairs = [e for e in ledger.promotion_state(ROOT).values() if e.get("state") != "moved"]
    pairs.sort(key=lambda e: (e.get("item", ""), e.get("aa_path", ""), e.get("key", "")))
    body = [line(e) for e in pairs] or ["No promotions recorded yet."]
    head = fm_block(generated_by='augment/gen_promotions_view.py', generated_at=STAMP,
                    type='"[[hub]]"', status='"#current"') + [
        "# promotions", "",
        "Promotion pairs, one line each: augment item, aa file, state, date, and whether the "
        "promoted substance has drifted since a merge. Generated from the promotion lines of "
        "`history.jsonl` (design §3). Do not edit by hand.", ""]
    path = os.path.join(ROOT, "augment_wiki/view/promotions.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_if_changed(path, "\n".join(head + body + [""]))
    print(f"regenerated promotions: {len(pairs)} pairs, "
          f"{sum(1 for e in pairs if drifted(e))} with drift")


if __name__ == "__main__":
    main()
