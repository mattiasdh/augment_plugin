#!/usr/bin/env python3
"""Hashes of the promoted substance, for promotion (design §3, "Promotion hash").

An 8-hex sha256 over the part of an item that promotion carries to aa, so the
night's own rewrites do not read as drift:

  concept   a wiki concept: the body without `## Links`
  theme     a wiki theme: the body without `## Links`, without the `## Notes` list and the
            member-count sentence `gen_themes.py` generates ("Topical anchor (CONTRACT §3).
            The N note(s) below point here ..."), so a new member is not drift
  identity  a project entity (PROJECT.md): the body without `## Decisions` and `## Links`
  memory    a memory card: title, summary and body (`seen` and other counters excluded)

A project decision is keyed, not hashed whole: `decision_key` is
`<date>|<source basename>|<8 hex of the normalised decision text>`.

Normalisation before hashing: Unicode NFC, CRLF to LF, trailing whitespace off
every line, blank-line runs collapsed to one, no blank lines at either end.
The frontmatter is cut with `hash_source.body_lines`, so what counts as metadata
is the one canonical rule.

Usage: promote_hash.py <vault> <path> [--kind concept|theme|identity|memory] [--decisions]

`<path>` is relative to the vault (or absolute). Without `--kind` it follows the
folder: `augment_memory/` memory, `augment_wiki/entity/` identity, `augment_wiki/theme/`
theme, else concept.
Prints the bare hash; `--decisions` prints the entity's decision lines as JSON.
Exit 2 when the file is missing or the arguments are wrong.
"""
import _cli
import hashlib, json, os, re, sys, unicodedata
import hash_source
_cli.help_guard()

KINDS = ("concept", "theme", "identity", "memory")
_DROP = {"concept": ("Links",), "theme": ("Links", "Notes"), "identity": ("Decisions", "Links")}
# the sentence gen_themes.py writes above `## Notes`; its count changes with every new member
_THEME_COUNT = re.compile(r"^Topical anchor \(CONTRACT §3\)\. The \d+ note\(s\) below point here "
                          r"through their `keywords:` list; this list is generated, do not edit by hand\.$")
_H2 = re.compile(r"^##\s+(.*?)\s*$")
_DECISION = re.compile(r"^-\s+(\d{4}-\d{2}-\d{2}),\s*([^:]*?):\s*(.*?)\s*(?:\[\[([^\]]*)\]\])?\s*$")


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _body_text(raw):
    """The body after the frontmatter, as text with its line endings stripped."""
    lines = hash_source.body_lines(raw)
    return "\n".join(l.decode("utf-8").rstrip("\r") for l in lines)


def normalise(text):
    """NFC, LF, no trailing spaces, blank runs collapsed, trimmed."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    out, blank = [], False
    for line in text.split("\n"):
        line = line.rstrip()
        if not line:
            blank = True
            continue
        if blank and out:
            out.append("")
        blank = False
        out.append(line)
    return "\n".join(out)


def _sections(text):
    """Yield (heading, line): heading is the `## ` section the line sits in, None before the first."""
    heading = None
    for line in text.split("\n"):
        m = _H2.match(line)
        if m:
            heading = m.group(1)
        yield heading, line


def _without(text, headings):
    return "\n".join(l for h, l in _sections(text) if h not in headings)


def _h8(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _frontmatter(raw):
    """The fenced frontmatter as a dict, {} when there is none or it does not parse."""
    import yaml
    segs = raw.decode("utf-8").lstrip("﻿").replace("\r\n", "\n").split("\n")
    if not segs or segs[0].strip() != "---":
        return {}
    for j in range(1, len(segs)):
        if segs[j].strip() in ("---", "..."):
            try:
                data = yaml.safe_load("\n".join(segs[1:j]))
            except yaml.YAMLError:
                return {}
            return data if isinstance(data, dict) else {}
    return {}


def item_hash(path, kind):
    """8-hex promotion hash of the file at `path` for kind concept, identity or memory."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}; one of {', '.join(KINDS)}")
    raw = _read(path)
    body = normalise(_body_text(raw))
    if kind == "memory":
        fm = _frontmatter(raw)
        title = normalise(str(fm.get("title") or ""))
        summary = normalise(str(fm.get("summary") or ""))
        return _h8("title: %s\nsummary: %s\n---\n%s" % (title, summary, body))
    kept = _without(body, _DROP[kind])
    if kind == "theme":
        kept = "\n".join(l for l in kept.split("\n") if not _THEME_COUNT.match(l.strip()))
    return _h8(normalise(kept))


def _norm_inline(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def decision_key(date, source, text):
    """`<date>|<source>|<hash8 of the normalised text>`."""
    return "%s|%s|%s" % (date, source, _h8(_norm_inline(text)))


def _basename(link):
    name = link.split("|")[0].split("#")[0].strip().replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-3] if name.endswith(".md") else name


def decision_lines(entity_path):
    """Parse `## Decisions` lines `- YYYY-MM-DD, <area>: <text> [[<source>]]`.

    Returns a list of dicts: date, area, source (basename, "" when the line cites none),
    text, key. Lines of the section that do not match the format are skipped.
    """
    text = _body_text(_read(entity_path))
    found = []
    for heading, line in _sections(text):
        if heading != "Decisions":
            continue
        m = _DECISION.match(unicodedata.normalize("NFC", line))
        if not m:
            continue
        date, area, body, link = m.groups()
        source = _basename(link) if link else ""
        found.append({"date": date, "area": area, "source": source, "text": _norm_inline(body),
                      "key": decision_key(date, source, body)})
    return found


def _infer_kind(rel):
    parts = rel.replace("\\", "/").split("/")
    if "augment_memory" in parts:
        return "memory"
    if "entity" in parts:
        return "identity"
    if "theme" in parts:
        return "theme"
    return "concept"


def main(argv):
    args, kind, decisions, bad = [], None, False, False
    it = iter(argv)
    for a in it:
        if a == "--kind":
            kind = next(it, None)
        elif a == "--decisions":
            decisions = True
        elif a.startswith("-"):
            bad = True
        else:
            args.append(a)
    if bad or len(args) != 2 or (kind is not None and kind not in KINDS):
        print("usage: promote_hash.py <vault> <path> [--kind concept|theme|identity|memory] [--decisions]",
              file=sys.stderr)
        return 2
    vault, rel = args
    path = rel if os.path.isabs(rel) else os.path.join(vault, rel)
    if not os.path.isfile(path):
        print(f"promote_hash.py: no such file: {path}", file=sys.stderr)
        return 2
    if decisions:
        print(json.dumps(decision_lines(path), ensure_ascii=False, indent=1))
    else:
        print(item_hash(path, kind or _infer_kind(rel)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
