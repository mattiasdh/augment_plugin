#!/usr/bin/env python3
"""Regenerate the derivable header of augment_wiki/verify-queue.md (DREAM phase 8).

The queue is a CURRENT-STATE dashboard, not an append log. Everything above the
`## Queued for confirmation` marker (State, Health, Undeclared census) is
regenerated from index.jsonl on every run, so those numbers are never stale.
Everything from the marker down is CURATED: the live judgement items, edited only by
`sweep_queue.py` (resolved items move to `verify-queue.archive.md`), plus the previous
run's log. That curated tail is preserved as it stands, with three exceptions, all owned by
`sweep_queue.py`: an entry whose id is already in `verify-queue.archive.md` is not carried
(nothing archived is resurrected), every run-log entry but the latest moves to the
archive, and the pending files in `augment_wiki/observations.pending/` (written by
`observe.py`) are merged into `## System observations` and deleted. Run from the vault root.
"""
import _cli
import glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ledger
from _gen_util import stamp, load_queue, load_config, scope_of, governing_rule, undecided_folders, display_path, source_path
from detect_changes import is_source_entry, likely_rename, edited_rename, resolve, nfc
from collections import Counter

ROOT = _cli.vault_arg()
IDX = os.path.join(ROOT, "augment_wiki/index.jsonl")
QUEUE = os.path.join(ROOT, "augment_wiki/verify-queue.md")
MARK = "## Queued for confirmation"
STAMP = stamp()

def usage_section(notes, cfg, flags):
    """`## Usage (generated)`: what was read, cited and applied, and what has gone dormant.

    Read from augment_wiki/usage.jsonl plus any pending file not merged yet, so the
    sweep sees a session that ran after the nightly compaction too. It is the flag
    rate's denominator, and the dormant sample is where the filter-bubble offer can
    reach back to older notes rather than only the recently compiled ones."""
    import datetime
    u = cfg.get("usage") or {}
    if u.get("enabled") is False:
        return ["", "## Usage (generated)", "", "Usage recording is off (`usage: enabled: false` in config.yaml)."]
    dormant_days = int(u.get("dormant_days", 180))
    lines = []
    p = os.path.join(ROOT, "augment_wiki/usage.jsonl")
    files = ([p] if os.path.exists(p) else []) + sorted(glob.glob(os.path.join(ROOT, "augment_wiki/usage.pending/*.jsonl")))
    for f in files:
        for l in open(f, encoding="utf-8"):
            try:
                lines.append(json.loads(l))
            except ValueError:
                pass
    today = datetime.date.today()
    week = (today - datetime.timedelta(days=7)).isoformat()
    horizon = (today - datetime.timedelta(days=dormant_days)).isoformat()
    recent = [d for d in lines if str(d.get("at", ""))[:10] >= week]
    def ids(kind, prefix):
        return {d["id"] for d in recent if d.get("kind") == kind and str(d.get("id", "")).startswith(prefix)}
    last = {}
    for d in lines:
        i, at = d.get("id"), str(d.get("at", ""))[:10]
        if i and at > last.get(i, ""):
            last[i] = at
    H = ["", "## Usage (generated)", ""]
    if not lines:
        H.append("Nothing recorded yet. Opens are recorded by the Read hook in Code and Cowork and by the connector; "
                 "citations by answer and discuss; applied cards by recall.")
        return H
    sessions = {d.get("session") for d in recent}
    H += [f"- Last 7 days: {len(sessions)} session(s); {len(ids('open', 'augment_wiki/'))} notes opened, "
          f"{len(ids('cite', 'augment_wiki/'))} cited; {len(ids('open', 'augment_memory/'))} cards opened, "
          f"{len(ids('apply', 'augment_memory/'))} applied; {flags} flagged. "
          f"Since {min(str(d.get('at', ''))[:10] for d in lines)}: {len(lines)} events.",]
    nid = [e["id"] for e in notes]
    never = [i for i in nid if i not in last]
    old = [i for i in nid if i in last and last[i] < horizon]
    cards = sorted(glob.glob(os.path.join(ROOT, "augment_memory/card/*.md")) + glob.glob(os.path.join(ROOT, "augment_memory/card/*/*.md")))
    cids = [os.path.relpath(c, ROOT).replace(os.sep, "/") for c in cards]
    cnever = [i for i in cids if i not in last]
    cold = [i for i in cids if i in last and last[i] < horizon]
    H.append(f"- Dormant (unused in {dormant_days} days, or never since recording began): "
             f"{len(never) + len(old)} of {len(nid)} wiki notes ({len(never)} never), "
             f"{len(cnever) + len(cold)} of {len(cids)} memory cards ({len(cnever)} never).")
    compiled = {e["id"]: str(e.get("compiled", "")) for e in notes}
    sample = sorted(old, key=lambda i: last[i]) + sorted(never, key=lambda i: compiled.get(i, ""))
    if sample:
        H.append("- Five to reach back to, least recently used first: "
                 + ", ".join(f"`{os.path.basename(i)[:-3]}` ({last.get(i, 'never')})" for i in sample[:5]) + ".")
    return H


def skills_section(cfg):
    """`## Skills (generated)`: each skill's memory against its references.

    A skill's MEMORY.md collects what runs learned; the sweep promotes settled
    lessons into `references/` with the person's approval and trims the file
    (reference/skills.md). A memory updated after the skill's last approved change
    is what this flags, so the promotion question reaches the sweep without anyone
    reading every skill folder. Every skill with a MEMORY.md is listed; a skill that
    moved to a plugin, or whose memory holds only PROMOTED lines, is listed unflagged."""
    from _gen_util import skills_root
    from package_skill import moved_to
    sr = skills_root(ROOT, cfg)
    base = os.path.join(ROOT, sr) if sr else ""
    H = ["", "## Skills (generated)", ""]
    if not base or not os.path.isdir(base):
        return H + ["No skills root declared."]
    rows = []
    for d in sorted(os.listdir(base)):
        sd = os.path.join(base, d)
        if d.startswith((".", "_")) or not os.path.isfile(os.path.join(sd, "SKILL.md")):
            continue
        mp, cp = os.path.join(sd, "MEMORY.md"), os.path.join(sd, "CHANGELOG.md")
        last = max(re.findall(r"\b(20\d\d-\d\d-\d\d)\b", open(cp, encoding="utf-8").read()) or [""]) if os.path.isfile(cp) else ""
        if not os.path.isfile(mp):
            continue
        text = open(mp, encoding="utf-8").read()
        m = re.search(r"(?m)^updated:\s*(\S+)", text)
        upd = m.group(1) if m else ""
        body = re.sub(r"\A---\n.*?\n---\n?", "", text, flags=re.S).strip()
        facts = len([l for l in body.splitlines() if l.strip()])
        # A moved skill's references live in a plugin, and a memory holding only
        # PROMOTED lines has nothing left to promote: neither raises the flag.
        lessons = [l for l in body.splitlines() if l.strip() and not l.lstrip().startswith("PROMOTED")]
        newer = upd > last and bool(lessons) and not moved_to(sd)
        rows.append(f"- `{d}`: MEMORY.md {facts} line(s), {len(body)} chars, updated {upd or '?'}; "
                    f"last approved change {last or 'none'}"
                    + ("; **lessons newer than the references: promote the settled ones (the sweep's memory lane)**" if newer else ""))
    return H + (rows or ["No skill keeps a MEMORY.md yet."])


def main():
    idx = [json.loads(l) for l in open(IDX, encoding="utf-8") if l.strip()]
    cfg = load_config(ROOT)
    scope = cfg.get("scope") or {"rules": []}
    harvest = cfg.get("harvest") or {}
    notes = [e for e in idx if str(e["id"]).startswith("augment_wiki/") and e.get("type") in ("concept", "entity", "tension", "theme")]
    # Source ids are repo-relative paths and end in `.md` (CONTRACT §9); excluding the
    # bookkeeping entries by name instead counted `config` and `restyle` as sources.
    srcs = [e for e in idx if str(e["id"]).endswith(".md") and not str(e["id"]).startswith("augment_wiki/")]
    typ = Counter(e.get("type") for e in notes)
    st = Counter(e.get("status") for e in notes)
    unlinked = [e for e in srcs if not e.get("produced")]

    # Harvest progress (generated): files processed of total per decision-harvest folder,
    # so the backlog is computed from the index and disk, never hand-written prose that drifts.
    # Compared in NFC: a file synced from macOS has an NFD name on disk, its id is NFC.
    processed_ids = {nfc(e["id"]) for e in srcs if e.get("status") == "processed"}
    hdirs = {}      # reldir -> label
    for p in harvest.get("paths", []):
        m = re.match(r"(.+?)\s*>=\s*(\d+)", p)     # a rule like "10_PROJECTS >=200 project logs"
        if m:
            base, thr = m.group(1).strip(), int(m.group(2))
            bd = os.path.join(ROOT, base)
            if os.path.isdir(bd):
                for name in sorted(os.listdir(bd)):
                    lead = re.match(r"(\d+)", name)
                    if os.path.isdir(os.path.join(bd, name)) and lead and int(lead.group(1)) >= thr:
                        hdirs[os.path.join(base, name)] = name
        elif os.path.isdir(os.path.join(ROOT, p)):  # a literal project folder
            hdirs[p] = os.path.basename(p)
    hrows, htot_done, htot_all = [], 0, 0
    for d, label in hdirs.items():
        files = [os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, d, "**/*.md"), recursive=True)]
        done = sum(1 for f in files if nfc(f) in processed_ids)
        htot_done += done
        htot_all += len(files)
        hrows.append((len(files) - done, done, len(files), label))
    hrows.sort(key=lambda r: (-r[0], r[3]))

    # Declared-folder backlog visibility (generated): an in-scope `#to-process`
    # folder can sit with files never touched by any pass and nothing here would
    # say so. detect_changes.py only compares hashes already in index.jsonl, and
    # the Harvest section above only walks harvest.paths, so neither one walks the
    # general #to-process scope against the filesystem. Found the hard way when two
    # newly-declared folders sat fully unindexed for six days, invisible to both
    # checks (CHANGELOG 2026-08-24).
    indexed_ids = {nfc(e["id"]) for e in srcs}
    # A path that is the likely new half of a pending rename is excluded here even
    # though it has no index entry, the same test the backlog list would otherwise
    # apply. Without this a rename's new path surfaces as ordinary #to-process work
    # before SWEEP confirms it, and processing it as fresh content would harvest
    # decisions already collected under the old path a second time (found 2026-09-22,
    # a 34-source project-folder reorganisation into year subfolders).
    pending_rename_targets = set()
    for e in idx:
        if is_source_entry(e) and resolve(ROOT, e["id"]) is None:
            known = {x["id"] for x in idx}
            exact = likely_rename(e["id"], e["hash"], ROOT, cfg, known)   # every candidate
            t = exact[0] if len(exact) == 1 else edited_rename(e["id"], ROOT, cfg, known)
            if t:
                pending_rename_targets.add(t)
    backlog_rows = []
    for r in scope.get("rules", []):
        # A threshold rule (`in_scope_from`) is out by itself but opens its numbered
        # projects, so it is walked too; scope_of below keeps only the files it admits.
        if not (r.get("in_scope") or r.get("in_scope_from") is not None) or r.get("default") != "#to-process":
            continue
        rp = str(r.get("path", ""))
        full = os.path.join(ROOT, rp)
        if not os.path.isdir(full):
            continue
        files = [os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(full, "**/*.md"), recursive=True)]
        # Only count a file this rule actually governs; a more specific nested
        # rule may claim it instead (scope_of's longest-path precedence, CONTRACT §9).
        files = [f for f in files if governing_rule(nfc(f), cfg) is r and scope_of(nfc(f), cfg) == "in"]
        missing = sorted(f for f in files if nfc(f) not in indexed_ids and nfc(f) not in pending_rename_targets)
        if missing:
            backlog_rows.append((rp, missing, len(files)))
    backlog_rows.sort(key=lambda r: -len(r[1]))

    # Oversized sources are split out of that backlog rather than left in it. A
    # folder default declares its files, so under the corrected phase 2 they are
    # PROCESS's to consolidate; but a 17,401-line manual cannot be read in one pass,
    # and the established answer is to process the person's own synthesis beside it
    # instead (the fire library, 2026-09-03: 401 and 128 lines carrying three
    # standards notes, against two 5,000-line manuals left unread). Listing them
    # separately is what stops the corrected rule from pointing an unattended cycle
    # at a document it cannot finish. The cut is far from anything real: every other
    # backlog file is under 800 lines and every oversized one is over 5,000.
    OVERSIZE_LINES = 1500

    def _lines(rel):
        try:
            with open(source_path(ROOT, rel), encoding="utf-8", errors="replace") as fh:
                return sum(1 for _ in fh)
        except OSError:
            return 0
    oversized = []
    trimmed = []
    for rp, missing, total in backlog_rows:
        big = [(f, _lines(f)) for f in missing]
        keep = [f for f, n in big if n <= OVERSIZE_LINES]
        oversized += [(f, n) for f, n in big if n > OVERSIZE_LINES]
        if keep:
            trimmed.append((rp, keep, total))
    backlog_rows = trimmed
    oversized.sort(key=lambda r: -r[1])

    # touches. A path under an `in_scope: false` rule has been ruled on and drops out
    # of the report, so an answered folder stops being re-asked; an ignored path was
    # never knowledge to begin with. Both used to read as undeclared, which is what
    # made a folder added today indistinguishable from one passed over for months.
    def undeclared(p):
        top = p.split("/")[0]
        if top.startswith(".") or top in ("augment_wiki", "augment_memory", "augment_plugin"):
            return False
        return scope_of(p, cfg) == "undecided"
    undecl = [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(ROOT, "**/*.md"), recursive=True)]
    undecl = [p for p in undecl if undeclared(p)]
    fold = Counter(display_path(p, cfg).split("/")[0] for p in undecl)
    pending = undecided_folders(ROOT, cfg)

    H = ["# VERIFY / DREAM queue", "",
         f"Written by DREAM, read at SWEEP. A current-state dashboard, not a log: everything above `{MARK}` is regenerated every run from `index.jsonl` and is never stale. The judgement items and the previous run's log below are curated.", "",
         f"Last regenerated: {STAMP}", "",
         "## Harvest (generated)", "",
         "Decision-harvest scope (`harvest.paths`): files processed of total per folder, most incomplete first. Read at the top of every sweep.", ""]
    if hrows:
        for rem, done, alln, label in hrows:
            H.append(f"- {done:>4}/{alln:<4}  `{label}`" + ("" if rem else "  (complete)"))
        H.append(f"- **{htot_done}/{htot_all} processed, {htot_all - htot_done} remaining** across {len(hrows)} harvest folders.")
    else:
        H.append("No harvest folders resolved from `harvest.paths`.")
    H += ["", "## Declared-folder backlog (generated)", "",
          "In-scope `#to-process` folders carrying `.md` files with no entry in `index.jsonl` at all, "
          "never touched by any pass. `detect_changes.py` and the Harvest section above cannot see this: "
          "both compare against files already indexed, so a folder declared but never actually processed "
          "is invisible to either. A file listed here has not been read by PROCESS or harvested. **This is a "
          "work queue, not a decision owed**: its folder's `default:` already declared it, so it is PROCESS's "
          "to consolidate, and it stays listed only until a pass reads it. A file that should not be swept in "
          "despite the default needs an explicit tag, which always wins over it (CONTRACT §9)."]
    if backlog_rows:
        H.append("")
        for rp, missing, total in backlog_rows:
            H.append(f"- {len(missing):>4}/{total:<4}  `{rp}`")
            for f in missing[:5]:
                H.append(f"    - `{f}`")
            if len(missing) > 5:
                H.append(f"    - (+{len(missing) - 5} more)")
    else:
        H.append("")
        H.append("None: every in-scope `#to-process` folder has at least started PROCESS on its files.")
    H += ["", "## Oversized, held back from that backlog (generated)", "",
          f"Declared sources over {OVERSIZE_LINES} lines, too large for one PROCESS pass. Held back rather "
          "than queued: the established treatment is to process the person's own condensed synthesis beside "
          "the document instead, which is what the fire library demonstrated on 2026-09-03. A file leaves "
          "this list by being synthesised, or by the person deciding it should be read whole."]
    if oversized:
        H.append("")
        for f, n in oversized:
            H.append(f"- {n:>6} lines  `{f}`")
    else:
        H.append("")
        H.append("None.")
    H += ["",
         "## State (generated)", "",
         f"- Wiki: {len(notes)} notes ({', '.join(f'{v} {k}' for k, v in sorted(typ.items()))}); status {', '.join(f'{v} {k}' for k, v in st.items())}.",
         f"- Sources indexed: {len(srcs)}. Processed-but-unlinked (`produced: []`): {len(unlinked)}.",
         "- Scope:"]
    for r in scope.get("rules", []):
        state = "IN " if r.get("in_scope") else f"OUT, IN from {r['in_scope_from']}" if r.get("in_scope_from") is not None else "OUT"
        H.append(f"    - {state} {r.get('default', ''):11} `{r['path']}`")
    H += ["", "## Health (generated)", "",
          f"- Flag rate (`#flagged` notes): {st.get('#flagged', 0)}. Zero means untested unless the wiki is being queried, not verified.",
          f"- Stale backlog: {st.get('#stale', 0)} ({100 * st.get('#stale', 0) / max(len(notes), 1):.0f}%).",
          f"- Processed-but-unlinked sources: {len(unlinked)} (findable via the `sources` view)."]
    H += usage_section(notes, cfg, st.get('#flagged', 0))
    H += skills_section(cfg)
    H += ["", "## Folders awaiting a decision (generated)", ""]
    if pending:
        H.append("Folders no scope rule has ruled on, at any depth (the highest one with no rule inside it). Each needs one answer at SWEEP step 1, "
                 "in scope with a default or `in_scope: false`; either way it leaves this list and "
                 "is not asked again, so what remains here is genuinely unanswered.")
        H.append("")
        for name, n in sorted(pending, key=lambda x: -x[1]):
            H.append(f"- {n:4}  `{name}`")
    else:
        H.append("None: every folder has been ruled on. A new one appears here at the next sweep.")
    H += ["", "## Undeclared census (generated)", "",
          f"Total undeclared `.md` (no rule touches them): {len(undecl)}. "
          f"Ruled-out and ignored paths are excluded.", ""]
    for k, v in fold.most_common(15):
        H.append(f"- {v:4}  `{k}`")

    # Applied unattended (generated). DREAM writes its own convergence, anchoring and
    # minting verdicts now (CONTRACT §12), and the trade that allows it is that every
    # one of them is read at the next sweep. That audit is generated here rather than
    # written into the queue by the cycle, for the same reason Harvest and Health are:
    # a section the run has to remember to write is a section that is eventually not
    # written, and this one going missing would leave autonomous writes with no reader
    # at all. Scoped to writes since the last recorded sweep, since that is what the
    # person has not yet seen.
    hist = os.path.join(ROOT, "augment_wiki/history.jsonl")
    applied, last_sweep = [], ""
    if os.path.exists(hist):
        recs = []
        for line in open(hist, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                recs.append(json.loads(line))
            except ValueError:
                continue
        # Position, not date (matches conformance.py's autonomy audit; fixed together
        # 2026-09-16). history.jsonl is append-only and strictly ordered, so "since the
        # last sweep" is "after the last sweep marker (`sweep_run`, or the older `verify_run`) in file order", not a date
        # comparison: a same-day DREAM run after a same-day SWEEP shares that marker's
        # YYYY-MM-DD, and a date-truncated comparison silently dropped it.
        last_sweep_idx = -1
        for i, r in enumerate(recs):
            if str(r.get("kind", "")) in ledger.SWEEP_KINDS:
                last_sweep_idx = i
                last_sweep = str(r.get("id", ""))
        for i, r in enumerate(recs):
            if not r.get("auto") or i <= last_sweep_idx:
                continue
            applied.append((str(r.get("run", "")),
                            os.path.splitext(os.path.basename(str(r.get("id", ""))))[0],
                            str(r.get("note", ""))))
    H += ["", "## Applied unattended (generated)", "",
          "Every write DREAM made on its own judgement since the last recorded sweep "
          "(CONTRACT §12), newest run last. This is the audit: read the lines, and lift "
          "anything wrong back out with `undo_run.py . <run-id>`, or `--only slugA::slugB` "
          "for a single write. A revert is recorded as an ordinary confirmed removal.", ""]
    if applied:
        for rid, slug, note in applied:
            H.append(f"- `{slug}`: {note}  [{rid}]")
    else:
        H.append("None since the last sweep." if last_sweep else
                 "None recorded. The cycle has written nothing unattended yet.")
    # Memory, read-only: gen_memory_index.py's own report, run with --check so the
    # index is left alone. DREAM's phase 7b acts on these lines, and the sweep's
    # memory lane decides them. Generated here, and not left to 7b's report alone,
    # because on 2026-09-28 and 2026-09-29 the nightly cycle skipped 7b and nothing
    # showed it: every cycle regenerates this header, so memory state now reaches
    # the sweep whether or not the phase ran.
    if os.path.isdir(os.path.join(ROOT, "augment_memory", "card")):
        import subprocess
        try:
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                             "gen_memory_index.py"), ROOT, "--check"],
                               capture_output=True, text=True, timeout=120)
            mem = [l for l in (r.stdout or "").splitlines() if l.strip()]
            if r.returncode not in (0, 1):
                mem.append(f"gen_memory_index.py exited {r.returncode}: "
                           f"{(r.stderr or '').strip().splitlines()[-1:] or ['no message']}")
        except Exception as e:
            mem = [f"gen_memory_index.py could not run: {e}"]
        H += ["", "## Memory (generated)", "",
              "The memory layer as `gen_memory_index.py --check` reports it. `LIKELY SAME` pairs "
              "are DREAM's to merge in phase 7b; `DECAY`, `OFFER` and a `DEFECT` it could not fix "
              "are the sweep's memory lane. Findings still listed after a night mean phase 7b did not "
              "act on them.", ""]
        H += [f"- {l.strip()}" for l in mem] or ["- no report"]
    H += ["", ""]

    # Match the marker only as a heading at line start, never its mention inside
    # the generated intro text, or re-running would duplicate the header.
    tail = ""
    if os.path.exists(QUEUE):
        s = open(QUEUE, encoding="utf-8").read()
        m = re.search(r"(?m)^" + re.escape(MARK) + r"\s*$", s)
        if m:
            tail = s[m.start():]
    if not tail:
        tail = MARK + "\n\n(none)\n"
    Q = load_queue()
    tail = Q.drop_archived(tail, ROOT)
    tail = Q.trim_run_log(tail, ROOT)
    tail, merged = Q.merge_observations(tail, ROOT)
    open(QUEUE, "w", encoding="utf-8").write("\n".join(H) + tail)
    for f in merged:       # only once the merged tail is on disk, so an interrupted run loses nothing
        os.remove(f)
    backlog_total = sum(len(missing) for _, missing, _ in backlog_rows)
    print(f"verify-queue header regenerated: {len(notes)} notes, {len(unlinked)} unlinked, "
          f"{len(undecl)} undeclared, {len(pending)} folders awaiting a decision, "
          f"{backlog_total} unindexed in declared folders")

if __name__ == "__main__":
    main()
