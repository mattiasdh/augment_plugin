#!/usr/bin/env python3
"""The one writer of promotion lines: where each (augment item, aa file) pair stands.

Every change of a pair's state is one validated ledger line, appended through `ledger.py`
(all or nothing, `augment_wiki/history.jsonl`). Nothing else writes `kind: "promotion"`
lines; `promote_status.py` and the `promote` skill call this. The state of a pair is the
last line per id (`ledger.promotion_state`).

**Id.** `promotion:<aa_path>#<item key>`. The item key is the augment item path
(`augment_wiki/concept/x.md`, `augment_memory/card/preference/x.md`), so several items
feeding one aa card keep separate records. For a project decision the item is the entity
path and the key is the decision key given with `--key`, `<date>|<source>|<hash8>`
(date, basename of the cited source, 8 hex of the normalised line at first promotion);
the id then ends in that key and the line carries it as `key`. Deterministic: the same
item (and key) and aa path always give the same id.

**Transitions** (anything else exits 3 and writes nothing):

    none     -> queued, proposed, linked, declined, held
    queued   -> proposed, held, declined, closed
    proposed -> merged, closed, proposed (an update MR)
    merged   -> queued, proposed, held, closed
    held     -> queued, proposed, held, closed
    linked   -> proposed, queued, held, declined, closed
    closed   -> queued, proposed
    declined -> queued (a sweep reopening)
    moved    -> nothing (the id is retired; use the new id)

`move` is allowed from any state of an existing pair: it writes `moved` (with `to`, the
new item path) on the old id and the carried state on a new id built from the new item
path. Fields not given are carried from the pair's last line (hash, commit, blob, MR,
language, check, key, held and pending fields). A `linked` pair has no hash.

**Hold.** `hold --hash H` stores the held version in `held_hash`, so the same version is not
offered again; `item_hash` stays the last promoted version (empty when none), so a later
change is offered as drift again. `propose` drops `held_hash`.

**Closed.** A pair that was merged before keeps its merged version: `closed` restores
`item_hash` and `aa_blob` from the pair's last `merged` line, so the closed update MR does
not hide later aa changes. A pair never merged keeps the fields of its last line.

**Pending blob.** `refresh-blob` writes `pending_blob` (and `pending_mr_iid`, the MR that
pushed it) on every live pair of an aa path, state unchanged: promotion's own edit of an aa
file in an open MR is not "aa changed" (a decision promotion touching PROJECT.md marks the
identity pair). `aa_blob` stays the blob on `main`; `promote_status.py` sets it from
`origin/main` when the MR merges and clears the pending fields (`settle_blob`).

**Paths.** `item` and `aa_path` (and `--to`) are vault- and aa-relative: a leading `./` is
dropped, an absolute path or one holding whitespace is refused (aa's `origin` line reads
each path as `\\S+`).

    python3 promote_record.py <vault> queue|hold|decline|propose|merged|closed|link --item P
            --aa-path A [--key K] [--hash H] [--commit C] [--blob B] [--mr URL] [--mr-iid N]
            [--lang L] [--check JSON] [--note T] [--date D]
    python3 promote_record.py <vault> move --item OLD --aa-path A --to NEWPATH [--key K] [...]
    python3 promote_record.py <vault> refresh-blob --aa-path A --blob B [--mr-iid N]
    python3 promote_record.py <vault> list [--state S]...

Exit 0 written (each line printed as JSON), 2 refused by validation or a usage error
(nothing written), 3 illegal transition, or nothing to move or refresh (nothing written).

Importable: `record(vault, command, item, aa_path, key=None, to=None, **fields) -> [lines]`,
`refresh_blob(vault, aa_path, blob, mr_iid=None, date=None) -> [lines]`,
`settle_blob(vault, aa_path, blob, date=None, mr_iid=None) -> [lines]`, `pair_id(aa_path, item, key=None)`,
`TRANSITIONS`; both raise `PromotionError` with `.code` 2 or 3.
"""
import _cli
import argparse, json, os, re, sys, time
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger

COMMAND_STATE = {"queue": "queued", "hold": "held", "decline": "declined", "propose": "proposed",
                 "merged": "merged", "closed": "closed", "link": "linked"}

TRANSITIONS = {
    None: {"queued", "proposed", "linked", "declined", "held"},
    "queued": {"proposed", "held", "declined", "closed"},
    "proposed": {"merged", "closed", "proposed"},
    "merged": {"queued", "proposed", "held", "closed"},
    "held": {"queued", "proposed", "held", "closed"},
    "linked": {"proposed", "queued", "held", "declined", "closed"},
    "closed": {"queued", "proposed"},
    "declined": {"queued"},
    "moved": set(),
}

FIELDS = ("item_hash", "vault_commit", "aa_blob", "mr", "mr_iid", "lang", "check", "key",
          "held_hash", "pending_blob", "pending_mr_iid")
PENDING = ("pending_blob", "pending_mr_iid")
_SPACE = re.compile(r"\s")


class PromotionError(Exception):
    def __init__(self, code, problems):
        self.code = code
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("; ".join(self.problems))


def pair_id(aa_path, item, key=None):
    return f"promotion:{aa_path}#{key or item}"


def norm_path(path, what="--item"):
    """`path` without a leading `./`; refuses (code 2) an absolute path or whitespace."""
    if path is None:
        return None
    if _SPACE.search(path):
        raise PromotionError(2, f"{what} {path!r} holds whitespace; aa's origin line reads a path as \\S+")
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    if p.startswith("/") or re.match(r"^[A-Za-z]:/", p):
        raise PromotionError(2, f"{what} {path!r} is absolute; give it relative to the vault or the aa clone")
    return p


def _today(date):
    return date or time.strftime("%Y-%m-%d")


def _append(vault, lines):
    try:
        ledger.append(vault, lines)
    except ledger.LedgerError as e:
        raise PromotionError(2, e.problems)
    return lines


def _line(prev, id, item, aa_path, state, date, given, note=None, to=None, drop=()):
    """A new line: the previous one's fields carried (but `drop`), then what was given, then
    this write's own."""
    e = {"id": id, "kind": "promotion", "item": item, "aa_path": aa_path,
         "item_hash": "", "state": state, "date": date}
    for k in FIELDS:
        if prev and k in prev and k not in drop:
            e[k] = prev[k]
    for k, v in given.items():
        if v is not None:
            e[k] = v
    if state == "linked" and "item_hash" not in given:
        e["item_hash"] = ""
    if state == "held" and not e.get("held_hash") and e.get("item_hash"):
        e["held_hash"] = e["item_hash"]          # a line written before held_hash existed
    if note:
        e["note"] = note
    if to:
        e["to"] = to
    return e


def _last_merged(vault, id):
    """The pair's last `merged` line, or None."""
    last = None
    for _, e in ledger._jsonl(os.path.join(vault, ledger.HISTORY)):
        if isinstance(e, dict) and e.get("kind") == "promotion" and e.get("id") == id \
                and e.get("state") == "merged":
            last = e
    return last


def record(vault, command, item, aa_path, key=None, to=None, date=None, note=None,
           clear_pending=False, **fields):
    """Append the line(s) for one command; returns them. `fields` are the optional line fields
    (item_hash, vault_commit, aa_blob, mr, mr_iid, lang, check). `clear_pending` drops the
    pending fields (a merge that set `aa_blob` from main)."""
    date = _today(date)
    item = norm_path(item)
    aa_path = norm_path(aa_path, "--aa-path")
    to = norm_path(to, "--to")
    given = {k: fields.get(k) for k in FIELDS if k not in ("key",) + PENDING}
    if key:
        given["key"] = key
    drop = PENDING if clear_pending else ()
    if command == "hold":
        given["held_hash"] = given.pop("item_hash", None)
        if not given["held_hash"]:
            raise PromotionError(2, "hold needs --hash, the version held")
    elif command == "propose":
        drop = tuple(drop) + ("held_hash",)
    prev = ledger.promotion_state(vault).get(pair_id(aa_path, item, key))
    cur = prev["state"] if prev else None
    if command == "move":
        if not to:
            raise PromotionError(2, "move needs --to NEWPATH")
        if prev is None or cur == "moved":
            raise PromotionError(3, f"{pair_id(aa_path, item, key)} has no live record to move")
        if to == item:
            raise PromotionError(2, "move: --to is the item's own path")
        new_id = pair_id(aa_path, to, key)
        if new_id == prev["id"]:      # a decision: the id is the key, so only the item path changes
            return _append(vault, [_line(prev, new_id, to, aa_path, cur, date, given, note)])
        if new_id in ledger.promotion_state(vault) and ledger.promotion_state(vault)[new_id]["state"] != "moved":
            raise PromotionError(3, f"{new_id} already has a record")
        old = _line(prev, prev["id"], item, aa_path, "moved", date, given, note, to=to)
        new = _line(prev, new_id, to, aa_path, cur, date, given, note)
        return _append(vault, [old, new])
    if command not in COMMAND_STATE:
        raise PromotionError(2, f"unknown command {command!r}")
    state = COMMAND_STATE[command]
    if state not in TRANSITIONS.get(cur, set()):
        raise PromotionError(3, f"illegal transition {cur or 'none'} -> {state} for "
                                f"{pair_id(aa_path, item, key)}")
    if state == "closed" and prev is not None:
        merged = _last_merged(vault, prev["id"])
        if merged:
            for k in ("item_hash", "aa_blob"):
                if given.get(k) is None and merged.get(k):
                    given[k] = merged[k]
    return _append(vault, [_line(prev, pair_id(aa_path, item, key), item, aa_path, state, date, given,
                                 note, drop=drop)])


def _live_on(vault, aa_path):
    return [e for e in ledger.promotion_state(vault).values()
            if e.get("aa_path") == aa_path and e.get("state") != "moved"]


def refresh_blob(vault, aa_path, blob, mr_iid=None, date=None):
    """One line per live pair on `aa_path`, state unchanged, `pending_blob` (and
    `pending_mr_iid`) set: the blob promotion's own open MR pushed."""
    date = _today(date)
    aa_path = norm_path(aa_path, "--aa-path")
    pairs = _live_on(vault, aa_path)
    if not pairs:
        raise PromotionError(3, f"no promotion pair on {aa_path}")
    given = {"pending_blob": blob}
    if mr_iid is not None:
        given["pending_mr_iid"] = mr_iid
    drop = () if mr_iid is not None else ("pending_mr_iid",)
    lines = [_line(e, e["id"], e["item"], aa_path, e["state"], date, given, drop=drop) for e in pairs]
    return _append(vault, lines)


def settle_blob(vault, aa_path, blob, date=None, mr_iid=None, skip=()):
    """After a merge: one line per live pair on `aa_path` (ids in `skip` excepted), state
    unchanged, `aa_blob` set to `blob` (the file on main) and the pending fields dropped. With
    `blob` None (the merge was of an MR that did not change this file, or main is unreadable)
    only pairs whose `pending_mr_iid` is `mr_iid` are written, their pending fields dropped.
    Pairs with nothing to change are not written."""
    date = _today(date)
    lines = []
    for e in _live_on(vault, aa_path):
        if e["id"] in skip:
            continue
        if blob is None:
            if mr_iid is None or e.get("pending_mr_iid") != mr_iid:
                continue
            given = {}
        else:
            if e.get("aa_blob") == blob and not any(k in e for k in PENDING):
                continue
            given = {"aa_blob": blob}
        lines.append(_line(e, e["id"], e["item"], aa_path, e["state"], date, given, drop=PENDING))
    return _append(vault, lines) if lines else []


def build_parser():
    ap = argparse.ArgumentParser(prog="promote_record.py", description=__doc__.strip().splitlines()[0])
    ap.add_argument("vault")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in list(COMMAND_STATE) + ["move"]:
        p = sub.add_parser(name)
        p.add_argument("--item", required=True)
        p.add_argument("--aa-path", required=True, dest="aa_path")
        p.add_argument("--key")
        p.add_argument("--hash", dest="item_hash")
        p.add_argument("--commit", dest="vault_commit")
        p.add_argument("--blob", dest="aa_blob")
        p.add_argument("--mr")
        p.add_argument("--mr-iid", type=int, dest="mr_iid")
        p.add_argument("--lang")
        p.add_argument("--check")
        p.add_argument("--note")
        p.add_argument("--date")
        if name == "move":
            p.add_argument("--to", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--state", action="append", help="only pairs whose last state is this (repeatable)")
    r = sub.add_parser("refresh-blob")
    r.add_argument("--aa-path", required=True, dest="aa_path")
    r.add_argument("--blob", required=True)
    r.add_argument("--mr-iid", type=int, dest="mr_iid")
    r.add_argument("--date")
    return ap


def main(argv=None):
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    try:
        if args.command == "list":
            states = set(args.state or [])
            for e in ledger.promotion_state(args.vault).values():
                if not states or e.get("state") in states:
                    print(json.dumps(e, ensure_ascii=False))
            return 0
        if args.command == "refresh-blob":
            lines = refresh_blob(args.vault, args.aa_path, args.blob, args.mr_iid, args.date)
        else:
            fields = {k: getattr(args, k) for k in ("item_hash", "vault_commit", "aa_blob", "mr", "mr_iid", "lang")}
            if args.check is not None:
                try:
                    fields["check"] = json.loads(args.check)
                except ValueError:
                    raise PromotionError(2, f"--check is not JSON: {args.check!r}")
            lines = record(args.vault, args.command, args.item, args.aa_path, key=args.key,
                           to=getattr(args, "to", None), date=args.date, note=args.note, **fields)
    except PromotionError as e:
        for p in e.problems:
            print(f"{'refused' if e.code == 2 else 'illegal'}: {p}", file=sys.stderr)
        return e.code
    for line in lines:
        print(json.dumps(line, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
