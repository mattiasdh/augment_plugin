"""Write a wiki note's frontmatter `status:` line, and nothing else in the note.

The ledger and the note's frontmatter carry the same status, and conformance reports any
disagreement, so every command that changes a note's status in the ledger writes the note
too: `record_rename.py` (a rename that marks citing notes `#stale`, a deletion's rebuild or
supersede choice) and `note_record.py wiki --set status=...`. One writer for both, so the
two cannot drift.

The edit is byte-preserving outside the one line: BOM, line endings, quoting style and
every other key are kept. Bytes that are not UTF-8 pass through unchanged.

    set_status_bytes(raw, status) -> bytes
    write_status(path, status)    -> True when the file changed
"""
import os
import re

_STATUS = re.compile(r"status:([ \t]*)(?:(['\"])[^'\"\r\n]*\2|[^ \t\r\n]*)([^\r\n]*?)(\r?\n?)$")
_KEY = re.compile(r"(type|kind):")
_CONT = re.compile(r"[ \t-]")


def set_status_bytes(raw, status):
    """The note's bytes with its frontmatter `status:` line set to `status`.

    The one line changes (its quote style and line ending kept; an unquoted value is quoted,
    since an unquoted `#status` is a YAML comment), or a `status:` line is inserted after the
    last `type:`/`kind:` key and its continuation lines when there is none. A note with no
    frontmatter is returned unchanged."""
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    lines = raw[len(bom):].decode("utf-8", "surrogateescape").splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return raw
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip("\r\n") == "---"), None)
    if end is None:
        return raw
    eol = "\r\n" if lines[0].endswith("\r\n") else "\n"
    for i in range(1, end):
        m = _STATUS.match(lines[i])
        if m:
            q = m.group(2) or '"'
            lines[i] = f"status:{m.group(1) or ' '}{q}{status}{q}{m.group(3)}{m.group(4)}"
            break
    else:
        keys = [i for i in range(1, end) if _KEY.match(lines[i])]
        at = (max(keys) if keys else 0) + 1
        while keys and at < end and _CONT.match(lines[at]):
            at += 1
        lines.insert(at, f'status: "{status}"{eol}')
    return bom + "".join(lines).encode("utf-8", "surrogateescape")


def write_status(path, status):
    """Set the frontmatter status of the note at `path`; True when the file changed."""
    if not os.path.exists(path):
        return False
    with open(path, "rb") as f:
        raw = f.read()
    out = set_status_bytes(raw, status)
    if out == raw:
        return False
    with open(path, "wb") as f:
        f.write(out)
    return True
