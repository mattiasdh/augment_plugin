#!/usr/bin/env python3
"""Is this working copy current with the remote? (CONTRACT §9)

Run this **before reading the vault**, not only before writing to it. The rest
of the staleness machinery answers a different question: `detect_changes.py`
compares each source's stored hash against the file on disk, so it reports which
notes are stale *within this working copy*. Nothing in the index can report that
the working copy itself is behind the vault. The index can be perfectly
consistent and the whole clone three days old.

Reads need this more than writes do, not less. A stale write is caught
downstream (push rejection, conformance, the next rebuild); a stale read is
caught by nothing and leaves as a cited answer the person acts on.

That gap has bitten once on record: a session pulled at its start, worked for
several turns, then read two wiki notes from a three-day-old clone and reported
one of them as citing the wrong source. An upstream pass had already fixed
exactly that two days earlier, so the finding was wrong when it was given, and
the clone's own internal consistency could not reveal it. The push rejection
that followed was the late signal; this script is the early one.

Exit 0 = current, or the remote could not be reached (offline work is allowed,
but it is reported, because "unverified" and "current" are different claims).
Exit 1 = behind, so pull before writing.

USAGE:
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_freshness.py" .
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_freshness.py" . --branch main
  python3 "${CLAUDE_PLUGIN_ROOT}/scripts/check_freshness.py" . --hook   # JSON, for the hook

`--hook` emits the Claude Code UserPromptSubmit envelope instead of plain text,
so the result is injected as context at the top of every turn rather than
depending on the session remembering to ask. Exit stays 0 in hook mode: being
behind is something to tell the turn about, not a reason to kill it.
"""
import json, os, subprocess, sys, time

CACHE_NAME = "augment-freshness.json"
CACHE_SECONDS = 120

ROOT = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "."
BRANCH = "main"
if "--branch" in sys.argv:
    BRANCH = sys.argv[sys.argv.index("--branch") + 1]
HOOK = "--hook" in sys.argv
# In hook mode, a session opened on another project still owes the check for the
# vault it reaches through the plugin's vault_path setting (rules/surfaces.md).
_SETTING = os.environ.get("CLAUDE_PLUGIN_OPTION_VAULT_PATH", "").strip()
if HOOK and _SETTING and not _SETTING.startswith("${") and not any(
        os.path.exists(os.path.join(ROOT, p)) for p in ("augment_wiki/config.yaml", "_augment/config.yaml")):
    ROOT = os.path.abspath(os.path.expanduser(_SETTING))


def in_vault(root):
    """True where `root` is an augment vault, by its marker file.

    A plugin-shipped hook fires in every project where the plugin is enabled, so
    each entry point checks for the marker and exits silently when it is absent.
    Without this the freshness hook would fetch in unrelated repositories and the
    register hook would fire in projects that have no wiki. Both layouts are
    accepted while a vault migrates from the older one.
    """
    return any(os.path.exists(os.path.join(root, p)) for p in
               ("augment_wiki/config.yaml", "_augment/config.yaml"))


def git(*args, timeout=60):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout)


def emit(text, code, state=""):
    """Plain text for a human or a script; the hook envelope for the harness.

    In hook mode a result that is just "current" prints nothing: the per-prompt
    line told the model what it can assume anyway, and cost tokens every turn."""
    if HOOK:
        if state == "current":
            return 0
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": text}}))
        return 0
    print(text)
    return code


def cache_path():
    """`.git/augment-freshness.json`, never in the tracked tree, or None."""
    try:
        r = git("rev-parse", "--git-dir", timeout=10)
    except (subprocess.SubprocessError, OSError):
        return None
    d = (r.stdout or "").strip()
    if r.returncode != 0 or not d:
        return None
    return os.path.join(ROOT, d, CACHE_NAME)  # join keeps an absolute `d` as is


def head_key():
    """[HEAD sha, branch name]: a cache for another commit or branch is not reused."""
    try:
        r = git("rev-parse", "HEAD", "--abbrev-ref", "HEAD", timeout=10)
    except (subprocess.SubprocessError, OSError):
        return []
    return r.stdout.split() if r.returncode == 0 else []


def read_cache(path, key):
    """The cached result when it is for this vault path and HEAD and under CACHE_SECONDS old."""
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
        if (c.get("vault") == os.path.abspath(ROOT) and c.get("key") == key
                and 0 <= time.time() - float(c["checked"]) < CACHE_SECONDS):
            return c
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def write_cache(path, key, state, detail, code=0):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"checked": time.time(), "state": state, "detail": detail, "code": code,
                       "vault": os.path.abspath(ROOT), "key": key}, f)
    except OSError:
        pass


def check():
    """(state, text, exit code) from a real fetch."""
    # Fetch rather than pull: this script reports, it never changes the tree.
    # Deciding to merge is the session's, and a pull here would rewrite the
    # working copy out from under whatever is mid-edit.
    try:
        fetched = git("fetch", "origin", BRANCH, "--quiet")
    except subprocess.TimeoutExpired:
        return ("unverified", "FRESHNESS: could not reach origin (timeout). "
                "Working offline against an UNVERIFIED base.", 0)
    if fetched.returncode != 0:
        err = (fetched.stderr or "").strip().splitlines()
        return ("unverified", f"FRESHNESS: could not reach origin "
                f"({err[-1] if err else 'fetch failed'}). "
                f"Working offline against an UNVERIFIED base.", 0)

    behind = git("rev-list", "--count", "HEAD..FETCH_HEAD").stdout.strip()
    ahead = git("rev-list", "--count", "FETCH_HEAD..HEAD").stdout.strip()
    behind = int(behind) if behind.isdigit() else 0
    ahead = int(ahead) if ahead.isdigit() else 0
    pull = f"git pull --no-rebase origin {BRANCH}"

    if behind:
        # Name the files, because "3 commits behind" does not tell a session
        # whether the drift touches what it is about to read or write.
        # splitlines, not split: this archive is full of filenames with spaces.
        names = [n for n in git("diff", "--name-only",
                                "HEAD..FETCH_HEAD").stdout.splitlines() if n.strip()]
        head = f"FRESHNESS: BEHIND origin/{BRANCH} by {behind} commit(s)" + (f", ahead by {ahead}" if ahead else "")
        if HOOK:
            # One line per prompt: a few names, then the count of the rest.
            more = f", +{len(names) - 3} more" if len(names) > 3 else ""
            files = f" ({'; '.join(names[:3])}{more})" if names else ""
            return ("behind", f"{head}{files}. Pull before reading or writing the vault: {pull}", 1)
        shown = "\n".join(f"  ~ {n}" for n in names[:20])
        if len(names) > 20:
            shown += f"\n  ~ (+{len(names) - 20} more)"
        return ("behind", head + "\n" + shown + f"\nPull before reading or writing the vault: {pull}", 1)

    if ahead:
        return ("ahead", f"FRESHNESS: current with origin/{BRANCH} (ahead by {ahead}, unpushed)", 0)
    return ("current", f"FRESHNESS: current with origin/{BRANCH}", 0)


def main():
    if not in_vault(ROOT):
        return 0
    path = key = None
    # The hook is a backstop; the binding check is the explicit, uncached run
    # (without --hook) a task makes before it reads or writes the vault.
    if HOOK:
        # Every prompt asks; the network is asked at most once per CACHE_SECONDS.
        path, key = cache_path(), head_key()
        hit = read_cache(path, key) if path and key else None
        if hit:
            # The cached result exits as the fetch that made it did (behind is 1), not always 0.
            state = hit.get("state", "")
            return emit(hit["detail"], hit.get("code", 1 if state == "behind" else 0), state)
    state, text, code = check()
    if path and key:
        write_cache(path, key, state, text, code)
    return emit(text, code, state)


if __name__ == "__main__":
    sys.exit(main())
