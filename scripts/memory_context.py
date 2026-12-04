#!/usr/bin/env python3
"""The memory a session starts with (reference/memory.md).

A SessionStart hook in Code and Cowork, on startup, resume, clear and compact, so
the memory survives a compaction as well as a restart. In Chat, where no hook
runs, ACTIVATE calls it through augment-runner. Prints nothing at all outside a
vault, when memory is disabled, or when there are no active cards, so it is safe
as a global hook.

It reads the cards themselves rather than index.md, so a card written since the
last cycle is already there. Every active card is offered, in three bands: cards
scoped to the project the session is opened on, then global ones, then cards
scoped to anything else (a client, a skill, a workflow), until
`memory.inject_chars` (6000 by default) or 600 words of card lines is spent; the rest are counted, and RECALL
finds them. Scope orders the list and never hides a card: a session opened on the
vault is rarely "in" the project a card names, so a filter would keep exactly the
task-specific cards out of every session.

The session records not closed (`augment_sessions/`, reference/sessions.md) follow
the cards, one line each, so unfinished work is in view when a session starts.

    memory_context.py [<vault>] [--project NAME]
"""
import argparse, os

import _memory as M


MAX_WORDS = 600  # the printed card lines, not the header; the rest is one memory_search.py away


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vault", nargs="?")
    ap.add_argument("--project")
    a = ap.parse_args()
    root = os.path.abspath(a.vault) if a.vault else M.resolve_vault()
    if not root or not os.path.isfile(os.path.join(root, M.MARKER)):
        return
    cfg = M.settings(root)
    if not cfg["enabled"]:
        return
    project = (a.project or os.path.basename(M.dir_setting(os.environ.get("CLAUDE_PROJECT_DIR")) or os.getcwd())).lower()
    active = [c for c in M.load_cards(root) if c[1].get("status", "active") == "active"]
    mine = [c for c in active if project in M.scopes(c[1])]
    general = [c for c in active if "global" in M.scopes(c[1]) and c not in mine]
    other = [c for c in active if c not in mine and c not in general]
    recs = live_records(root)
    if not active:
        if recs:
            print(recs)
        return
    where = "augment_memory/card/" if root == (M.dir_setting(os.environ.get("CLAUDE_PROJECT_DIR")) or os.getcwd()) \
        else os.path.join(root, "augment_memory", "card") + "/"
    head = (f"AUGMENT MEMORY: {M.n(len(active), 'card')} for this session ({len(mine)} scoped to {project}, "
            f"{len(general)} global, {len(other)} scoped elsewhere, which apply when the task matches their scope). One line each; the card at {where}<type>/<slug>.md holds the detail, and the "
            f"recall skill searches all of them. Memory says how to work, never what is true about the domain; "
            f"the remember skill records what this session learns.")
    budget, used, words, out, left = int(cfg["inject_chars"]), 0, 0, [head], 0
    for slug, fm, _ in M.sort_cards(mine) + M.sort_cards(general) + M.sort_cards(other):
        line = M.index_line(slug, fm)
        w = len(line.split())
        if left or used + len(line) > budget or words + w > MAX_WORDS:
            left += 1  # once one card does not fit, the lower-ranked ones stay out too
            continue
        out.append(line)
        used += len(line) + 1
        words += w
    if left:
        out.append(f"({left} more cards not shown; find them with: python3 \"${{CLAUDE_PLUGIN_ROOT}}/scripts/memory_search.py\" "
                   f"\"{root}\" <words> [--all])")
    print("\n".join(out))
    if recs:
        print(recs)


def live_records(root, cap=8):
    """The session records not closed, one line each (reference/sessions.md), or ""."""
    try:
        import record_write as R
        live = [r for r in R.load(root) if r[1].get("status") != "closed"]
    except Exception:
        return ""
    if not live:
        return ""
    lines = [f"AUGMENT SESSIONS: {M.n(len(live), 'record')} not closed, newest first. Resume one by its id "
             "(the record skill); a RECORD in this session writes its own."]
    lines += ["- " + R.line(rid, fm) for rid, fm, _ in live[:cap]]
    if len(live) > cap:
        lines.append(f"- ... {len(live) - cap} more (record_write.py list)")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
