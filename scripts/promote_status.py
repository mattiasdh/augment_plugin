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

    python3 promote_status.py <vault> [--aa <clone>] [--fetch] [--dry-run] [--json] [--queue]
    python3 promote_status.py <vault> --room [--json]
    python3 promote_status.py <vault> --candidate ITEM --aa-path A [--key K] --why TEXT [--date D]

Text output: one line per change (`merged`, `closed`), an `unreachable` line when a part
could not be read, one `drift` line per pair, then one `attention` line per pair needing it.
`--json` prints the whole result. Exit 0, 2 on a usage error, 3 when the ledger refuses a
transition.

**Queue** (`--queue`, the night's script phase `promote-status`, design §7). After the status
above, each drift pair and each needs-attention pair that has no live (open or held) `PR-`
item becomes a prepared queue item of type `PR` (never a gate), through `sweep_queue.add_item`:

  - drift: `recommendation` approve when the change touches promoted substance, hold when it is
    only whitespace or typo-scale. The size heuristic reads the augment diff between the version
    the pair was last promoted from (`git show <vault_commit>:<item>`) and the file now,
    whitespace collapsed: identical is whitespace-only (hold); else the characters that differ
    (difflib opcodes, the larger side of each) are counted, and at most `TYPO_CHARS` (15)
    characters in at most `TYPO_EDITS` (2) edits is typo-scale (hold); anything larger, or an old
    version git cannot give, is approve. `on-approve` is `promote_record.py . queue --item I
    --aa-path A [--key K]`, `on-reject` is the same with `hold ... --hash <hash now>`, so the same
    version is not offered again and a later change is.
  - needs attention: `moved` is approve with `on-approve` `promote_record.py . move --item OLD
    --aa-path A --to NEW`; `item-missing` and `decision-changed` need a conversation, so the item
    has no `on-approve` (not tickable: answered in a sweep, the work done, then `resolve`) and
    recommendation hold. Their `on-reject` is `promote_record.py . hold ... --hash <situation>`,
    8 hex of the kind, its detail and, for `decision-changed`, the keys of the entity's
    decision lines of that date (`situation_hash`): a rejected situation is not offered again (the text output marks it
    `(held)`) until it changes. A `proposed` pair is not queued for attention (no hold while its MR
    is open); it is offered once the MR merges.
  - `signals` `age=<days since the pair's last line> blocks=no settles=1`.
  - Linked pairs are never queued. At most `CAP_PER_WEEK` (3) new `PR-` items per ISO week in
    total, counted from the live queue and its archive by the date in the id, drift first, then
    attention; the rest wait (reported as `deferred`). A pair `declined` is never drift.

`--queue` exits 0 when aa or GitLab is unreachable (the `unreachable` line is the report); only a
refused ledger transition exits 3. `--room` prints the slots the week still has. `--candidate`
adds one promotion candidate (the night's rank subagent, `skills/dream/references/rank.md`): refused
(exit 3, nothing written) when the cap is spent, when the line approving would write is refused
by the ledger (an aa path outside `aa_memory/`, a malformed key), when the pair already has any record (declined
included: never offered again unless a sweep reopens it, `promote_record.py queue`) or a live `PR-`
item; `on-approve` is `queue`, `on-reject` is `decline`.

Importable: `status(vault, aa_clone=None, api=None, fetch=False, dry_run=False) -> dict(merged,
closed, still_open, drift, needs_attention, unreachable)`; `condition(vault, e, ...)` gives one
pair's drift or attention (the promotions view uses it). `api(mr_iid)` returns the merge
request as a dict with a `state` (or the state string) and raises on any failure; the default
is `gitlab_api`.
"""
import _cli
import argparse, datetime, difflib, hashlib, json, os, re, shutil, subprocess, sys, urllib.request
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
import promote_hash
import promote_plan
import promote_record
import sweep_queue as sq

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


def situation_hash(vault, e, kind, detail):
    """8 hex naming one needs-attention situation, so a `hold` of it (the item's `on-reject`) keeps
    it from being offered again until it changes: the kind and its detail (the new path, the places
    that fit), and for `decision-changed` the keys of the entity's decision lines of the record's
    date (the lines that could be the changed one; a decision of another day is not a change)."""
    parts = [kind, str(detail)]
    if kind == "decision-changed":
        path = os.path.join(str(vault), e["item"])
        day = (e.get("key") or "").split("|")[0]
        parts += sorted(d["key"] for d in promote_hash.decision_lines(path) if d["date"] == day)
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:8]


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
            a["state"] = st
            a["status"] = kind
            if kind == "moved":
                a["to"] = detail
                a["reason"] = f"the item now lives at {detail}; record the move with promote_record.py move"
            else:
                a["reason"] = detail
            a["situation"] = situation_hash(vault, e, kind, detail)
            a["held"] = a["situation"] in held.get(e["id"], set())
            attention.append(a)
    return {"merged": merged, "closed": closed, "still_open": still_open, "drift": drift,
            "needs_attention": attention, "unreachable": "; ".join(problems) or None}


CAP_PER_WEEK = 3
TYPO_CHARS, TYPO_EDITS = 15, 2
PR_ID = re.compile(r"\bPR-(\d{6})-\d+\b")
_ASK = "Queue it for the next promote session, or hold this version."


def _week(day):
    c = day.isocalendar()
    return (c[0], c[1])


def week_used(vault, day=None):
    """How many `PR-` items were added in the ISO week of `day`, from the live queue and its archive."""
    day = day or datetime.date.today()
    ids = {m.group(0) for m in PR_ID.finditer(sq.Queue.read(vault).render() + "\n" + sq.archive_text(vault))}
    n = 0
    for i in ids:
        yy, mm, dd = (int(i[3 + k:5 + k]) for k in (0, 2, 4))
        try:
            n += _week(datetime.date(2000 + yy, mm, dd)) == _week(day)
        except ValueError:
            pass
    return n


def week_room(vault, day=None):
    return max(0, CAP_PER_WEEK - week_used(vault, day))


def _queued_labels(vault):
    """The text of the live `PR-` items (open, held, pending), where a pair's label is looked for."""
    return "\n".join(i.first for i in sq.live_entries(vault) if i.first.lstrip("- ").startswith("PR-"))


def _qtext(label):
    return label.replace("|", "/")


def size_of_change(old, new):
    """(kind, chars, edits): `same` (whitespace only), `typo` or `substance`; see the module doc."""
    if old is None or new is None:
        return "substance", None, None
    a, b = " ".join(old.split()), " ".join(new.split())
    if a == b:
        return "same", 0, 0
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    chars = sum(max(i2 - i1, j2 - j1) for _, i1, i2, j1, j2 in ops)
    return ("typo" if chars <= TYPO_CHARS and len(ops) <= TYPO_EDITS else "substance"), chars, len(ops)


def _old_text(vault, e):
    try:
        commit = ledger.promotion_state(vault)[e["id"]].get("vault_commit")
    except KeyError:
        commit = None
    return promote_plan._git(vault, "show", f"{commit}:{e['item']}") if commit else None


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _cmd(script, *words):
    return f'python3 "${{CLAUDE_PLUGIN_ROOT}}/scripts/{script}.py" . ' + " ".join(words)


def _pair_args(e):
    out = ["--item", e["item"], "--aa-path", e["aa_path"]]
    if e.get("key"):
        out += ["--key", "'" + e["key"] + "'"]
    return out


def _age(vault, e, day):
    try:
        last = ledger.promotion_state(vault)[e["id"]].get("date")
        return max(0, (day - datetime.date.fromisoformat(str(last)[:10])).days)
    except (KeyError, ValueError):
        return 0


def _drift_item(vault, e):
    kind, chars, edits = size_of_change(_old_text(vault, e) if not e.get("key") else None,
                                        _read(os.path.join(vault, e["item"])))
    if kind == "same":
        rec, why = "hold", "only whitespace changed since it was last promoted"
    elif kind == "typo":
        rec, why = "hold", f"typo-scale change ({chars} characters in {edits} edit(s)) since it was last promoted"
    else:
        rec, why = "approve", ("it changed since it was last promoted" if chars is None else
                               f"{chars} characters changed in {edits} edit(s) since it was last promoted")
    pair = _pair_args(e)
    return dict(text=f"drift: {_label(e)} changed in augment", ask=_ASK, recommendation=rec, reason=why,
                on_approve=[_cmd("promote_record", "queue", *pair)],
                on_reject=[_cmd("promote_record", "hold", *pair, "--hash", e["item_hash_now"])])


def _attention_item(vault, e):
    base = dict(text=f"attention: {_label(e)}: {e['reason']}")
    hold = _cmd("promote_record", "hold", *_pair_args(e), "--hash", e["situation"])
    if e["status"] == "moved":
        return dict(base, ask="Record the move, or leave it.", recommendation="approve",
                    reason="the item was moved, exactly one new place fits",
                    on_approve=[_cmd("promote_record", "move", *_pair_args(e), "--to", e["to"])],
                    on_reject=[hold])
    return dict(base, ask="Answer in a sweep: say what became of the item, then resolve; reject leaves it.",
                recommendation="hold", reason=f"{e['status']}: this needs a conversation, not a tick",
                on_reject=[hold])


def queue_items(vault, result, day=None, dry_run=False):
    """Queue the drift and attention pairs of a `status` result within the weekly cap.

    Returns {"added": [(id, label)], "deferred": n, "already": n, "held": n}; with `dry_run`
    nothing is written and the ids are None. An attention pair held at its situation, or still
    `proposed` (a hold cannot be written while its MR is open; offered once the MR settles), is not
    queued and counts as held."""
    vault = str(vault)
    day = day or datetime.date.today()
    room = week_room(vault, day)
    have = _queued_labels(vault)
    added, deferred, already, held = [], 0, 0, 0
    todo = [("drift", d) for d in result["drift"]] + [("attention", a) for a in result["needs_attention"]]
    for kind, e in todo:
        if e.get("state") == "linked":
            continue
        if kind == "attention" and (e.get("held") or e.get("state") == "proposed"):
            held += 1
            continue
        label = _label(e)
        if _qtext(label) in have:
            already += 1
            continue
        if room <= 0:
            deferred += 1
            continue
        spec = (_drift_item if kind == "drift" else _attention_item)(vault, e)
        iid = None
        if not dry_run:
            sig = f"age={_age(vault, e, day)} blocks=no settles=1"
            iid = sq.add_item(vault, "PR", spec.pop("text"), spec.pop("ask"), day, signals=sig, **spec)
        added.append((iid, label))
        room -= 1
    return {"added": added, "deferred": deferred, "already": already, "held": held}


class CandidateRefused(Exception):
    pass


def add_candidate(vault, item, aa_path, why, key=None, day=None):
    """One promotion candidate as a prepared `PR` item; `CandidateRefused` (nothing written) when the cap
    is spent, the pair has any record (declined: never again) or has a live `PR-` item."""
    vault = str(vault)
    day = day or datetime.date.today()
    item = promote_record.norm_path(item, "--item")
    aa_path = promote_record.norm_path(aa_path, "--aa-path")
    pid = promote_record.pair_id(aa_path, item, key)
    known = ledger.promotion_state(vault).get(pid)
    if known:
        raise CandidateRefused(f"{pid} already has a record ({known.get('state')}); a declined pair is not offered again")
    e = {"item": item, "aa_path": aa_path, "key": key}
    if _qtext(_label(e)) in _queued_labels(vault):
        raise CandidateRefused(f"{_label(e)} is already a live PR item")
    if week_room(vault, day) <= 0:
        raise CandidateRefused(f"the cap of {CAP_PER_WEEK} PR items this week is spent")
    if key:
        now = key.split("|")[2] if key.count("|") == 2 else None
    else:
        path = os.path.join(vault, item)
        now = promote_hash.item_hash(path, promote_plan.hash_kind(item)) if os.path.isfile(path) else None
    if not now:
        raise CandidateRefused(f"{item} cannot be hashed (not on disk, or a malformed --key)")
    trial = promote_record._line(None, pid, item, aa_path, "queued", day.isoformat(),
                                 {"item_hash": now, "key": key})
    problems = ledger.validate(trial)
    if problems:
        raise CandidateRefused(f"approving would be refused by the ledger: {'; '.join(problems)}")
    pair = _pair_args(e) + ["--hash", now]
    return sq.add_item(vault, "PR", f"candidate: {_label(e)}: {why}",
                       "Queue it for the next promote session, or decline it for good.", day,
                       recommendation="approve", reason=why,
                       on_approve=[_cmd("promote_record", "queue", *pair)],
                       on_reject=[_cmd("promote_record", "decline", *pair)],
                       signals="age=0 blocks=no settles=1")


def _label(e):
    return e["item"] + (f" [{e['key']}]" if e.get("key") else "") + f" -> {e['aa_path']}"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="promote_status.py", description=__doc__.strip().splitlines()[0])
    ap.add_argument("vault")
    ap.add_argument("--aa", help="path of the aa clone")
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--dry-run", action="store_true", dest="dry_run")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--queue", action="store_true")
    ap.add_argument("--room", action="store_true")
    ap.add_argument("--candidate", metavar="ITEM")
    ap.add_argument("--aa-path", dest="aa_path")
    ap.add_argument("--key")
    ap.add_argument("--why")
    ap.add_argument("--date")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    try:
        day = datetime.date.fromisoformat(args.date) if args.date else None
    except ValueError:
        print("promote_status.py: --date must be YYYY-MM-DD", file=sys.stderr)
        return 2
    if args.room:
        room = week_room(args.vault, day)
        print(json.dumps({"room": room, "cap": CAP_PER_WEEK}) if args.json else str(room))
        return 0
    if args.candidate:
        if not args.aa_path or not args.why:
            print("promote_status.py: --candidate needs --aa-path and --why", file=sys.stderr)
            return 2
        try:
            print(add_candidate(args.vault, args.candidate, args.aa_path, args.why, args.key, day))
        except CandidateRefused as e:
            print(f"promote_status.py: {e}", file=sys.stderr)
            return 3
        except (promote_record.PromotionError, sq.QueueError, sq.Refused) as e:
            print(f"promote_status.py: {e}", file=sys.stderr)
            return 2
        return 0
    try:
        r = status(args.vault, args.aa, fetch=args.fetch, dry_run=args.dry_run)
        q = queue_items(args.vault, r, day, dry_run=args.dry_run) if args.queue else None
    except (sq.QueueError, sq.Refused) as e:
        print(f"promote_status.py: {e}", file=sys.stderr)
        return 3
    except promote_record.PromotionError as e:
        for p in e.problems:
            print(f"promote_status.py: {p}", file=sys.stderr)
        return e.code
    if args.json:
        print(json.dumps(dict(r, queued=q) if q else r, ensure_ascii=False, indent=1))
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
        print(f"attention\t{_label(a)}\t{a['status']}: {a['reason']}" + (" (held)" if a.get("held") else ""))
    if q:
        for iid, label in q["added"]:
            print(f"queued\t{iid or '(dry run)'}\t{label}")
        if q["deferred"]:
            print(f"deferred\t{q['deferred']} pair(s) wait for next week (cap {CAP_PER_WEEK} a week)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
