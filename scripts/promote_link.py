#!/usr/bin/env python3
"""promote_link.py: propose which vault items an aa card was written from. Writes nothing.

Reads aa cards under `aa_memory/<domain>/**.md` in a local aa clone (not `INDEX.md`, not a
document folder whose `INDEX.md` has `source:`, not `prose-*` cards, not a card that already
has a promotion record in the ledger) and pairs each with augment items:

  0. origin: a card that carries `origin` but has no record in this vault (promoted from
     another clone of the vault, or its record was lost) is paired with each item its
     `origin` names that exists in the vault, and with nothing else. These rank first.
  1. basis: a `basis` that names the vault, `aa+ vault note "<title>", <date>` (the wiki note
     of that title or alias) or `aa+ vault memory cards on <topic>, <dates>` (the memory cards
     that match the topic). These rank first.
  2. overlap: title, summary and keyword token overlap with wiki notes (title, aliases,
     keywords) and active memory cards. Uses `vault_query.query` when that module exists,
     else a token-overlap fallback.

At most 3 items per aa card; a pair is never proposed twice. The output is a ranked list
of {aa_path, item, reason, score} (plus `key` for a decision card paired through its origin); `promote_record.py link` is what records an accepted pair.

    python3 promote_link.py <vault> --aa <aa-clone> [--json]

Importable: `propose_links(vault, aa_clone) -> [dict(aa_path, item, reason, score)]`.
"""
import _cli
import argparse, glob, json, os, re, sys
_cli.help_guard()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _memory as M
import ledger
from _gen_util import split_note
import memory_search
import promote_hash

PER_CARD = 3
MIN_SHARED = 2
MIN_JACCARD = 0.15
_NOTE = re.compile(r'aa\+\s*vault\s+note\s+\\?"(.+?)\\?"', re.I)
_CARDS = re.compile(r"aa\+\s*vault\s+memory\s+cards?\s+on\s+(.+?)(?:,\s*\d{4}|$)", re.I)
_H1 = re.compile(r"^#\s+(.+?)\s*$", re.M)


def _read(path):
    try:
        return split_note(open(path, encoding="utf-8").read())
    except OSError:
        return {}, ""


def aa_cards(aa):
    """[(relpath, frontmatter)] of the aa cards eligible for linking."""
    root = os.path.join(aa, "aa_memory")
    out = []
    for p in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        name = os.path.basename(p)
        if name == "INDEX.md" or name.startswith("prose-"):
            continue
        d, in_doc = os.path.dirname(p), False
        while len(d) > len(root):
            if "source" in _read(os.path.join(d, "INDEX.md"))[0]:
                in_doc = True
                break
            d = os.path.dirname(d)
        if in_doc:
            continue
        fm, _ = _read(p)
        out.append((os.path.relpath(p, aa).replace(os.sep, "/"), fm))
    return out


def wiki_items(vault):
    """[(relpath, title, aliases, tokens)] for every wiki note under augment_wiki/<type>/."""
    out = []
    for p in sorted(glob.glob(os.path.join(vault, "augment_wiki", "*", "*.md"))):
        fm, body = _read(p)
        m = _H1.search(body)
        title = str(fm.get("title") or (m.group(1) if m else os.path.splitext(os.path.basename(p))[0]))
        aliases = M.as_list(fm.get("aliases"))
        kw = M.as_list(fm.get("keywords"))
        out.append((os.path.relpath(p, vault).replace(os.sep, "/"), title, aliases,
                    M.tokens(" ".join([title] + aliases + kw))))
    return out


def memory_items(vault):
    out = []
    files = M.card_files(vault)
    for slug, fm, body in M.load_cards(vault):
        if fm.get("status", "active") != "active":
            continue
        out.append((M.card_rel(files[slug], vault), fm, body, M.card_tokens(fm)))
    return out


def _query_overlap(vault, text):
    """Ranked (path, score) from vault_query.query when the module exists; None otherwise."""
    try:
        import vault_query
        hits = vault_query.query(vault, text, limit=5, sources=False)
    except (Exception, SystemExit):      # no search.json yet, or no searchable words
        return None
    # vault_query scores are small integers; scale them to the 0-1 range of the token overlap
    return [(h["id"], min(1.0, float(h.get("score", 0)) / 10)) for h in hits if h.get("type") != "source"]


def propose_links(vault, aa_clone):
    vault, aa_clone = os.path.abspath(vault), os.path.abspath(aa_clone)
    wiki, mem = wiki_items(vault), memory_items(vault)
    has_record = {i.split("#", 1)[0][len("promotion:"):]
                  for i in ledger.promotion_state(vault) if i.startswith("promotion:")}
    props, seen = [], set()

    def add(aa_path, item, reason, score, basis, bucket):
        if (aa_path, item) in seen:
            return
        seen.add((aa_path, item))
        bucket.append((basis, {"aa_path": aa_path, "item": item, "reason": reason, "score": round(score, 3)}))

    for aa_path, fm in aa_cards(aa_clone):
        if aa_path in has_record:
            continue
        mine = []
        if fm.get("origin"):
            for item, h in re.findall(r"augment\s+(\S+)\s+@\s+([0-9a-f]{8})", str(fm["origin"])):
                if not os.path.isfile(os.path.join(vault, item)):
                    continue
                add(aa_path, item, "origin names it; no promotion record in this vault", 100.0, True, mine)
                if "/decisions/" in aa_path and mine and mine[-1][1]["item"] == item:
                    # a decision card: name the decision line whose text hash the origin carries
                    keys = [d["key"] for d in promote_hash.decision_lines(os.path.join(vault, item))
                            if d["key"].endswith("|" + h)]
                    if len(keys) == 1:
                        mine[-1][1]["key"] = keys[0]
            props.extend(mine)
            continue
        basis = str(fm.get("basis") or "")
        for m in _NOTE.finditer(basis):
            want = M.fold(m.group(1)).strip()
            for rel, title, aliases, _ in wiki:
                if want in {M.fold(n).strip() for n in [title] + aliases}:
                    add(aa_path, rel, f'basis names vault note "{m.group(1)}"', 100.0, True, mine)
        for m in _CARDS.finditer(basis):
            q = M.tokens(m.group(1))
            for s, rel in sorted(((memory_search.score(q, cfm, body), rel) for rel, cfm, body, _ in mem),
                                 reverse=True):
                if s >= 3:
                    add(aa_path, rel, f"basis names vault memory cards on {m.group(1).strip()}", 50.0 + s, True, mine)
        toks = M.card_tokens(fm)
        ranked = _query_overlap(vault, " ".join([str(fm.get("title", "")), str(fm.get("summary", ""))]))
        for rel, s in ranked or []:
            add(aa_path, rel, "title and keyword overlap (vault query)", s, False, mine)
        for rel, t in [(r, t) for r, _, _, t in wiki] + [(r, t) for r, _, _, t in mem]:
            shared, j = toks & t, M.jaccard(toks, t)
            if len(shared) >= MIN_SHARED and j >= MIN_JACCARD:
                add(aa_path, rel, "title and keyword overlap: " + ", ".join(sorted(shared)), j, False, mine)
        mine.sort(key=lambda b: (not b[0], -b[1]["score"], b[1]["item"]))
        props.extend(mine[:PER_CARD])
    props.sort(key=lambda b: (not b[0], -b[1]["score"], b[1]["aa_path"], b[1]["item"]))
    return [p for _, p in props]


def main(argv=None):
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("vault")
    ap.add_argument("--aa", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    out = propose_links(a.vault, a.aa)
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        for p in out:
            print(f"{p['score']:>7}  {p['aa_path']}  <-  {p['item']}  ({p['reason']})")
        if not out:
            print("No link proposals.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
