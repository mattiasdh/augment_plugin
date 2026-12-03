#!/usr/bin/env python3
"""Re-assert WRITE_FLOW's mechanical register on a prose-shaped prompt.

WRITE_FLOW §0 binds every piece of prose the model writes, chat replies
included where prose is the deliverable, not only what lands in the vault.
Nothing about that scope survives context compaction on its own: the register
was live at the start of a session and still drifted mid-session once nothing
re-asserted it. `/taste anchor` names the same limit in its own SKILL.md
("persistence is best-effort... until context is compacted") rather than
solving it.

The one thing that survives compaction is a hook, which the harness runs outside the context.
`check_freshness.py` already does this for freshness; this does it for the
register, but only on turns that look prose-shaped, so it costs nothing on
the many turns where no prose deliverable is being asked for.

Reads the UserPromptSubmit envelope on stdin (`{"prompt": "..."}`) and, only
if the prompt matches a drafting-shaped trigger, emits the mechanical rules
from WRITE_FLOW §2 as additionalContext. Silent otherwise: emits nothing and
exits 0, so a non-matching turn costs nothing beyond the regex.

    python3 "${CLAUDE_PLUGIN_ROOT}/scripts/write_flow_register.py" --hook

It fires once per session (a marker in the temp directory, keyed by the hook's
`session_id`, else the parent PID), which is enough while the rules sit in context;
a SessionStart with source `compact` runs it with `--reset` to clear the marker, so
the reminder fires once more after the rules were compacted away.

The trigger list is deliberately narrow and mechanical, not a judgment call:
false negatives (an unusual phrasing that slips past) are the accepted
failure mode, in exchange for firing on no turn that plainly doesn't need it.
"""
import os, json, re, sys, tempfile

HOOK = "--hook" in sys.argv

TRIGGER = re.compile(
    r"\b("
    r"write|draft|rewrite|redraft|compose|"
    r"r[ée]dige[rz]?|r[ée][ée]cri[rt]|"
    r"schrijf|herschrijf|opstel(len)?|"
    r"chapter|section|chapitre|hoofdstuk|paragraph|paragraphe|"
    r"callout|footnote|"
    r"email|e-mail|mail|letter|memo|report|rapport|"
    r"summary|synthèse|samenvatting"
    r")\b",
    re.IGNORECASE,
)

REGISTER = (
    "WRITE_FLOW register (applies only where THIS reply's own prose is a "
    "deliverable, a drafted chapter, email, summary, callout, not routine "
    "conversational replies): flowing paragraphs, never hard-wrapped. No em "
    "dashes, no middle dots; en dashes only for ranges or a paired aside. One "
    "bolded claim per section, never for emphasis. Cut on sight: colon reveals, "
    "faux-insight openers (\"what most people miss\"), importance puffery, "
    "profound closing lines, summary-recap endings, synonym cycling, "
    "superficial -ing analysis. Never claim the artefact's own quality "
    "(\"this analysis shows...\", \"as demonstrated above...\")."
)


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


def state_file(payload):
    """The once-per-session marker: keyed by the hook's session_id, else the parent PID
    (the Claude process, the same for every hook of one session)."""
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(payload.get("session_id") or "")) or str(os.getppid())
    return os.path.join(tempfile.gettempdir(), f"augment-writeflow-{sid}")


def main():
    reset = "--reset" in sys.argv
    if not reset and not in_vault(os.environ.get("CLAUDE_PROJECT_DIR", ".")):
        return 0
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            payload = {}
    except (json.JSONDecodeError, ValueError):
        payload = {}
    state = state_file(payload)

    if reset:
        # SessionStart: a compaction drops the register from context, so it may fire once more.
        if payload.get("source") == "compact":
            try:
                os.remove(state)
            except OSError:
                pass
        return 0

    if not TRIGGER.search(str(payload.get("prompt", ""))) or os.path.exists(state):
        return 0
    try:
        with open(state, "w") as f:
            f.write("1")
    except OSError:
        pass

    if HOOK:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit", "additionalContext": REGISTER}}))
    else:
        print(REGISTER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
