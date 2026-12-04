#!/usr/bin/env python3
"""Decide which phases tonight's cycle needs, from what the vault holds. Reads, never writes.

    night_plan.py <vault> [--json] [--force-full] [--date YYYY-MM-DD]

The conductor (skills/dream) runs this after it has pulled, before any phase. Quiet nights
skip the vault's model phases; the cheap script phases and the briefing always run. It
runs no git and writes nothing: no ledger line, no file, no fetch. `--date` is the night's
date (default today; it picks the weekday of a full night). `--force-full` runs every phase.

Text output is a header and one line per phase, `RUN` or `skip`, then the evidence that
decided it. `--json` prints exactly

    {"full": false, "phases": {"fold": {"run": true, "why": "1 history file pending"}, ...},
     "report_inputs": {"memory": ["DECAY  card-slug: seen once, ..."]}}

`report_inputs` holds what the always-run report should carry and no phase needs (empty when
there is none). The phases are in this order, the conductor's: apply_ticks (ticks apply before the
vault phases, so an approved rebuild is tonight's work), fold, record, consolidate, rebuild, restyle,
compact, conformance, convergence, memory, promote-status, rank, report, brief, marker. A phase's `why`
names the evidence (`3 drift, 1 rename`), or says what was not found.

Each phase wakes on one input, and a night that has none of them skips it:

    fold         a `.jsonl` file in `augment_wiki/history.pending/` or `usage.pending/` that
                 `compact_index.py` has not already merged (name and sha-256 in the sidecar)
    record       `detect_changes.py --json` finds drift, a rename, a missing source or a
                 reappeared path (a notice alone does not)
    consolidate  an unprocessed source nobody has ruled on, by one of three ways in: an in-scope
                 file under a `#to-process` folder default with no index entry (the declared-folder
                 backlog of `gen_verify_queue.py`, minus files over 1500 lines and the likely new
                 half of a pending rename); a file under `harvest.paths` (the `>=N` form resolved as
                 gen_verify_queue does) that is not processed, when a project entity (`type: entity`,
                 `kind: project` in the index) carries its project folder's name in its title or file
                 basename (case and accents folded, the folder's leading number optional), else it
                 waits and `why` says `N harvest logs awaiting a project entity`, as the skill's
                 "owning entity exists" condition has it; an unindexed file in an in-scope or
                 undecided folder whose own `augment:` carries `#to-process`. Ruled, so never work,
                 and counted in `why` as `N held, M excluded`: `#excluded` on the source's own
                 `augment:` line; `#held` there (`source_write.py <vault> set <path> augment "#held"`;
                 removing it, or `#to-process`, releases the source); or an open or held queue item
                 naming the path in full, or by a basename unique among the candidates (matched as a
                 whole name: `log.md` is not in `backlog.md`).
    rebuild      a wiki note whose index status is `#stale`; a source that drifted (or was
                 renamed with an edit) and has notes citing it, which the record phase marks
                 `#stale` tonight; an item approved and pending a rebuild; or a tick about to
                 approve an item whose action is a rebuild
    restyle      `restyle_queue.py status` reports notes pending
    memory       `gen_memory_index.py --check` reports a DEFECT or LIKELY SAME (what dream 7b acts
                 on), or the index would change (ignored when there is no card). UNSTABLE, DECAY and
                 OFFER stand until the sweep rules on them, so they do not wake the phase: they
                 are passed to the always-run report as `report_inputs.memory` in the JSON
    apply_ticks  `apply_ticks.py --dry-run --json` reports a tick it would apply
    rank         an open queue item was added or updated, or a ranked item changed state or
                 revision, since the newest `view/briefings/ranking-YYYYMMDD.json`; ticks about
                 to be applied; no ranking file yet while an item is open. Compared by date: an
                 item is new when its id's date is after the ranking's, updated when a dated
                 line on it is. A revision bump on an item outside the ranked three carries no
                 date and is seen only through the three. The queue as it stands when the plan
                 runs is what is read: items the night's own phases add are not yet there, so
                 the conductor runs the plan again just before it ranks.
    promote-status  `promote.aa_clone` is set in config.yaml (a script phase, no model: the conductor
                 runs `promote_status.py <vault> --aa <clone> --queue`, with `--fetch` only when the
                 clone folder exists; `why` says which). Runs on every night, full or quiet, and
                 not at all when promotion is not configured, a full night included. It never fails
                 a night: unreachable aa or missing credentials are one report line. Like the
                 always phases, it does not stop the text header from reading `quiet night`.
    compact, conformance, convergence, report, brief, marker    always. Convergence draws
                 `convergence.slice` candidates (default 7).

A full night (`--force-full`, or the weekday `night.full_day` names in config.yaml, default
`sun`) runs every phase, so a slow drift surfaces even in a quiet week; `why` still names
anything pending. An input the plan cannot read wakes its phase (`why` says so): a skipped
phase must mean nothing was found, never that nothing could be looked at.
"""
import _cli
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _gen_util import load_config, scope_of, governing_rule, display_path, source_path, slice_size, DEFAULT_FULL_DAY
from _memory import fold
from detect_changes import nfc

HERE = os.path.dirname(os.path.abspath(__file__))
PHASES = ("apply_ticks", "fold", "record", "consolidate", "rebuild", "restyle", "compact", "conformance", "convergence",
          "memory", "promote-status", "rank", "report", "brief", "marker")
ALWAYS = ("compact", "conformance", "convergence", "report", "brief", "marker")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
BRIEFINGS = "augment_wiki/view/briefings"
OVERSIZE_LINES = 1500        # gen_verify_queue.py: a larger source is held back from the backlog
NOTE_TYPES = ("concept", "entity", "tension", "theme", "hub", "view")
_RANKING = re.compile(r"ranking-(\d{8})\.json$")
_STAMP = re.compile(r"\*\*(\d{4}-\d{2}-\d{2})\b")
_ACTIONABLE = re.compile(r"^(DEFECT|LIKELY SAME)\b")      # what dream 7b acts on; the rest only goes to the report
_FINDING = re.compile(r"^(DEFECT|LIKELY SAME|UNSTABLE|DECAY|OFFER)\b")


def run_script(name, vault, *args):
    """(returncode, stdout, stderr) of `scripts/<name>.py <vault> <args>`; (None, "", error) when it cannot run."""
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), vault, *args],
                           capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.SubprocessError) as err:
        return None, "", str(err)
    return r.returncode, r.stdout, r.stderr


def json_lines(text):
    """The JSON objects of `text`, one per non-blank line."""
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def join(parts):
    return ", ".join(p for p in parts if p)


def counts(findings, kinds):
    """`3 drift, 1 rename` for the finding types present, in the order of `kinds`."""
    return join(f"{sum(1 for f in findings if f.get('type') == k)} {k}"
                for k in kinds if any(f.get("type") == k for f in findings))


# ---- inputs ----

def read_index(vault):
    p = os.path.join(vault, "augment_wiki/index.jsonl")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def pending_files(vault, folder, target):
    """The `.jsonl` files in `folder` that `compact_index.py` has not merged into `target` yet."""
    d = os.path.join(vault, "augment_wiki", folder)
    if not os.path.isdir(d):
        return []
    marks = set()
    sidecar = os.path.join(vault, "augment_wiki", target + ".merged")
    if os.path.exists(sidecar):
        with open(sidecar, encoding="utf-8") as f:
            marks = {l.strip() for l in f if l.strip()}
    out = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".jsonl"):
            continue
        with open(os.path.join(d, name), "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        if f"{name} {sha}" not in marks:
            out.append(name)
    return out


def detect(vault):
    """(findings, error) from `detect_changes.py --json`."""
    rc, out, err = run_script("detect_changes", vault, "--json")
    if rc != 0:
        return [], f"detect_changes failed: {(err or out).strip().splitlines()[-1:] or ['no output']}"
    try:
        return json_lines(out), None
    except ValueError as e:
        return [], f"detect_changes output unreadable ({e})"


def ticks(vault, date):
    """(decisions, error) from `apply_ticks.py --dry-run --json`."""
    rc, out, err = run_script("apply_ticks", vault, "--dry-run", "--json", "--today", date.isoformat())
    if rc != 0:
        return [], f"apply_ticks --dry-run failed: {(err or out).strip().splitlines()[-1:] or ['no output']}"
    try:
        data = json.loads(out) if out.strip() else []
    except ValueError as e:
        return [], f"apply_ticks output unreadable ({e})"
    return data, None


def queue_entries(vault):
    """(live queue items, error): every non-struck item of the curated tail, any state."""
    try:
        import sweep_queue as SQ
        return SQ.live_entries(vault), None
    except Exception as e:      # a queue that cannot be read must not look empty
        return [], f"queue unreadable ({e.__class__.__name__}: {e})"


def source_tags(vault, rel):
    """The status tags on a source's own `augment:` line (frontmatter or bare), lowercased."""
    try:
        with open(source_path(vault, rel), encoding="utf-8", errors="replace") as f:
            head = f.read(6000)
    except OSError:
        return set()
    tags = set()
    for m in re.finditer(r"^augment:[ \t]*(.*)$", head, re.M):
        tags |= {t.lower() for t in re.findall(r"#[\w-]+", m.group(1))}
    return tags


def line_count(vault, rel):
    try:
        with open(source_path(vault, rel), encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except OSError:
        return 0


def harvest_dirs(vault, cfg):
    """The folders `harvest.paths` declares, resolved as `gen_verify_queue.py` does: a literal folder,
    or `<base> >=N <label>`, the subfolders of `<base>` whose number is N or more."""
    out = []
    for p in ((cfg.get("harvest") or {}).get("paths") or []):
        m = re.match(r"(.+?)\s*>=\s*(\d+)", str(p))
        if m:
            base, thr = m.group(1).strip(), int(m.group(2))
            bd = os.path.join(vault, base)
            if os.path.isdir(bd):
                for name in sorted(os.listdir(bd)):
                    lead = re.match(r"(\d+)", name)
                    if os.path.isdir(os.path.join(bd, name)) and lead and int(lead.group(1)) >= thr:
                        out.append(os.path.join(base, name))
        elif os.path.isdir(os.path.join(vault, str(p))):
            out.append(str(p))
    return out


def _words(text):
    """`text` as lower-case, accent-free words joined by single spaces."""
    return " ".join(re.findall(r"[a-z0-9]+", fold(text)))


def project_names(index):
    """The title and the file basename of every project entity in the index, as `_words`."""
    out = []
    for e in index:
        if e.get("type") == "entity" and e.get("kind") == "project":
            out += [_words(e.get("title") or ""), _words(os.path.basename(str(e.get("id", ""))).rsplit(".", 1)[0])]
    return [n for n in out if n]


def has_project_entity(folder, names):
    """True when a project entity's title or basename carries the project folder's name (the number in front of it optional)."""
    full = _words(folder)
    keys = {full, re.sub(r"^\d+ ?", "", full)} - {""}
    return any(f" {k} " in f" {n} " for k in keys for n in names)


def names_in(key, text):
    """True when `key` (a path or a file name) is written in `text` as a whole name: not inside a longer one."""
    return re.search(r"(?<![\w.\-])" + re.escape(key) + r"(?!\w)", text) is not None


def md_files(vault, folder):
    return [nfc(os.path.relpath(f, vault)) for f in
            sorted(glob.glob(os.path.join(vault, folder, "**/*.md"), recursive=True))]


def vault_md_files(vault):
    """Every `.md` of the vault outside the method folders and dot-folders, as vault-relative paths."""
    out = []
    for base, dirs, files in os.walk(vault):
        top = os.path.relpath(base, vault).split(os.sep)[0]
        if top in ("augment_wiki", "augment_memory", "augment_plugin") or (top.startswith(".") and top != "."):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        out += [nfc(os.path.relpath(os.path.join(base, f), vault)) for f in files if f.endswith(".md")]
    return sorted(out)


def backlog(vault, cfg, index, findings, items):
    """The unprocessed sources waiting for the consolidate phase: {"work", "held", "excluded", "awaiting"} as
    {path: kind} / [path], kind one of `folder`, `harvest`, `tagged`; `awaiting` is the harvest logs whose
    project has no project entity yet.

    Three ways in: an in-scope file a `#to-process` folder default governs with no index entry
    (`gen_verify_queue.py`'s declared-folder backlog; over-large files and the new half of a pending
    rename left out); a file under `harvest.paths` that is not processed; an unindexed file in an
    in-scope or undecided folder whose own `augment:` carries `#to-process`.
    Ruled, so never work: `#excluded` on its own `augment:` line (excluded); `#held` there, or an open
    or held queue item that names the path in full, or by a basename unique among the candidates (held)."""
    indexed = {nfc(e["id"]) for e in index if str(e.get("id", "")).endswith(".md")}
    processed = {nfc(e["id"]) for e in index if str(e.get("id", "")).endswith(".md")
                 and not str(e["id"]).startswith("augment_wiki/") and e.get("status") == "processed"}
    renaming = {nfc(f["new"]) for f in findings if f.get("type") == "rename" and f.get("new")}
    live = [nfc(i.text) for i in items if i.state in ("open", "held")]
    cand = {}                                    # path -> kind, the first way in wins
    project = {}                                 # harvest log -> its project folder's name

    for r in ((cfg.get("scope") or {}).get("rules") or []):
        if not (r.get("in_scope") or r.get("in_scope_from") is not None) or r.get("default") != "#to-process":
            continue
        if not os.path.isdir(os.path.join(vault, str(r.get("path", "")))):
            continue
        for rel in md_files(vault, str(r.get("path", ""))):
            if governing_rule(rel, cfg) is not r or scope_of(rel, cfg) != "in":
                continue
            if rel in indexed or rel in renaming or line_count(vault, rel) > OVERSIZE_LINES:
                continue
            cand.setdefault(rel, "folder")
    for d in harvest_dirs(vault, cfg):
        for rel in md_files(vault, d):
            if rel not in processed and rel not in renaming:
                cand.setdefault(rel, "harvest")
                project.setdefault(rel, os.path.basename(d.rstrip("/")))
    for rel in vault_md_files(vault):
        if rel in cand or rel in indexed or rel in renaming:
            continue
        if scope_of(rel, cfg) in ("in", "undecided") and "#to-process" in source_tags(vault, rel):
            cand[rel] = "tagged"

    names = {}
    for rel in cand:
        names[os.path.basename(rel)] = names.get(os.path.basename(rel), 0) + 1
    entities = project_names(index)
    work, held, excluded, awaiting = {}, [], [], []
    for rel, kind in cand.items():
        tags = source_tags(vault, rel)
        keys = {rel, nfc(display_path(rel, cfg))}
        base = os.path.basename(rel)
        if names[base] == 1:
            keys.add(base)
        if "#excluded" in tags:
            excluded.append(rel)
        elif "#held" in tags or any(names_in(k, text) for k in keys for text in live):
            held.append(rel)
        elif kind == "harvest" and not has_project_entity(project.get(rel, ""), entities):
            awaiting.append(rel)
        else:
            work[rel] = kind
    return {"work": work, "held": held, "excluded": excluded, "awaiting": awaiting}


def restyle_pending(vault):
    """(pending count, error) from `restyle_queue.py status`."""
    rc, out, err = run_script("restyle_queue", vault, "status")
    if rc != 0:
        return 0, f"restyle_queue status failed: {(err or out).strip().splitlines()[-1:] or ['no output']}"
    m = re.search(r"(\d+) pending", out)
    return (int(m.group(1)) if m else 0), None


def memory_findings(vault):
    """(finding lines, index would change, error) from `gen_memory_index.py --check`."""
    rc, out, err = run_script("gen_memory_index", vault, "--check")
    if rc is None or (rc not in (0, 1)):
        return [], False, f"gen_memory_index --check failed: {(err or out).strip().splitlines()[-1:] or ['no output']}"
    lines = out.splitlines()
    head = lines[0] if lines else ""
    # with no card the script writes no index, so a missing one is not a change to make
    stale_index = "index would change" in head and not head.startswith("memory: 0 card")
    return [l for l in lines if _FINDING.match(l)], stale_index, None


def newest_ranking(vault):
    """(date, entries, error) of the newest ranking file; (None, [], None) when there is none."""
    d = os.path.join(vault, BRIEFINGS)
    names = sorted((m.group(1), n) for n in (os.listdir(d) if os.path.isdir(d) else [])
                   for m in [_RANKING.fullmatch(n)] if m)
    if not names:
        return None, [], None
    stamp, name = names[-1]
    day = datetime.datetime.strptime(stamp, "%Y%m%d").date()
    try:
        with open(os.path.join(d, name), encoding="utf-8") as f:
            top = json.load(f).get("top") or []
        return day, [t for t in top if isinstance(t, dict)], None
    except (OSError, ValueError, AttributeError) as e:
        return day, [], f"{name} unreadable ({e.__class__.__name__})"


def id_date(item_id):
    """The date an item id was minted (`CV-261204-1`, `CV-2026-12-04-1`); None for the legacy `Q-MMDD-n`."""
    m = re.search(r"-(\d{2})(\d{2})(\d{2})-\d+$", item_id)
    try:
        if m:
            return datetime.date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.search(r"-(\d{4})-(\d{2})-(\d{2})-\d+$", item_id)
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None
    except ValueError:
        return None


def queue_changes(items, since, top):
    """(added, updated, changed ranked) item ids since the ranking dated `since`; an item born on that date counts as added (the ranking was written before it)."""
    added, updated = [], []
    state = {}
    for it in items:
        item_id = it.parts()[0]
        state[item_id] = it
        if it.state != "open":
            continue
        born = id_date(item_id)
        if born and born >= since:
            added.append(item_id)
        elif any(datetime.date.fromisoformat(s) > since for s in _STAMP.findall(it.text)):
            updated.append(item_id)
    changed = []
    for t in top:
        it = state.get(t.get("id"))
        if it is None or it.state != "open" or it.current_rev != t.get("rev"):
            changed.append(str(t.get("id")))
    return added, updated, changed


# ---- the plan ----

def full_day(cfg):
    """The three-letter weekday `night.full_day` names, `sun` when absent or not a weekday."""
    v = str(((cfg.get("night") or {}) if isinstance(cfg.get("night"), dict) else {}).get("full_day")
            or DEFAULT_FULL_DAY).strip().lower()[:3]
    return v if v in DAYS else DEFAULT_FULL_DAY


def plan(vault, date, force_full=False):
    """{"full": bool, "phases": {name: {"run": bool, "why": str}}} for the night of `date`."""
    cfg = load_config(vault)
    fd = full_day(cfg)
    wd = DAYS[date.weekday()]
    full = bool(force_full) or wd == fd
    full_why = "--force-full" if force_full else f"full night ({fd})"

    # (run, why) from evidence; None run means nothing found
    found = {}

    def wake(phase, why):
        found[phase] = why

    index = read_index(vault)
    items, queue_err = queue_entries(vault)

    hist = pending_files(vault, "history.pending", "history.jsonl")
    use = pending_files(vault, "usage.pending", "usage.jsonl")
    if hist or use:
        wake("fold", join([f"{len(hist)} history file pending" if hist else "",
                           f"{len(use)} usage file pending" if use else ""]))

    findings, err = detect(vault)
    real = [f for f in findings if f.get("type") in ("drift", "rename", "missing", "reappeared")]
    if err:
        wake("record", err)
    elif real:
        wake("record", counts(real, ("drift", "rename", "missing", "reappeared")))

    bl = {"work": {}, "held": [], "excluded": [], "awaiting": []}
    try:
        bl = backlog(vault, cfg, index, findings, items)
    except Exception as e:
        wake("consolidate", f"backlog unreadable ({e.__class__.__name__}: {e})")
    ruled = join([f"{len(bl['held'])} held" if bl["held"] else "", f"{len(bl['excluded'])} excluded" if bl["excluded"] else ""])
    waiting = f"{len(bl['awaiting'])} harvest logs awaiting a project entity" if bl["awaiting"] else ""
    if bl["work"]:
        kinds = list(bl["work"].values())
        wake("consolidate", join([f"{kinds.count('folder')} unprocessed #to-process" if "folder" in kinds else "",
                                  f"{kinds.count('harvest')} harvest log(s)" if "harvest" in kinds else "",
                                  f"{kinds.count('tagged')} tagged #to-process" if "tagged" in kinds else "", ruled, waiting]))

    stale = [e for e in index if str(e.get("id", "")).startswith("augment_wiki/")
             and e.get("type") in NOTE_TYPES and e.get("status") == "#stale"]
    produced = {str(e.get("id")): e.get("produced") or [] for e in index}
    marks = [f for f in real if (f["type"] == "drift" or (f["type"] == "rename" and f.get("edited")))
             and (f.get("produced") or produced.get(f.get("id") or f.get("old")))]
    rebuild = join([f"{len(stale)} stale" if stale else "",
                    f"{len(marks)} source(s) changed under notes" if marks else ""])
    pend = [i for i in items if i.state == "pending-rebuild"]
    if pend:
        rebuild = join([rebuild, f"{len(pend)} approved rebuild"])

    decisions, tick_err = ticks(vault, date)
    would = [d for d in decisions if d.get("status") == "WOULD-APPLY"]
    by_id = {i.parts()[0]: i for i in items}
    tick_rebuilds = [d for d in would if d.get("verdict") == "approve" and by_id.get(d.get("id"))
                     and by_id[d["id"]].rebuild]
    if tick_rebuilds:
        rebuild = join([rebuild, f"{len(tick_rebuilds)} tick approving a rebuild"])
    if rebuild:
        wake("rebuild", rebuild)
    if tick_err:
        wake("apply_ticks", tick_err)
    elif would:
        wake("apply_ticks", f"{len(would)} tick(s) to apply")

    n, err = restyle_pending(vault)
    if err:
        wake("restyle", err)
    elif n:
        wake("restyle", f"{n} notes pending")

    lines, would_change, err = memory_findings(vault)
    report_inputs = {}
    mem_skip = "no DEFECT, LIKELY SAME or index change"
    if err:
        wake("memory", err)
    else:
        acts = [l for l in lines if _ACTIONABLE.match(l)]
        rest = [l for l in lines if not _ACTIONABLE.match(l)]
        if rest:
            report_inputs["memory"] = [" ".join(l.split()) for l in rest]
            mem_skip += f" ({len(rest)} standing finding(s) go to the report)"
        if acts or would_change:
            kinds = {}
            for l in acts:
                k = _FINDING.match(l).group(1)
                kinds[k] = kinds.get(k, 0) + 1
            wake("memory", join([f"{v} {k}" for k, v in kinds.items()] + (["index would change"] if would_change else [])))

    day, top, rank_err = newest_ranking(vault)
    open_items = [i for i in items if i.state == "open"]
    rank_skip = None
    if queue_err:
        wake("rank", queue_err)
    elif rank_err:
        wake("rank", rank_err)
    elif day is None:
        if open_items:
            wake("rank", f"no ranking file yet, {len(open_items)} open")
        else:
            rank_skip = "no open items and no ranking file"
    else:
        added, updated, changed = queue_changes(items, day, top)
        why = join([f"{len(added)} added" if added else "", f"{len(updated)} updated" if updated else "",
                    f"{len(changed)} ranked item(s) changed" if changed else "",
                    f"{len(would)} tick(s) to apply" if would else ""])
        if why:
            wake("rank", f"{why} since ranking-{day:%Y%m%d}")
        else:
            rank_skip = f"queue unchanged since ranking-{day:%Y%m%d}"

    pr = cfg.get("promote") if isinstance(cfg.get("promote"), dict) else {}
    clone = str(pr.get("aa_clone") or "").strip()
    if clone:
        path = clone if os.path.isabs(clone) else os.path.join(vault, clone)
        wake("promote-status", "promote configured: drift and attention, merge state with --fetch" if os.path.isdir(path)
             else f"promote configured: drift and attention; no clone at {clone}, merge state skipped")

    consolidate_skip = f"nothing unruled in the backlog ({ruled})" if ruled else "no unprocessed #to-process source"
    skips = {
        "fold": "no pending connector or usage files",
        "record": "no drift, rename, missing or reappeared source",
        "consolidate": "; ".join(x for x in (consolidate_skip, waiting) if x),
        "rebuild": "no stale note, no changed source, no approved rebuild",
        "restyle": "no restyle queue pending",
        "memory": mem_skip,
        "apply_ticks": "no tick to apply",
        "promote-status": "promote is not configured (no promote.aa_clone)",
        "rank": rank_skip or "queue unchanged",
    }
    out = {}
    for ph in PHASES:
        if ph in ALWAYS:
            why = f"always, slice {slice_size(cfg)}" if ph == "convergence" else "always"
            out[ph] = {"run": True, "why": why}
        elif ph in found:
            out[ph] = {"run": True, "why": f"{full_why}; {found[ph]}" if full and ph != "promote-status" else found[ph]}
        elif full and ph != "promote-status":
            out[ph] = {"run": True, "why": f"{full_why}; {skips[ph]}"}
        else:
            out[ph] = {"run": False, "why": skips[ph]}
    return {"full": full, "phases": out, "report_inputs": report_inputs}


def render(result, date):
    """The plan as text: a header, then one line per phase."""
    head = f"night plan {date.isoformat()} ({DAYS[date.weekday()]}): " + (
        "full night" if result["full"] else "quiet night" if all(
            p["run"] is False or n in ALWAYS or n == "promote-status" for n, p in result["phases"].items())
        else "work found")
    rows = [f"{'RUN ' if p['run'] else 'skip'}  {n:<12} {p['why']}" for n, p in result["phases"].items()]
    return "\n".join([head] + rows)


def main():
    args = sys.argv[1:]
    as_json, force = "--json" in args, "--force-full" in args
    date = datetime.date.today()
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--date":
            if i + 1 >= len(args):
                sys.exit("night_plan.py: --date needs YYYY-MM-DD")
            try:
                date = datetime.date.fromisoformat(args[i + 1])
            except ValueError:
                sys.exit(f"night_plan.py: --date {args[i + 1]!r} is not YYYY-MM-DD")
            i += 1
        elif a.startswith("-") and a not in ("--json", "--force-full"):
            print(f"{sys.argv[0]}: unknown option {a!r}; the first argument is the vault path. Try --help.",
                  file=sys.stderr)
            sys.exit(2)
        elif not a.startswith("-"):
            rest.append(a)
        i += 1
    vault = rest[0] if rest else "."
    if not os.path.isfile(os.path.join(vault, "augment_wiki/index.jsonl")):
        print(f"night_plan.py: {vault} is not a vault (no augment_wiki/index.jsonl)", file=sys.stderr)
        sys.exit(1)
    result = plan(vault, date, force)
    print(json.dumps(result, ensure_ascii=False) if as_json else render(result, date))


if __name__ == "__main__":
    main()
