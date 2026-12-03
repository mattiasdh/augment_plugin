#!/usr/bin/env python3
"""Detect changed inputs for DREAM phase 1 (CONTRACT §9).

Compares every indexed source's current content hash against the stored one and
reports drift, plus indexed sources whose file has gone missing. Mechanical and
pinned: run this, never re-derive the comparison by hand each cycle. A hand pass
miscounts (a prior run logged 376 sources checked when the index held 454), and
a reimplemented hash silently disagrees on line-ending or trailing-newline
handling and raises false staleness, the exact CONTRACT §9 trap; this reuses
`hash_source.content_hash`, the one canonical implementation.

Metadata edits do not drift: the canonical hash excludes the frontmatter
whole, so retagging a source or writing its backlinks is not a change.

A missing source is matched against the files under its own scope path that the
index does not hold as a live source. A file carrying its recorded hash is a rename
candidate (same-basename matches first; only when none keeps the basename, any file
with the hash, for a move that also renamed, found 2026-09-25). With no hash match, a
file keeping at least 80% of the old file's lines (the old text read from git) is an
edited-rename candidate. One candidate is a `RENAME`; several, or none, is `MISSING`
with the candidate count. Whether git itself records the move (the commit that
deleted the old path pairs it with the new one, or the working tree does) is reported
too, since an edited rename is recorded unattended only with that evidence.
When the scope path holds no candidate at all, the search goes vault-wide (every .md outside
`augment_wiki/`, `augment_memory/`, `augment_plugin/` and dot-folders, ignored folders
included) for unindexed files carrying the exact hash: a move across scope folders. Its
finding carries `"cross": true` and `in_scope`, whether config declares the new path in
scope. Recording is `record_rename.py`'s job; this script only reports.

A source the person removed is recorded `status: deleted`, one they renamed leaves its
old path `status: renamed` beside the new entry (CONTRACT §5). Neither is reported
missing again. A recorded path that exists on disk again is reported `REAPPEARED`
(`record_rename.py --restore PATH` re-activates it). On a shallow clone, or outside a
git repository, the old text of a missing source may be unreadable; such a source is
marked unchecked (`"checked": false`) and a `NOTICE` says the edited-rename check is
unavailable, so a caller never mistakes it for a deletion.

Paths are compared after Unicode NFC normalisation (macOS stores names in NFD), and
every id printed is NFC.

Output, text (default), one line per finding, old path first, `=>` pointing to the new:

    DRIFT  <id>  <old hash> => <new hash>
    RENAME  <old> => <new>
    RENAME (edited)  <old> => <new>
    RENAME (moved out of its scope path)  <old> => <new>
    MISSING  <id>  candidates=<n>
    REAPPEARED  <id>
    NOTICE  <text>

then a summary line beginning `changed-inputs:`. With `--json`, one JSON object per line
and no summary:

    {"type": "drift", "id", "old", "new", "produced"}            (old/new are hashes)
    {"type": "rename", "old", "new", "edited", "git", "candidates", "cross", "in_scope"}
    {"type": "missing", "old", "new": null, "edited", "git": false, "candidates", "checked",
     "cross"}
    {"type": "reappeared", "old", "new": null, "edited": false, "git": false,
     "candidates": [], "status"}
    {"type": "notice", "text"}

`edited` on a missing object says its candidates are edited-rename candidates. Exit is
always 0, because drift is the normal signal that drives rebuilds, not an error to gate
on (conformance is the gate).

    python3 detect_changes.py <vault> [--json]

Also importable: `scan(vault)` returns the finding objects and the summary counts;
`likely_rename` (every exact candidate), `vault_candidates` (the vault-wide exact search),
`edited_candidates`, `edited_rename` (the one
edited candidate or None), `git_moved`, `resolve`, `on_disk`, `git_deletion`, `nfc`,
`is_source_entry`, `scope_root`.
"""
import _cli
import glob, json, os, subprocess, sys, unicodedata
try:
    import yaml
except ImportError:
    sys.exit(f"PyYAML missing for {sys.executable}: run '{sys.executable} -m pip install --user pyyaml'")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hash_source import content_hash, content_hash_bytes
from _gen_util import source_path, scope_of, skills_root

RETIRED = ("deleted", "renamed")
EMPTY_HASH = content_hash_bytes(b"")     # the hash of any file whose body is empty after frontmatter
EDITED_OVERLAP = 0.8


def nfc(s):
    """`s` in Unicode NFC, the form every id is compared and written in."""
    return unicodedata.normalize("NFC", s)


def rel_id(path, root):
    """The vault-relative, slash-separated, NFC id of a file on disk."""
    return nfc(os.path.relpath(path, root).replace(os.sep, "/"))


def resolve(root, rel):
    """The file on disk an id names, or None. An NFC id finds an NFD name too.

    The plain join is tried first; only when it is absent is each path component
    matched against its directory's names after NFC normalisation, which is what a
    file synced from macOS (NFD names) needs on a filesystem that does not fold the two.
    """
    p = source_path(root, rel)
    if os.path.exists(p):
        return p
    cur = root
    for part in rel.split("/"):
        nxt = os.path.join(cur, part)
        if not os.path.exists(nxt):
            try:
                names = os.listdir(cur)
            except OSError:
                return None
            hit = sorted(n for n in names if nfc(n) == nfc(part))
            if not hit:
                return None
            nxt = os.path.join(cur, hit[0])
        cur = nxt
    return cur


def is_source_entry(e):
    """A live source ledger entry: carries a content hash, is not a wiki note, is not
    the scope record, and is not a path the person has retired by deleting or
    renaming it (§5)."""
    i = str(e.get("id", ""))
    return (bool(e.get("hash")) and not i.startswith("augment_wiki/")
            and e.get("status") not in RETIRED)


def scope_root(path, config):
    """The longest scope-rule path governing `path`, or its top-level folder if
    no rule matches more specifically. The search root for a likely-rename glob:
    narrow enough that an unrelated project's same-named file never collides,
    the same longest-prefix precedence `_gen_util.scope_of` uses for in/out."""
    sc = (config or {}).get("scope") or {}
    path = nfc(path)
    best = None
    for r in sc.get("rules", []):
        d = nfc(str(r.get("path", "")))
        if (path == d or path.startswith(d + "/")) and (
                best is None or len(d) > len(best)):
            best = d
    return best or path.split("/")[0]


_FILES, _HASHES = {}, {}
_CACHE = [False]       # on only inside scan(), so a direct call never sees an earlier tree


def _md_files(search):
    """Every .md file under a directory, cached for the length of one scan()."""
    if not _CACHE[0] or search not in _FILES:
        _FILES[search] = sorted(p for p in glob.glob(os.path.join(search, "**", "*.md"), recursive=True)
                                if os.path.isfile(p))
    return _FILES[search]


def _hash(p):
    if not _CACHE[0] or p not in _HASHES:
        _HASHES[p] = content_hash(p)
    return _HASHES[p]


def _search_root(missing_id, root, config):
    rel = scope_root(missing_id, config)
    return resolve(root, rel) or os.path.join(root, rel)


def likely_rename(missing_id, missing_hash, root, config, indexed=None):
    """Every current file carrying `missing_id`'s recorded hash under its scope path,
    as sorted NFC ids; [] when there is none. One element is an exact rename, more
    than one is ambiguous, and the caller decides what that means.

    Files that keep the basename are preferred: when any of them carries the hash,
    only they are returned. Otherwise a move that also renamed the file
    (`26-06 X.md` to `C26-06 X/C26-06 X.md`) is found by its content hash alone.
    Ids in `indexed` (the index's live sources) are never candidates, since an indexed
    file with the same body is a duplicate of another source rather than this one's
    new home. An empty-body source (frontmatter only) has no candidate: its hash is shared
    by every such file, so it is no evidence of a rename."""
    if missing_hash == EMPTY_HASH:
        return []
    known = {nfc(i) for i in (indexed or ())}
    base = nfc(os.path.basename(missing_id))
    matches = []
    for p in _md_files(_search_root(missing_id, root, config)):
        rel = rel_id(p, root)
        if rel in known or rel == nfc(missing_id):
            continue
        if _hash(p) == missing_hash:
            matches.append(rel)
    same = [m for m in matches if m.rsplit("/", 1)[-1] == base]
    return sorted(same or matches)


STRUCTURAL = ("augment_wiki", "augment_memory", "augment_plugin")


def vault_candidates(missing_id, missing_hash, root, indexed=None, config=None):
    """Every unindexed file anywhere in the vault carrying `missing_id`'s recorded hash, as
    sorted NFC ids: the search for a move across scope folders, run when the scope path holds
    no candidate. The wiki, the memory, the plugin and dot-folders are never sources and are
    skipped, and so is the skills root `config.yaml` declares (never a source; nothing extra
    is skipped when none is declared); folders the config ignores or rules out are searched,
    since a file moved there is not a deletion. An empty-body hash never matches."""
    if missing_hash == EMPTY_HASH:
        return []
    known = {nfc(i) for i in (indexed or ())}
    skip = STRUCTURAL + ((skills_root(root, config),) if skills_root(root, config) else ())
    out = []
    for p in _md_files(root):
        rel = rel_id(p, root)
        if any(rel == d or rel.startswith(d + "/") for d in skip) or rel in known or rel == nfc(missing_id):
            continue
        if _hash(p) == missing_hash:
            out.append(rel)
    return sorted(out)


def _git(root, *args):
    """(returncode, stdout) of a git command in the vault; (1, "") when git cannot run."""
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=60)
        return out.returncode, out.stdout
    except Exception:
        return 1, ""


def on_disk(root, rel):
    """The vault-relative name `rel` has on disk (an NFD name where the file was synced from
    macOS), for a shell or git command to use; `rel` itself when no file answers to it."""
    p = resolve(root, rel)
    return os.path.relpath(p, root).replace(os.sep, "/") if p else rel


def git_deletion(root, rel):
    """(short hash of the commit that deleted `rel` or None, the name git stores it under).

    git compares path bytes, so an NFC id finds no history for a file committed under its NFD
    name; both forms are tried. None means no commit deleted it: HEAD still holds it (an
    uncommitted deletion), under the stored name returned."""
    forms = list(dict.fromkeys([rel, unicodedata.normalize("NFD", rel)]))
    for f in forms:
        code, out = _git(root, "log", "--diff-filter=D", "-1", "--format=%h", "--", f)
        if code == 0 and out.strip():
            return out.strip(), f
    for f in forms:
        if _git(root, "cat-file", "-e", f"HEAD:{f}")[0] == 0:
            return None, f
    return None, rel


def git_state(root):
    """"full", "shallow", or "none" (not a git repository, or no git)."""
    code, out = _git(root, "rev-parse", "--git-dir")
    if code != 0 or not out.strip():
        return "none"
    gd = out.strip()
    if not os.path.isabs(gd):
        gd = os.path.join(root, gd)
    return "shallow" if os.path.exists(os.path.join(gd, "shallow")) else "full"


def _last_text(missing_id, root):
    """The missing source's last committed text, or None. The file is gone from the
    working tree, so git is the only place its lines survive."""
    code, sha = _git(root, "log", "-1", "--format=%H", "--", missing_id)
    sha = sha.strip()
    if code != 0 or not sha:
        return None
    for rev in (f"{sha}:{missing_id}", f"{sha}^:{missing_id}"):
        code, text = _git(root, "show", rev)
        if code == 0:
            return text
    return None


def _lines(text):
    return {ln.strip() for ln in text.splitlines() if ln.strip() and ln.strip() != "---"}


def edited_candidates(missing_id, root, config, indexed=None):
    """(candidates, checked): every file under the scope path, not a live indexed source,
    that keeps at least 80% of the missing source's lines, as sorted NFC ids.

    `checked` is False when the old text is not in git (a shallow clone, a vault outside
    git, a file never committed), so no answer was possible. Overlap is measured against
    the old file's lines, so lines added in the new version do not count against it;
    frontmatter lines are included on both sides, which only makes a metadata-only edit
    look more alike. A source under five distinct lines has no candidate."""
    old = _last_text(missing_id, root)
    if old is None:
        return [], False
    a = _lines(old)
    if len(a) < 5:
        return [], True
    known = {nfc(i) for i in (indexed or ())}
    hits = []
    for p in _md_files(_search_root(missing_id, root, config)):
        rel = rel_id(p, root)
        if rel in known or rel == nfc(missing_id):
            continue
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                b = _lines(f.read())
        except OSError:
            continue
        if len(a & b) / len(a) >= EDITED_OVERLAP:
            hits.append(rel)
    return sorted(hits), True


def edited_rename(missing_id, root, config, indexed=None):
    """The single edited-rename candidate (see `edited_candidates`), or None where there
    is none, more than one, or the old text is not in git."""
    hits, _ = edited_candidates(missing_id, root, config, indexed)
    return hits[0] if len(hits) == 1 else None


def _name_status(out):
    """(status, paths) records from `git diff --name-status -z` output."""
    toks = out.split("\0")
    i = 0
    while i < len(toks) and toks[i]:
        st = toks[i]
        n = 2 if st[:1] in ("R", "C") else 1
        yield st, [nfc(t) for t in toks[i + 1:i + 1 + n]]
        i += 1 + n


def git_moved(root, old, new):
    """True when git itself records `old` -> `new` as a rename.

    Looked for in the commit that deleted `old` (diffed against its first parent with
    rename detection), or, when no commit deleted it yet, in the working tree against
    HEAD (a `git mv` not yet committed). False on a shallow clone whose history lacks
    that commit's parent, and outside git."""
    code, sha = _git(root, "log", "--diff-filter=D", "-1", "--format=%H", "--", old)
    sha = sha.strip()
    if code == 0 and sha:
        code, out = _git(root, "diff", "-M", "--name-status", "-z", f"{sha}^", sha)
    else:
        code, out = _git(root, "diff", "-M", "--name-status", "-z", "HEAD")
    if code != 0:
        return False
    want = [nfc(old), nfc(new)]
    return any(st.startswith("R") and paths == want for st, paths in _name_status(out))


def _read_index(root):
    path = os.path.join(root, "augment_wiki/index.jsonl")
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def scan(root):
    """(findings, counts): every finding as a JSON-ready dict, in output order, and the
    numbers the summary line reports."""
    _FILES.clear()
    _HASHES.clear()
    _CACHE[0] = True
    try:
        return _scan(root)
    finally:
        _CACHE[0] = False
        _FILES.clear()
        _HASHES.clear()


def _scan(root):
    idx = _read_index(root)
    src_entries = [e for e in idx if is_source_entry(e)]
    retired = [e for e in idx if e.get("status") in RETIRED and not str(e.get("id", "")).startswith("augment_wiki/")]
    cfg_path = os.path.join(root, "augment_wiki/config.yaml")
    config = {}
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}
    live = {nfc(str(e.get("id", ""))) for e in idx if e.get("status") not in RETIRED}
    state = git_state(root)

    drift, renames, missing, unchecked = [], [], [], []
    for e in src_entries:
        p = resolve(root, e["id"])
        if p is None:
            missing.append(e)
            continue
        cur = content_hash(p)
        if cur != e["hash"]:
            drift.append({"type": "drift", "id": nfc(e["id"]), "old": e["hash"], "new": cur,
                          "produced": e.get("produced", [])})
    targets = set()
    for e in missing:
        old = nfc(e["id"])
        cands = likely_rename(old, e["hash"], root, config, live)
        edited, checked, cross = False, True, False
        if not cands:
            cands, have_text = edited_candidates(old, root, config, live)
            edited = bool(cands)
            checked = have_text or state == "full"
        if not cands:
            cands = vault_candidates(old, e["hash"], root, live, config)
            cross = bool(cands)
        targets.update(cands)
        if len(cands) == 1:
            renames.append({"type": "rename", "old": old, "new": cands[0], "edited": edited,
                            "git": git_moved(root, old, cands[0]), "candidates": cands,
                            "cross": cross, "in_scope": scope_of(cands[0], config) == "in"})
        else:
            renames.append({"type": "missing", "old": old, "new": None, "edited": edited,
                            "git": False, "candidates": cands, "checked": checked or cross,
                            "cross": cross})
            if not (checked or cross):
                unchecked.append(old)
    reappeared = []
    for e in retired:
        rid = nfc(str(e["id"]))
        if rid not in targets and rid not in live and resolve(root, rid):
            reappeared.append({"type": "reappeared", "old": rid, "new": None, "edited": False,
                               "git": False, "candidates": [], "status": e["status"]})
    notices = []
    if unchecked:
        why = ("this is a shallow clone, so git lacks their old text" if state == "shallow"
               else "the vault is not a git repository" if state == "none"
               else "git does not hold their old text")
        notices.append({"type": "notice", "text": (
            f"the edited-rename check is unavailable for {len(unchecked)} missing source(s): {why}; "
            "they are left unchecked, not deletions"
            + (" (run `git fetch --unshallow` and detect again)" if state == "shallow" else "")
            + ": " + "; ".join(unchecked))})
    counts = {"drift": len(drift), "missing": len(missing), "checked": len(src_entries),
              "renames": sum(1 for r in renames if r["type"] == "rename"),
              "reappeared": len(reappeared), "retired": len(retired)}
    return drift + renames + reappeared + notices, counts


def text_lines(f):
    """The text-layout lines for one finding object."""
    t = f["type"]
    if t == "drift":
        return [f"DRIFT  {f['id']}  {f['old']} => {f['new']}"]
    if t == "rename":
        if f.get("cross"):
            lines = [f"RENAME (moved out of its scope path)  {f['old']} => {f['new']}"]
            if not (f["git"] and f["in_scope"]):
                lines.append(f"NOTICE  {'no git evidence for' if not f['git'] else 'out of scope:'} the move "
                             f"{f['old']} => {f['new']}: listed for the sweep, not recorded")
            return lines
        if not f["edited"]:
            return [f"RENAME  {f['old']} => {f['new']}"]
        lines = [f"RENAME (edited)  {f['old']} => {f['new']}"]
        if not f["git"]:
            lines.append(f"NOTICE  no git evidence for the edited rename {f['old']} => {f['new']}: "
                         "listed for the sweep, not recorded")
        return lines
    if t == "missing":
        return [f"MISSING  {f['old']}  candidates={len(f['candidates'])}"
                + ("  (outside its scope path)" if f.get("cross") else "")]
    if t == "reappeared":
        return [f"REAPPEARED  {f['old']}"]
    return [f"NOTICE  {f['text']}"]


def main():
    _cli.help_guard()
    args = sys.argv[1:]
    as_json = "--json" in args
    rest = [a for a in args if a != "--json"]
    if rest and rest[0].startswith("-"):
        print(f"{sys.argv[0]}: unknown option {rest[0]!r}; the first argument is the "
              "vault path. Try --help.", file=sys.stderr)
        sys.exit(2)
    root = rest[0] if rest else "."
    findings, c = scan(root)
    for f in findings:
        if as_json:
            print(json.dumps(f, ensure_ascii=False))
        else:
            for line in text_lines(f):
                print(line)
    if not as_json:
        print(f"changed-inputs: {c['drift']} drift, {c['missing']} missing "
              f"({c['renames']} likely renames), {c['checked']} sources checked"
              + (f", {c['reappeared']} reappeared" if c["reappeared"] else "")
              + (f", {c['retired']} retired paths (deleted or renamed, not checked)" if c["retired"] else ""))


if __name__ == "__main__":
    main()
