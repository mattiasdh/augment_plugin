"""Shared helpers for the augment generators. Run, never read (CONTRACT §9)."""
import datetime, os, re, sys
try:
    import yaml
except ImportError:
    sys.exit(f"PyYAML missing for {sys.executable}: run '{sys.executable} -m pip install --user pyyaml'")

FM = re.compile(r"\A---\n(.*?)\n---\n?", re.S)


def load_queue():
    """`scripts/sweep_queue.py` loaded by its path, under the module name `augment_queue`.

    The generators load it this way, rather than with `import sweep_queue`, so the
    module is the same object wherever they run from and no import-path order matters."""
    import importlib.util
    mod = sys.modules.get("augment_queue")
    if mod is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sweep_queue.py")
        spec = importlib.util.spec_from_file_location("augment_queue", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["augment_queue"] = mod
        spec.loader.exec_module(mod)
    return mod


def load_config(root):
    """The vault's hand-written settings, `augment_wiki/config.yaml` (CONTRACT §9).

    House language, source contexts, scope rules and the harvest declaration: the
    things the person declares and the system obeys, as against the index, which is
    machine state projected from the ledger. Keeping them in the index meant the one
    file nobody may hand-edit was also the only place to change what the system may
    read, and it meant a scope rule set was a single three-thousand-character line
    that git could only diff whole.

    Missing or empty reads as `{}`, and every caller defaults from there, so a vault
    that has declared nothing yet fails closed rather than erroring: no scope rule
    means no folder is in scope, which is what CONTRACT §9 already requires of a
    folder with no rule.
    """
    p = os.path.join(root, "augment_wiki/config.yaml")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


DEFAULT_SLICE = 7     # `convergence.slice`: how many candidates the night's convergence pass draws
DEFAULT_FULL_DAY = "sun"   # `night.full_day`: the weekday the night runs every phase


def slice_size(config):
    """The convergence slice: `convergence.slice` from config.yaml (a positive integer), else 7."""
    try:
        n = int(((config or {}).get("convergence") or {}).get("slice", DEFAULT_SLICE))
    except (TypeError, ValueError):
        return DEFAULT_SLICE
    return n if n > 0 else DEFAULT_SLICE


def display_path(path, config):
    """A source path with the vault's source root stripped, for display.

    Sources live under one folder (`notes/` by default) so the wiki, the plugin and
    the person's own tree sit side by side. That prefix is on every source id, which
    makes it noise in any grouping or heading, and worse than noise in a heading:
    `sources.md` headings double as link anchors that notes point at with
    `further_sources:`, so a prefix appearing in one renames every context at once
    and breaks every pointer. Stripping it here keeps the anchors as they were.

    A vault that declares no `source_root`, or whose sources sit at the vault root,
    gets the path back unchanged.
    """
    root = str(config.get("source_root") or "").strip("/")
    if root and (path == root or path.startswith(root + "/")):
        return path[len(root) + 1:]
    return path


def scope_of(path, config):
    """Where a path stands against the scope rules: one of `ignore`, `in`, `out`,
    `undecided` (CONTRACT §9).

    Three states, not two, and the third is the point. CONTRACT §5 argues at length
    that for a *source* the absence of a decision is not a decision, since sweeping
    in unconsidered material and recording "not yet asked" as "deliberately
    excluded" are both wrong. The same holds a level up: a folder nobody has ruled
    on has to stay distinguishable from one ruled out, or a folder added today reads
    exactly like one passed over for months and never gets asked about.

    Precedence is longest path first, so a subfolder may include or exclude against
    its parent. `ignore` wins outright: those are not knowledge at all.
    """
    sc = (config or {}).get("scope") or {}
    for ig in sc.get("ignore", []):
        if path == ig or path.startswith(ig.rstrip("/") + "/"):
            return "ignore"
    best = governing_rule(path, config)
    if best is None:
        return "undecided"
    return "in" if rule_admits(best, path) else "out"


def governing_rule(path, config):
    """The scope rule that decides `path`: the longest rule path containing it, or None."""
    best = None
    for r in ((config or {}).get("scope") or {}).get("rules", []):
        d = str(r.get("path", ""))
        if (path == d or path.startswith(d + "/")) and (
                best is None or len(d) > len(str(best.get("path", "")))):
            best = r
    return best


PROJECT_NUMBER = re.compile(r"^(\d{3})(?!\d)")


def rule_admits(rule, path):
    """Whether `rule`, the one governing `path`, puts it in scope.

    A rule may carry `in_scope_from: N` beside `in_scope: false`: the entry directly
    under the rule's folder (a project folder or file) is in scope when its name
    starts with a 3-digit project number of N or more. Written that way round, a
    reader that predates the key reads the whole folder as out, so the threshold
    fails closed. A dated name such as `230309_…` carries no project number."""
    frm = rule.get("in_scope_from")
    d = str(rule.get("path", ""))
    if frm is not None and path.startswith(d + "/"):
        m = PROJECT_NUMBER.match(path[len(d) + 1:].split("/")[0])
        try:
            if m and int(m.group(1)) >= int(frm):
                return True
        except (TypeError, ValueError):
            pass
    return bool(rule.get("in_scope"))


def source_path(root, sid):
    """The file a source id names. Every script resolving a source id goes through here.

    A source id is the vault-relative path of a note in the person's tree
    (`notes/12 tender/12.04 selection-criteria.md`), so today this is a plain join.
    It is kept in one place because sources may later live outside the vault, a
    project server or a synced drive mounted read-only under a named root; then this
    function is the one thing that learns the root, and no script has to. Wiki notes,
    memory cards and whole-vault globs are not source ids and do not come through
    here.
    """
    return os.path.join(root, sid)


def skills_root(root, config=None):
    """The skills root `config.yaml` declares (`skills: root:`), vault-relative, or "".

    A skill's folder there holds its thin SKILL.md and the reference files it reads
    on every use (reference/skills.md). The root is ruled out of scope like any
    method folder, so nothing in it is compiled; the declaration is what lets the
    connector read it anyway and the checks find it, without a hardcoded path.
    """
    config = load_config(root) if config is None else config
    r = str(((config or {}).get("skills") or {}).get("root") or "").strip().strip("/")
    return "" if not r or any(x in ("..", ".") for x in r.split("/")) else r


def undecided_folders(root, config):
    """Folders no scope rule has ruled on, as (path, .md count), at any depth.

    The decision list SWEEP works: the highest folder that is undecided and has no
    rule anywhere inside it, so engaging with one subfolder takes the whole tree off
    the list. That is what makes the list drain to empty and stay there, and it is
    why a genuinely new folder stands out at the next sweep without the system
    keeping a separate register of what it has already seen. It descends into
    folders a rule reaches inside (the source root, a project folder with ruled
    subfolders), since that is where new folders appear; until 2026-10-21 it looked
    at the vault root only, where the source root is always engaged, so a new
    project folder showed as nothing but one more file in the census.
    """
    sc = (config or {}).get("scope") or {}
    touched = [str(r.get("path", "")) for r in sc.get("rules", [])]
    out = []

    def visit(rel):
        full = os.path.join(root, rel) if rel else root
        for name in sorted(os.listdir(full)):
            sub = f"{rel}/{name}" if rel else name
            if not os.path.isdir(os.path.join(full, name)) or name.startswith("."):
                continue
            if not rel and name in ("augment_wiki", "augment_memory", "augment_sessions"):
                continue
            state = scope_of(sub, config)
            inside = any(t.startswith(sub + "/") for t in touched)
            if state == "undecided" and not inside:
                n = sum(len([f for f in fs if f.endswith(".md")]) for _, _, fs in os.walk(os.path.join(root, sub)))
                if n:
                    out.append((sub, n))
            elif state == "undecided" or (state in ("in", "out") and inside):
                visit(sub)                # partly ruled: a new folder may sit inside
    visit("")
    return out


def stamp():
    """The current *local* time as `YYYY-MM-DD HH:MM`, the form `updated:` carries (CONTRACT §4).

    A note can be written several times in one day, and a date alone cannot order
    those writes. Local rather than UTC because the person reads these stamps against
    their own day, and because a source written by hand in Obsidian is stamped in local
    time by whatever tooling writes it: one clock for both layers beats a wiki two hours
    out of step with the sources beside it. The offset is not recorded, so a stamp is only meaningful
    in the timezone it was written in; the vault has one author in one place, and the
    checks that read it compare dates, so nothing depends on the finer reading.

    One clock reader lives here so every generator stamps the same way and no script
    re-derives the format; version stamps (CHANGELOG headings, the skill router) stay
    a plain ISO date and use `datetime.date.today()`.
    """
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def split_note(text):
    """Split a wiki note into (frontmatter dict, body text).

    Wiki-note metadata (`type`, `kind`, `keywords`, `status`) lives in YAML
    frontmatter (CONTRACT §4). One parser lives here rather than a regex per
    script, because seven hand-rolled readers is how the three link contexts got
    conflated once already: a single reader means a shape change is made once.
    A note with no frontmatter, or unparseable YAML, yields an empty dict rather
    than raising, so one malformed file cannot abort a whole generator run.
    """
    m = FM.match(text or "")
    if not m:
        return {}, text or ""
    try:
        fm = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        fm = {}
    return (fm if isinstance(fm, dict) else {}), text[m.end():]


def read_note(path):
    """split_note for a file. Missing file yields ({}, "")."""
    try:
        return split_note(open(path, encoding="utf-8").read())
    except (FileNotFoundError, IsADirectoryError):
        return {}, ""


def links_in(value):
    """The wikilink targets in a frontmatter value, which may be a string or a list.

    `keywords`, `sources`, `type` and `kind` hold quoted wikilinks (`"[[slug]]"`),
    quoted because a bare `[[x]]` is ambiguous YAML. Targets are returned bare,
    so callers compare slugs without re-parsing brackets.

    Deliberately not stripped. A target is literal: six source filenames in this
    vault end in a space (conformance advises renaming them), and trimming here
    would make a link to one resolve against a file that does not exist, reported
    as a dangling link that the note does not actually carry. Whitespace at the
    edge of a slug is a filename problem to be fixed in the filename.
    """
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    out = []
    for it in items:
        out += re.findall(r"\[\[([^\]|]+)", str(it))
    return out


FM_ORDER = ["type", "kind", "status", "generated", "sources", "further_sources", "keywords", "aliases"]


def fm_block(**fields):
    """Render a wiki-note frontmatter block in canonical key order (CONTRACT §4).

    Order is identity, lifecycle, provenance, navigation: `type`, `kind`, `status`,
    `generated`, `sources`, `further_sources`, `keywords`. `generated` is a nested
    block carrying `by` (the producer that wrote the file, `<producer>/<version>`)
    and `at` (the timestamp that was `updated:` before the OKF alignment).

    Pass `generated_by=` and `generated_at=` as flat keyword arguments; the nesting
    is rendered here so no caller builds YAML by hand. Values are otherwise emitted
    verbatim (already-quoted wikilinks, `#status` strings), keeping generator output
    byte-stable for `write_if_changed`. A key with a None value is omitted, the way
    `kind` is absent on a tension or hub note and `sources` on a theme: an empty
    value is not a value.
    """
    lines = ["---"]
    for k in FM_ORDER:
        if k == "generated":
            by, at = fields.get("generated_by"), fields.get("generated_at")
            if by is None and at is None:
                continue
            lines.append("generated:")
            if by is not None:
                lines.append(f"  by: {by}")
            if at is not None:
                lines.append(f"  at: {at}")
            continue
        v = fields.get(k)
        if v is None:
            continue
        if isinstance(v, list):
            v = "[" + ", ".join(f'"{i}"' for i in v) + "]"
        lines.append(f"{k}: {v}")
    lines.append("---")
    return lines


def write_if_changed(path, text):
    """Write `text` to `path` only if it differs from the existing file once the
    `generated.at` stamp line is normalised out. Returns True if written, False if skipped.

    This keeps the generators idempotent: a run that would change nothing but the
    stamp leaves the file, and its existing stamp, untouched. Without it every hub,
    view and theme body would be rewritten every cycle even when byte-identical,
    which churns the diff and makes the stamp mean "last regenerated" rather than
    "content last changed". With it, it marks the moment the content actually moved.

    The stamp moved from a flat `updated:` line into `generated.at` with the OKF
    alignment, so the normaliser follows it: it matches the indented `at:` line
    inside the `generated` block, anchored to the frontmatter by `count=1` so a
    body line reading `at:` cannot be caught instead.
    """
    def strip_date(t):
        return re.sub(r"(?m)^  at: .*$", "", t, count=1)

    if os.path.exists(path):
        old = open(path, encoding="utf-8").read()
        if strip_date(old) == strip_date(text):
            return False
    open(path, "w", encoding="utf-8").write(text)
    return True


def context_of(p, rules, cfg):
    """Stable, anchor-safe context name (no parentheses): note headings double as
    link anchors, so project/concept notes back-link to their section with
    `further_sources: "[[sources#<context>]]"`, and a context name that moved would
    break every one of those pointers.

    Grouping comes from `config.yaml`'s optional `source_contexts`, so
    the view is not wired to one vault's folder names. Each rule is
    `{"path": ..., "group_by": "child", "prefix": true|false}`: `child` groups by
    the folder one level inside `path` (a file sitting directly in `path` becomes
    its "loose files" or "root" group), and `prefix` renders the parent alongside
    the child. With no rule matching, the context is the top-level folder, which
    is the whole behaviour for a vault that declares nothing."""
    p = display_path(p, cfg)
    rules = [dict(r, path=display_path(r.get("path", ""), cfg)) for r in rules]
    best = None
    for r in rules:
        d = r.get("path", "")
        if (p == d or p.startswith(d + "/")) and (best is None or len(d) > len(best.get("path", ""))):
            best = r
    if best is None or best.get("group_by") != "child":
        return p.split("/")[0]
    d, pre = best["path"], best.get("prefix", False)
    rest = p[len(d) + 1:].split("/")
    if len(rest) > 1:
        return f"{d} / {rest[0]}" if pre else rest[0]
    return f"{d} / root" if pre else f"{d} loose files"
