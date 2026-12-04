#!/usr/bin/env python3
"""Merge state of proposed promotions, and drift of merged ones (design §6, §7).

For each `proposed` pair it checks, in order:

  merged  the aa file on the clone's `origin/main` carries an `origin` item
          `augment <item path> @ <recorded item_hash>` (for a decision pair the item path is
          the entity path and the hash the line's text hash)
  closed  the GitLab API (GET /api/v4/projects/architectesassoc%2Faa/merge_requests/<mr_iid>,
          through `urllib`, so the session's HTTPS_PROXY applies) says `state == "closed"`
  open    anything else: left `proposed` and reported as still open

Transitions are written through `promote_record.py` unless `--dry-run`. Nothing is written for
a part that could not be reached: no clone, `--fetch` (`git fetch origin main` in the clone)
failing, a network or HTTP error from the API. Each is reported once in `unreachable`; the
merge part is skipped, the pairs stay `proposed`, drift is still computed.

**Drift:** a `merged` pair (including one merged in this run) whose item now hashes differently
from the recorded `item_hash`, unless the ledger holds a `held` line for that pair at the
current hash. `linked` pairs have no hash and are never drift. A pair whose item cannot be
found (moved, deleted, decision line changed) is not drift here: `promote_plan.py` reports it.

    python3 promote_status.py <vault> [--aa <clone>] [--fetch] [--dry-run] [--json]

Text output: one line per change (`merged`, `closed`), an `unreachable` line when a part
could not be read, then one `drift` line per pair. `--json` prints the whole result. Exit 0,
2 on a usage error, 3 when the ledger refuses a transition.

Importable: `status(vault, aa_clone=None, api=None, fetch=False, dry_run=False) -> dict(merged,
closed, still_open, drift, unreachable)`. `api(mr_iid)` returns the merge request as a dict
with a `state` (or the state string) and raises on any failure; the default reads GitLab.
"""
import _cli
import argparse, json, os, re, subprocess, sys, urllib.request
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import promote_hash
import promote_plan
import promote_record

API = "https://gitlab.com/api/v4/projects/architectesassoc%2Faa/merge_requests/{iid}"
REF = promote_plan.REF
ORIGIN_ITEM = re.compile(r"^augment\s+(\S+)\s+@\s+([0-9a-f]{8})$")


def gitlab_api(iid, timeout=20):
    """The merge request as GitLab returns it; raises on any network or HTTP error."""
    req = urllib.request.Request(API.format(iid=iid), headers={"User-Agent": "promote_status"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def origin_items(text):
    """{(path, hash)} from the `origin` frontmatter line of a card's text."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return set()
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("origin:"):
            val = line.split(":", 1)[1].strip().strip("'\"")
            out = set()
            for part in val.split(";"):
                m = ORIGIN_ITEM.match(part.strip())
                if m:
                    out.add((m.group(1), m.group(2)))
            return out
    return set()


def _entry(e):
    return {"id": e["id"], "item": e["item"], "aa_path": e["aa_path"], "key": e.get("key"),
            "item_hash": e.get("item_hash"), "mr": e.get("mr"), "mr_iid": e.get("mr_iid")}


def _current_hash(vault, e):
    """The item's hash now, or None when it cannot be told (item gone, decision line changed)."""
    item = e["item"]
    if not os.path.isfile(os.path.join(vault, item)):
        return None
    path = os.path.join(vault, item)
    if e.get("key"):
        date, source, _ = e["key"].split("|", 2)
        lines = promote_hash.decision_lines(path)
        line = next((l for l in lines if l["key"] == e["key"]), None) or next(
            (l for l in lines if l["date"] == date and l["source"] == source
             and l["key"].split("|")[2] == e.get("item_hash")), None)
        return line["key"].split("|")[2] if line else None
    return promote_hash.item_hash(path, promote_plan.hash_kind(item))


def _held_hashes(vault):
    held = {}
    for _, e in ledger._jsonl(os.path.join(vault, ledger.HISTORY)):
        if isinstance(e, dict) and e.get("kind") == "promotion" and e.get("state") == "held":
            held.setdefault(e.get("id"), set()).add(e.get("held_hash") or e.get("item_hash"))
    return held


def _merged_on_main(clone, e):
    blob, text = promote_plan._aa_file(clone, e["aa_path"])
    return blob is not None and (e["item"], e.get("item_hash")) in origin_items(text)


def _mr_state(reply):
    return reply.get("state") if isinstance(reply, dict) else reply


def status(vault, aa_clone=None, api=None, fetch=False, dry_run=False):
    vault = str(vault)
    api = api or gitlab_api
    clone = str(aa_clone) if aa_clone else None
    problems = []
    merge_ok = False
    if not clone:
        problems.append("no aa clone configured: merge state of aa not read")
    elif fetch and promote_plan._git(clone, "fetch", "-q", "origin", "main") is None:
        problems.append(f"aa unreachable: git fetch origin main failed in {clone}")
    elif promote_plan._git(clone, "rev-parse", "--verify", "-q", REF) is None:
        problems.append(f"aa clone {clone} has no {REF}: merge state of aa not read")
    else:
        merge_ok = True

    merged, closed, still_open = [], [], []
    state = ledger.promotion_state(vault)
    api_down = False
    for e in sorted(state.values(), key=lambda x: x["id"]):
        if e.get("state") != "proposed":
            continue
        new = None
        if merge_ok and e.get("item_hash") and _merged_on_main(clone, e):
            new = "merged"
        elif e.get("mr_iid") is not None and not api_down:
            try:
                if _mr_state(api(e["mr_iid"])) == "closed":
                    new = "closed"
            except Exception as ex:
                api_down = True
                problems.append(f"GitLab unreachable: {ex}")
        if new is None:
            still_open.append(_entry(e))
            continue
        if not dry_run:
            promote_record.record(vault, new, e["item"], e["aa_path"], key=e.get("key"))
        (merged if new == "merged" else closed).append(_entry(e))

    just_merged = {m["id"] for m in merged}
    held = _held_hashes(vault)
    drift = []
    for e in sorted(state.values(), key=lambda x: x["id"]):
        if not (e.get("state") == "merged" or e["id"] in just_merged):
            continue
        now = _current_hash(vault, e)
        if now is None or now == e.get("item_hash") or now in held.get(e["id"], ()):
            continue
        d = _entry(e)
        d["item_hash_now"] = now
        drift.append(d)
    return {"merged": merged, "closed": closed, "still_open": still_open, "drift": drift,
            "unreachable": "; ".join(problems) or None}


def _label(e):
    return e["item"] + (f" [{e['key']}]" if e.get("key") else "") + f" -> {e['aa_path']}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="promote_status.py", description=__doc__.strip().splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--aa", help="path of the aa clone")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--dry-run", action="store_true", dest="dry_run")
    ap.add_argument("--json", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    try:
        r = status(args.vault, args.aa, fetch=args.fetch, dry_run=args.dry_run)
    except promote_record.PromotionError as e:
        for p in e.problems:
            print(f"promote_status.py: {p}", file=sys.stderr)
        return e.code
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 0
    for e in r["merged"]:
        print(f"merged\t{_label(e)}")
    for e in r["closed"]:
        print(f"closed\t{_label(e)}\t!{e.get('mr_iid')}")
    if r["unreachable"]:
        print(f"unreachable\t{r['unreachable']}")
    for d in r["drift"]:
        print(f"drift\t{_label(d)}\t{d['item_hash']} -> {d['item_hash_now']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
