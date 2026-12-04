#!/usr/bin/env python3
"""Ranked query over `augment_wiki/search.json`: the Python twin of the connector's `vault_search`.

A skill that needs to find notes used to read the whole `index.jsonl` (about 97k
tokens on a mature vault). This ranks `search.json` instead, with the connector's own
scoring (`connector/src/vault.ts` `scoreNote`): each query word counts the weight it
carries in a note (title and aliases 3, keywords 2, summary 1, as `gen_search.py` wrote
it into `w`), best first, ties by note path. Words are tokenised as the connector does
(`_memory.tokens`: accents folded, so "métré" and "metre" are one word, NFC or NFD).
Usage annotates and never reorders. Prints one hit per line, with the summary under it;
open only the hits you need.

    vault_query.py <vault> "<words>" [--type T] [--status S] [--source PREFIX]
                   [--limit N] [--json]

--type      concept, entity, tension, theme, or source (only the sources whose path words match)
--status    a note's status, with or without the `#` (current, stale, superseded...)
--source    notes citing a source under this path prefix or folder name, so a project's
            notes are found through their sources ("999 Demo", "notes/10_PROJECTS/999 Demo")
--limit     hits to print (default 12); the rest are counted
--json      a list of {id, title, type, kind, status, score, used, summary}

Sources whose path words match are listed with the notes, as the connector's `vault_search`
does (type `source`; a note-type or `--status` filter asks for notes only). A query with no
hit is widened once: the type filter is dropped (`--type source` widens too), then the words
are matched against the paths of the sources, and the notes citing a matching source are
listed beside the sources themselves, cited or not. When that finds nothing the output says
the wiki holds nothing on it.
Scoring and order are pinned to the connector by a shared fixture (tests/fixtures/search,
connector/test/search-parity.test.ts); `--status`, `--source` and the widening are
Python-side only. A vault with no search.json is refused: run `gen_search.py` first.
"""
import _cli
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _memory import fold, tokens

LIMIT = 12
TYPES = ("concept", "entity", "tension", "theme", "source")


def _load(vault):
    path = os.path.join(vault, "augment_wiki", "search.json")
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"REFUSED: no {path}; run gen_search.py on the vault first")
    except ValueError as e:
        raise SystemExit(f"REFUSED: {path} is not valid JSON ({e}); run gen_search.py on the vault")
    if not isinstance(d.get("notes"), list):
        raise SystemExit(f"REFUSED: {path} has no notes list; run gen_search.py on the vault")
    return d


def _weights(n):
    """A note's word weights, as `gen_search.py` writes them into `w` (derived as the connector does if absent)."""
    if n.get("w") is not None and n.get("d") is not None:
        return n["w"]
    named = tokens(f"{n.get('title') or ''} {n['id'].split('/')[-1]}") | tokens(" ".join(n.get("aliases") or []))
    w = {t: 1 for t in tokens(n.get("summary") or "")}
    w.update({t: 2 for t in tokens(" ".join(n.get("keywords") or []))})
    w.update({t: 3 for t in named})
    return w


def score_note(qt, n):
    """The connector's `scoreNote`: the sum of the weights the query words carry in the note."""
    w = _weights(n)
    return sum(w.get(t, 0) for t in qt)


def _src_match(prefix, path):
    p, q = fold(prefix).strip("/"), fold(path)
    return q.startswith(p) or ("/" + p + "/") in q or q.endswith("/" + p)


def _status_match(want, have):
    return fold(str(have or "")).lstrip("#") == fold(want).lstrip("#")


def _hit(n, score, recording):
    used = n.get("u") or ("never" if recording else None)
    return {"id": n["id"], "title": n.get("title") or "", "type": n.get("type") or "note", "kind": n.get("kind"),
            "status": n.get("status"), "score": score, "used": used, "summary": n.get("summary") or ""}


def _keep(n, type_, status, source):
    if type_ and type_ != "source" and n.get("type") != type_:
        return False
    if status and not _status_match(status, n.get("status")):
        return False
    if source and not any(_src_match(source, s) for s in n.get("sources") or []):
        return False
    return True


def _rank(hits):
    hits.sort(key=lambda h: (-h["score"], h["id"]))
    return hits


def _by_words(d, qt, type_, status, source, recording):
    hits = []
    for n in d["notes"]:
        s = score_note(qt, n)
        if s and _keep(n, type_, status, source):
            hits.append(_hit(n, s, recording))
    return _rank(hits)


def _by_source_words(d, qt, type_, status, source, recording):
    """Notes cited by a source whose path words match the query: the widening step."""
    notes = {n["id"]: n for n in d["notes"]}
    best = {}
    for s in d.get("sources") or []:
        words = set(s["t"]) if s.get("t") else tokens(s["id"][:-3] if s["id"].endswith(".md") else s["id"])
        m = sum(1 for t in qt if t in words)
        for nid in s.get("cited_by") or []:
            if m and nid in notes and _keep(notes[nid], type_, status, source):
                best[nid] = max(best.get(nid, 0), m)
    return _rank([_hit(notes[i], m, recording) for i, m in best.items()])


def _sources_as_hits(d, qt, source):
    hits = []
    for s in d.get("sources") or []:
        words = set(s["t"]) if s.get("t") else tokens(s["id"][:-3] if s["id"].endswith(".md") else s["id"])
        m = sum(1 for t in qt if t in words)
        if m and (not source or _src_match(source, s["id"])):
            c = len(s.get("cited_by") or [])
            hits.append({"id": s["id"], "title": os.path.basename(s["id"]), "type": "source", "kind": None, "status": None,
                         "score": m, "used": None, "summary": f"cited by {c} note(s)"})
    return _rank(hits)


def _merge(notes, sources):
    """Notes and sources in one list, as the connector ranks them: score, then notes before sources, then path."""
    return sorted(notes + sources, key=lambda h: (-h["score"], h["type"] == "source", h["id"]))


def _default(d, qt, status, source, recording, sources):
    """No type filter: the notes, the sources whose path words match, and when no note carries the words, the notes citing them."""
    notes = _by_words(d, qt, None, status, source, recording)
    srcs = _sources_as_hits(d, qt, source) if sources and not status else []
    if notes:
        return _merge(notes, srcs), ""
    cited = _by_source_words(d, qt, None, status, source, recording)
    if cited:
        return _merge(cited, srcs), "no note carries those words; matched through the paths of the sources they cite"
    return srcs, ""


def search(vault, words, type_=None, status=None, source=None, sources=True):
    """Every hit, best first, and how it was found: "" (directly) or what the widening dropped or matched.

    `sources=False` leaves the sources whose path words match out, as the connector's `sources: false` does."""
    qt = tokens(words)
    if not qt:
        raise SystemExit("REFUSED: no searchable words in the query")
    d = _load(vault)
    recording = any(n.get("u") for n in d["notes"])
    if type_ == "source":
        hits = _sources_as_hits(d, qt, source) if sources else []
    elif type_:
        hits = _by_words(d, qt, type_, status, source, recording)
    else:
        return _default(d, qt, status, source, recording, sources)
    if hits:
        return hits, ""
    hits, note = _default(d, qt, status, source, recording, sources)
    if hits:
        return hits, note or f"nothing of type {type_}; showing other types"
    return [], ""


def query(vault, words, type_=None, status=None, source=None, limit=LIMIT, sources=True):
    """Ranked hits as dicts {id, title, type, kind, status, score, used, summary}; empty when the wiki holds nothing."""
    hits, _ = search(vault, words, type_, status, source, sources)
    return hits[:limit]


def render(hits, note, limit, words):
    if not hits:
        return f"nothing in the wiki matches: {' '.join(sorted(tokens(words)))}. Titles, aliases, keywords, summaries and source paths were searched; try the names a note or its sources would use."
    lines = [f"({note})"] if note else []
    for h in hits[:limit]:
        if h["type"] == "source":                  # the connector's row: no title, no summary line
            lines.append(f"{h['score']:>3}  {h['id']}  [source, {h['summary']}]")
            continue
        kind = f" {h['kind']}" if h["kind"] else ""
        used = "" if h["used"] is None else (f"  (last used {h['used']})" if h["used"] != "never" else "  (not used since usage recording began)")
        lines.append(f"{h['score']:>3}  {h['id']}  [{h['type']}{kind}, {h['status'] or ''}] {h['title']}{used}")
        if h["summary"]:
            lines.append(f"       {h['summary']}")
    if len(hits) > limit:
        lines.append(f"... {len(hits) - limit} more; narrow the query")
    return "\n".join(lines)


def main():
    _cli.help_guard()
    ap = argparse.ArgumentParser(prog="vault_query.py", description="Ranked query over augment_wiki/search.json.")
    ap.add_argument("vault")
    ap.add_argument("words", nargs="+")
    ap.add_argument("--type", dest="type_", choices=TYPES)
    ap.add_argument("--status")
    ap.add_argument("--source")
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    words = " ".join(a.words)
    hits, note = search(os.path.abspath(a.vault), words, a.type_, a.status, a.source)
    if a.json:
        print(json.dumps(hits[:a.limit], ensure_ascii=False))
    else:
        print(render(hits, note, a.limit, words))


if __name__ == "__main__":
    main()
