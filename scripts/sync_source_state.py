#!/usr/bin/env python3
"""Keep each processed source's `augment:` and `wiki:` frontmatter lines in step with the index.

The index is the authority; the two lines are its mirror in the source, readable in any
editor without it. For every source whose index status is `processed` they are written
together, so a source is never left with a backlink and no status:

    augment: "#processed #linked"
    wiki: ["[[pace-layering]]", "[[shearing-layers-of-change]]"]

`#processed #linked` when the index's `produced` list is non-empty, `#processed #unlinked`
(and no `wiki:` line) when it is empty. A block holding only `wiki:` is never created.

What the script does to the `augment:` line already there:
  - consistent with the index (same tags, whatever the quoting): left byte for byte;
  - `#processed #linked` / `#processed #unlinked` but the wrong one: corrected;
  - any other status (`#excluded`, `#to-process`, ...): the person's declaration, never
    overwritten. Printed as `CONFLICT <path> augment: <value> vs index processed`, for the
    sweep to settle; the `wiki:` line is still mirrored from the index.
Sources the index records as `excluded`, `renamed` or `deleted` are never opened.

Idempotent and mechanical: run it after compaction. Only the frontmatter is touched. A
bare-form file (declaration lines with no `---` block) is given a block, which the v2 hash
does not see; each file's newline convention and a leading BOM are kept. A file whose first
line carries a BOM before body text (not before a fence or declaration line) is refused as
`REFUSED <path> BOM on body line`, written nowhere and counted unchanged: a block cannot be
put above it without a stray U+FEFF landing before its heading. Every write is
checked against the content hash before and after, and a file whose hash would move is left
untouched and reported (exit 1), since that would be a body edit, which this script must
never make.

    python3 sync_source_state.py <vault> [--dry-run]

Also callable: `sync(vault, dry_run=False) -> (written, unchanged)` (the checks are the same).
Replaces sync_backlinks.py, which now only forwards here.
"""
import _cli
import json, os, re, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hash_source import content_hash_bytes
from _gen_util import source_path

_DECL = re.compile(rb"^(Status|augment|wiki|created|updated|assisted_by):")
_WIKI = re.compile(rb"^wiki:")
_AUG = re.compile(rb"^augment:")
_BOM = b"\xef\xbb\xbf"
_LINKAGE = ("#linked", "#unlinked")


def slug(note_id):
    return os.path.splitext(os.path.basename(note_id))[0]


def wiki_line(produced):
    if not produced:
        return None
    items = ", ".join(f'"[[{s}]]"' for s in sorted({slug(p) for p in produced}))
    return f"wiki: [{items}]".encode("utf-8")


def augment_value(produced):
    return "#processed #linked" if produced else "#processed #unlinked"


def _tags(line):
    """The status tags on an `augment:` line, however it is quoted."""
    v = line[len(b"augment:"):].decode("utf-8", "replace").strip().strip("\"'")
    return v.split()


def rewrite_state(raw, aug, desired):
    """(new raw, conflict): `raw` with `augment:` set to `aug` and `wiki:` to `desired`.

    `desired` is a full `wiki: [...]` line or None (removes the line). On a conflict (an
    augment line carrying a status other than the two processed forms) that line is kept
    byte for byte, `wiki:` is still mirrored, and `conflict` is the line's value, else None.
    Raises ValueError when a BOM leads a body line, since no block can go above it cleanly.
    The body is never touched.
    """
    trailing = raw.endswith(b"\n")
    lines = raw.split(b"\n")
    if trailing:
        lines = lines[:-1]
    # A BOM leads the file. On a fence or declaration line it moves out of the line (it
    # would corrupt the key) and back to the file start; on a body line there is no clean
    # place for it (taking it off moves the hash, leaving it strands it before the heading).
    bom = bool(lines) and lines[0].startswith(_BOM)
    if bom:
        if lines[0][3:].rstrip(b"\r") == b"---" or _DECL.match(lines[0][3:]):
            lines[0] = lines[0][3:]
        else:
            raise ValueError("BOM on body line")

    close = None
    if lines and lines[0].rstrip(b"\r") == b"---":
        close = next((j for j in range(1, len(lines))
                      if lines[j].rstrip(b"\r") in (b"---", b"...")), None)
    if close is not None:
        block, tail = lines[1:close], lines[close:]
    else:
        lead = 0
        while lead < len(lines) and _DECL.match(lines[lead]):
            lead += 1
        block, tail = lines[:lead], lines[lead:]

    # The new lines take the ending of the line they sit beside, else the file's first line:
    # files mixing conventions inside one block exist, and a new line should look like its
    # neighbour rather than the top of the file.
    a = next((k for k, l in enumerate(block) if _AUG.match(l)), None)
    anchor = block[a] if a is not None else (lines[0] if lines else b"")
    cr = b"\r" if anchor.endswith(b"\r") else b""
    new_aug = f'augment: "{aug}"'.encode("utf-8") + cr
    new_wiki = desired + cr if desired is not None else None

    conflict = None
    if a is None:
        block.insert(0, new_aug)
        a = 0
    else:
        have = _tags(block[a])
        if have == aug.split():
            pass
        elif len(have) == 2 and have[0] == "#processed" and have[1] in _LINKAGE:
            block[a] = f'augment: "{aug}"'.encode("utf-8") + (b"\r" if block[a].endswith(b"\r") else b"")
        else:
            conflict = block[a][len(b"augment:"):].rstrip(b"\r").decode("utf-8", "replace").strip()
    w = next((k for k, l in enumerate(block) if _WIKI.match(l)), None)
    if new_wiki is None:
        if w is not None:
            del block[w]
    elif w is not None:
        block[w] = new_wiki
    else:
        block.insert(a + 1, new_wiki)

    if close is not None:
        new = [lines[0]] + block + tail
    else:
        new = [b"---" + cr] + block + [b"---" + cr] + tail
        trailing = trailing or not tail
    out = b"\n".join(new) + (b"\n" if trailing else b"")
    if bom:
        out = _BOM + out
    return (raw if out == raw else out), conflict


def sync(vault, dry_run=False):
    """Bring every processed source's `augment:` and `wiki:` lines in step; (written, unchanged).

    Prints one line per CONFLICT, per file refused for a BOM on its first body line, and
    per file refused for moving the content hash.
    `sync.refused` holds the refused ids of the last call.
    """
    idx = [json.loads(l) for l in open(os.path.join(vault, "augment_wiki/index.jsonl"),
                                       encoding="utf-8") if l.strip()]
    written = unchanged = 0
    refused = []
    for e in idx:
        i = str(e.get("id", ""))
        if i.startswith("augment_wiki/") or e.get("status") != "processed":
            continue
        p = source_path(vault, i)
        if not os.path.exists(p):
            continue
        raw = open(p, "rb").read()
        produced = e.get("produced") or []
        try:
            out, conflict = rewrite_state(raw, augment_value(produced), wiki_line(produced))
        except ValueError as err:
            print(f"REFUSED {i} {err}")
            unchanged += 1
            continue
        if conflict is not None:
            print(f"CONFLICT {i} augment: {conflict} vs index processed")
        if out == raw:
            unchanged += 1
            continue
        if content_hash_bytes(out) != content_hash_bytes(raw):
            refused.append(i)
            continue
        written += 1
        if not dry_run:
            with open(p, "wb") as f:
                f.write(out)
    sync.refused = refused
    return written, unchanged


sync.refused = []


def main():
    root = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else "."
    dry = "--dry-run" in sys.argv
    written, unchanged = sync(root, dry)
    print(f"state: {written} written, {unchanged} unchanged" + (" (dry run)" if dry else ""))
    for r in sync.refused:
        print(f"  REFUSED, write would move the content hash: {r}")
    sys.exit(1 if sync.refused else 0)


if __name__ == "__main__":
    main()
