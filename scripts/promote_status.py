#!/usr/bin/env python3
"""Merge state of proposed promotions, drift of merged and held ones, and pairs that need
attention (design §6, §7).

For each `proposed` pair it checks, in order:

  merged  the aa file on the clone's `origin/main` carries an `origin` item
          `augment <item path> @ <recorded item_hash>` (for a decision pair the item path is
          the entity path and the hash the line's text hash), or GitLab says the MR's
          `state == "merged"` (mdh adapted the card in review)
  closed  GitLab says `state == "closed"`
  open    anything else: left `proposed` and reported as still open

GitLab is read with `glab api projects/architectesassoc%2Faa/merge_requests/<mr_iid>` when
`glab` is on PATH (its stored login carries the private project's auth), else with `urllib`
(GET https://gitlab.com/api/v4/..., so a cloud session's HTTPS proxy injects the credential).

**On a merge** every live pair of the merged aa path, and every pair whose `pending_blob` came
from that MR (`pending_mr_iid`, e.g. the identity pair of a `PROJECT.md` a decision MR touched),
gets `aa_blob` = the file's blob on `origin/main` and loses its pending fields
(`promote_record.settle_blob`). **On a close** the pending fields from that MR are dropped.

Transitions are written through `promote_record.py` unless `--dry-run`. Nothing is written for
a part that could not be reached: no clone, `--fetch` (`git fetch origin main` in the clone)
failing, a network or HTTP error from the API. Each is reported once in `unreachable`; the
merge part is skipped, the pairs stay `proposed`, drift is still computed.

**Drift:** a `merged` or `held` pair (including one merged in this run) whose item now hashes
differently from the recorded `item_hash` (the last promoted version) and from its `held_hash`,
and from every version the ledger ever held for that pair. `linked` pairs have no hash and are
never drift.

**Needs attention:** a live pair (not declined, closed or moved) whose item cannot be hashed:
`item-missing` (not on disk, no move found, or several candidates), `moved` (exactly one new
path found: record it with `promote_record.py move`, `to` given) or `decision-changed` (no
decision line matches; renamed sources are followed, see `promote_plan.py`). Each carries a
`reason`. `promote_plan.py` shows the same rows in a promotion run.

    python3 promote_status.py <vault> [--aa <clone>] [--fetch] [--dry-run] [--json]

Text output: one line per change (`merged`, `closed`), an `unreachable` line when a part
could not be read, one `drift` line per pair, then one `attention` line per pair needing it.
`--json` prints the whole result. Exit 0, 2 on a usage error, 3 when the ledger refuses a
transition.

Importable: `status(vault, aa_clone=None, api=None, fetch=False, dry_run=False) -> dict(merged,
closed, still_open, drift, needs_attention, unreachable)`; `condition(vault, e, ...)` gives one
pair's drift or attention (the promotions view uses it). `api(mr_iid)` returns the merge
request as a dict with a `state` (or the state string) and raises on any failure; the default
is `gitlab_api`.
"""
import _cli
import argparse, json, os, re, shutil, subprocess, sys, urllib.request
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import promote_hash
import promote_plan
import promote_record

PROJECT_API = "projects/architectesassoc%2Faa/merge_requests/{iid}"
API = "https://gitlab.com/api/v4/" + PROJECT_API
REF = promote_plan.REF
ORIGIN_ITEM = re.compile(r"^augment\s+(\S+)\s+@\s+([0-9a-f]{8})$")


def gitlab_api(iid, timeout=20):
    """The merge request as GitLab returns it; raises on any network, auth or HTTP error.
    `glab api` when glab is on PATH, else urllib through the session's proxy."""
    glab = shutil.which("glab")
    if glab:
        p = subprocess.run([glab, "api", PROJECT_API.format(iid=iid)], capture_output=True,
                           text=True, timeout=timeout)
        if p.returncode != 0:
            raise RuntimeError(f"glab api failed: {(p.stderr or p.stdout).strip()[:200]}")
        return json.loads(p.stdout)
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
            "state": e.get("state"), "item_hash": e.get("item_hash"), "mr": e.get("mr"),
            "mr_iid": e.get("mr_iid")}


def _history(vault):
    return promote_plan._history(vault)


def _held_hashes(history):
    held = {}
    for e in history:
        if e.get("kind") == "promotion" and e.get("state") == "held":
            held.setdefault(e.get("id"), set()).add(e.get("held_hash") or e.get("item_hash"))
    return held


DRIFT_STATES = ("merged", "held")
QUIET_STATES = ("declined", "closed", "moved")


def condition(vault, e, state=None, history=None, held=None):
    """One pair's condition now: (kind, detail).

    kind is "drift" (detail: the hash now), "item-missing", "moved" (detail: the new path),
    "decision-changed" (detail: the reason), or None (nothing to report; detail: hash now).
    """
    vault = str(vault)
    state = ledger.promotion_state(vault) if state is None else state
    history = _history(vault) if history is None else history
    held = _held_hashes(history) if held is None else held
    item = e["item"]
    if re.search(r"\s", item):
        return "item-missing", "the item path holds whitespace"
    path = os.path.join(vault, item)
    if not os.path.isfile(path):
        recs = [e]
        new, cands = promote_plan._follow(vault, item, recs, state, history)
        if new:
            return "moved", new
        if cands:
            return "item-missing", "not on disk; several places fit: " + ", ".join(cands)
        return "item-missing", "not on disk, and no move or rename leads to it"
    if e.get("key"):
        renames = promote_plan.source_renames(history)
        line = promote_plan.match_decision(promote_hash.decision_lines(path), e, renames)
        if line is None:
            return "decision-changed", "no decision line of the entity matches " + e["key"]
        now = line["key"].split("|")[2]
    else:
        now = promote_hash.item_hash(path, promote_plan.hash_kind(item))
    if e.get("state") in DRIFT_STATES:
        known = {e.get("item_hash"), e.get("held_hash")} | held.get(e["id"], set())
        if now not in known:
            return "drift", now
    return None, now


def _merged_on_main(clone, e):
    blob, text = promote_plan._aa_file(clone, e["aa_path"])
    return blob is not None and (e["item"], e.get("item_hash")) in origin_items(text)


def _mr_state(reply):
    return reply.get("state") if isinstance(reply, dict) else reply


def _pending_paths(vault, iid):
    return sorted({p["aa_path"] for p in ledger.promotion_state(vault).values()
                   if p.get("state") != "moved" and iid is not None and p.get("pending_mr_iid") == iid})


def _record_merge(vault, clone, e, can_read_main):
    blob = promote_plan._aa_file(clone, e["aa_path"])[0] if can_read_main else None
    if blob:
        promote_record.record(vault, "merged", e["item"], e["aa_path"], key=e.get("key"),
                              aa_blob=blob, clear_pending=True)
    else:
        promote_record.record(vault, "merged", e["item"], e["aa_path"], key=e.get("key"))
    if not can_read_main:
        return
    paths = {e["aa_path"]} | set(_pending_paths(vault, e.get("mr_iid")))
    for path in sorted(paths):
        b = promote_plan._aa_file(clone, path)[0]
        if b:
            promote_record.settle_blob(vault, path, b, mr_iid=e.get("mr_iid"), skip={e["id"]})


def _record_close(vault, e):
    promote_record.record(vault, "closed", e["item"], e["aa_path"], key=e.get("key"))
    for path in _pending_paths(vault, e.get("mr_iid")):
        promote_record.settle_blob(vault, path, None, mr_iid=e.get("mr_iid"))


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
                got = _mr_state(api(e["mr_iid"]))
            except Exception as ex:
                api_down = True
                problems.append(f"GitLab unreachable: {ex}")
                got = None
            if got in ("merged", "closed"):
                new = got
        if new is None:
            still_open.append(_entry(e))
            continue
        if not dry_run:
            if new == "merged":
                _record_merge(vault, clone, e, merge_ok)
            else:
                _record_close(vault, e)
        (merged if new == "merged" else closed).append(_entry(e))

    just_merged = {m["id"] for m in merged}
    history = _history(vault)
    held = _held_hashes(history)
    state_now = ledger.promotion_state(vault)
    drift, attention = [], []
    for e in sorted(state.values(), key=lambda x: x["id"]):
        st = "merged" if e["id"] in just_merged else e.get("state")
        if st in QUIET_STATES:
            continue
        kind, detail = condition(vault, dict(e, state=st), state_now, history, held)
        if kind == "drift":
            d = _entry(e)
            d["state"] = st
            d["item_hash_now"] = detail
            drift.append(d)
        elif kind:
            a = _entry(e)
            a["status"] = kind
            if kind == "moved":
                a["to"] = detail
                a["reason"] = f"the item now lives at {detail}; record the move with promote_record.py move"
            else:
                a["reason"] = detail
            attention.append(a)
    return {"merged": merged, "closed": closed, "still_open": still_open, "drift": drift,
            "needs_attention": attention, "unreachable": "; ".join(problems) or None}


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
        print(f"drift\t{_label(d)}\t{d['item_hash'] or '(never promoted)'} -> {d['item_hash_now']}")
    for a in r["needs_attention"]:
        print(f"attention\t{_label(a)}\t{a['status']}: {a['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
