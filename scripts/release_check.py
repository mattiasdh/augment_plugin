#!/usr/bin/env python3
"""Release check for a published document (WRITE_FLOW §4).

Runs the mechanical half of pass 3 with no model call, on one file at a time.
A published document is anything the vault does not regenerate, which includes
assisted source notes: nothing rebuilds them, so a defect in one is permanent
and a gate before emission is the only place it gets caught.

Three checks, all deterministic:

  1. Footnotes. Every `[^n]` used is defined at the foot, and every definition is
     used. An undefined reference renders as literal text in Obsidian and in any
     export; an unused definition is usually the trace of a cut paragraph whose
     citation stayed behind.
  2. Wikilinks resolve. `[[target]]` matched against every file basename in the
     vault, with and without extension, since Obsidian resolves by basename
     regardless of folder. A dead link in a deliverable is worse than in a wiki
     note: nothing rebuilds it, so it stays dead.
  3. Typography swept, the same rules `conformance.py` enforces on the wiki
     (WRITE_FLOW §2), re-run here because a source note is outside the set
     `conformance.py` walks and would otherwise never be checked: em dash, middle
     dot, an unpaired en dash (ranges kept), a hyphen spaced as a dash (compounds,
     ranges and norm references kept), a plain space where a non-breaking one
     should join a number to its unit, and, only in a document whose frontmatter
     marks it French (`lang:` or `language:` starting `fr`), a missing space
     before `; : ? !`. Without a marker the French check is skipped, never guessed.
     Table rows are skipped by the dash checks, as in `conformance.py`; fenced
     code, inline code and wikilink targets by all of them.

Not checked, because a script cannot: grammar, the other per-language punctuation
conventions, whether numbers and dates hold one convention, whether acronyms are
expanded once. Those stay a reading job, and so does everything in §3.

Exit 1 on any finding so a caller can gate on it. The frontmatter and the `[!ai]`
callout are skipped for the typography pass: they are metadata about the text
rather than the text (WRITE_FLOW §0), and a provenance line legitimately carries
punctuation the body may not.

The vault is found from the files, then from the working directory (`find_vault`);
with neither, the wikilink check is skipped and says so rather than failing every link.

Usage:
    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/release_check.py" <file> [<file> ...]
"""
import glob
import os
import re
import sys

MARKERS = (("augment_wiki", "config.yaml"), ("_augment", "config.yaml"))

FOOTNOTE_DEF = re.compile(r"(?m)^\[\^([^\]]+)\]:")
FOOTNOTE_USE = re.compile(r"\[\^([^\]]+)\](?!:)")
WIKILINK = re.compile(r"\[\[([^\]|#]+)")
EM_DASH = re.compile(r"[—]")
MIDDLE_DOT = re.compile(r"[·•]")
RANGE_EN = re.compile(r"\d\s*\u2013\s*\d")
# A hyphen with a space either side, between two words, is a dash in disguise. A
# list marker (only space before it) and a table cell's `| - |` are not; a numeric
# range `10 - 20` is kept as a range. Compounds and norm references (`NBN EN
# 1991-1-4`) carry no spaces and never match.
SPACED_HYPHEN = re.compile(r"(?<=[^\s|])[ \u00a0]-[ \u00a0](?=\S)")
NUM_RANGE_HYPHEN = re.compile(r"\d[ \u00a0]-[ \u00a0]\d")
# A number and its unit joined by a plain space, where a non-breaking one keeps
# them on one line. Single-letter units other than m and h are left out: `2 l'`,
# `3 s` and `a 4 t` are prose far more often than quantities.
UNIT_SPACE = re.compile(
    r"(?<![\w.,])\d+(?:[.,]\d+)* "
    r"(?:m²|m³|m2|m3|mm|cm|km|m|ha|kg|kN|kPa|MPa|Pa|kWh|MWh|Wh|kW|W/m²K|W/mK|W|°C|dB|h|%|€)"
    r"(?![\w²³'’])")
# French puts a space before the high punctuation. Matched only where the mark is
# followed by a space or the line end, so `https://`, `14:30` and `![` never fire.
FR_HIGH_PUNCT = re.compile(r"(?<=[^\s\u00a0\u202f;:?!])[;:?!](?=\s|$)")
LANG_MARKER = re.compile(r"(?m)^(?:lang|language):\s*[\"']?([A-Za-z]{2})")
_FENCE = re.compile(r"^\s*(```|~~~)")
_INLINE = re.compile(r"`[^`]*`")
_LINK_TARGET = re.compile(r"\[\[[^\]]*\]\]|\]\([^)]*\)")


def find_vault(paths):
    """The vault the files belong to: the nearest directory above the first file
    that holds a vault marker, else the same search from the working directory.

    The plugin is installed apart from the vault, so where this script sits says
    nothing about where the vault is. The files being checked do, and so does the
    working directory a Tier 1 session or the Tier 2 runner runs in (a scratch draft
    lives in a temp folder, and the working directory finds the vault for it).
    Returns None when neither does.
    """
    starts = [os.path.dirname(os.path.abspath(p)) for p in paths if os.path.exists(p)]
    for start in starts + [os.getcwd()]:
        d = start
        while True:
            if any(os.path.exists(os.path.join(d, *m)) for m in MARKERS):
                return d
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    return None


def vault_basenames(vault):
    """Every file in the vault, by basename with and without extension.

    Obsidian resolves `[[target]]` by basename wherever the file sits, so the
    folder is irrelevant to whether a link works and must be irrelevant here too.
    """
    names = set()
    for f in glob.glob(os.path.join(vault, "**", "*"), recursive=True):
        if os.path.isfile(f):
            base = os.path.basename(f)
            names.add(base)
            names.add(os.path.splitext(base)[0])
    return names


def body_lines(text):
    """Lines of the document proper: frontmatter and callout stripped.

    Both are metadata about the text rather than the text (WRITE_FLOW §0), and the
    `[!ai]` block records provenance in a register the body's rules do not govern.
    """
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    return [l for l in lines if not l.lstrip().startswith(">")]


def doc_language(text):
    """The language the frontmatter declares (`lang:` or `language:`), or None."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            m = LANG_MARKER.search("\n".join(lines[1:i]))
            return m.group(1).lower() if m else None
    return None


def typography(lines, lang=None):
    """The WRITE_FLOW §2 sweep beyond em dash and middle dot, one finding per line
    and kind. Fenced code is skipped, inline code and link targets blanked: they
    quote syntax or a filename rather than being prose."""
    out, fenced = [], False
    for i, raw in enumerate(lines, 1):
        if _FENCE.match(raw):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = _LINK_TARGET.sub(" ", _INLINE.sub(" ", raw))
        table = line.lstrip().startswith("|")
        if not table:
            if RANGE_EN.sub(" ", line).count("\u2013") % 2:
                out.append(f"line {i}: unpaired en dash (WRITE_FLOW §2)")
            if SPACED_HYPHEN.search(NUM_RANGE_HYPHEN.sub(" ", line)):
                out.append(f"line {i}: hyphen spaced as a dash (WRITE_FLOW §2)")
        if UNIT_SPACE.search(line):
            out.append(f"line {i}: plain space between number and unit, use a non-breaking one (WRITE_FLOW §2)")
        # A footnote definition's `[^n]:` is Markdown syntax, not French punctuation.
        if lang == "fr" and FR_HIGH_PUNCT.search(re.sub(r"^\s*\[\^[^\]]+\]:", " ", line)):
            out.append(f"line {i}: no space before ; : ? ! in a French document (WRITE_FLOW §4)")
    return out


def check(path, names):
    findings = []
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    defined = set(FOOTNOTE_DEF.findall(text))
    used = set(FOOTNOTE_USE.findall(text))
    for n in sorted(defined - used):
        findings.append(f"footnote [^{n}] defined but never used")
    for n in sorted(used - defined):
        findings.append(f"footnote [^{n}] used but never defined")

    for target in sorted({t.strip() for t in WIKILINK.findall(text)}) if names is not None else []:
        # `[[source]]` is this vault's Type line on every source note, a
        # convention rather than a link to a file that exists.
        if target == "source":
            continue
        if target not in names:
            findings.append(f"wikilink [[{target}]] resolves to no file")

    for i, line in enumerate(body_lines(text), 1):
        if EM_DASH.search(line):
            findings.append(f"line {i}: em dash (WRITE_FLOW §2)")
        if MIDDLE_DOT.search(line):
            findings.append(f"line {i}: middle dot (WRITE_FLOW §2)")
    findings += typography(body_lines(text), doc_language(text))

    return findings


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1].strip())
        return 2

    vault = find_vault(sys.argv[1:])
    names = vault_basenames(vault) if vault else None
    if names is None:
        print("RELEASE CHECK: no vault found (no augment_wiki/config.yaml above the file or the "
              "working directory), so wikilinks were not checked")
    total = 0
    for path in sys.argv[1:]:
        if not os.path.exists(path):
            print(f"RELEASE CHECK: no such file: {path}")
            total += 1
            continue
        findings = check(path, names)
        rel = os.path.relpath(path, vault) if vault and os.path.abspath(path).startswith(vault) else path
        if findings:
            print(f"RELEASE CHECK: {len(findings)} finding(s) in {rel}")
            for f in findings:
                print(f"  ! {f}")
            total += len(findings)
        else:
            print(f"RELEASE CHECK: clean, {rel}")

    if total:
        print(f"\n{total} finding(s). Not ready to emit.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
