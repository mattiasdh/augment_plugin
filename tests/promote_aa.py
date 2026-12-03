"""A synthetic aa clone for the promotion tests: a bare origin and a working clone on `main`.

No aa content: the domains are aa's folder names, every card and project below is invented.
`make_aa(tmp_path)` returns an `Aa` whose `clone` has `origin/main`, so blob ids
(`git rev-parse origin/main:<path>`), `git fetch`, a colleague's pushed edit and an open
merge-request branch can all be simulated without a network.
"""
import subprocess
from pathlib import Path

DOMAINS = ("00_system", "10_projects", "20_comm", "30_assets", "40_library", "50_office")

CARD_PATH = "aa_memory/30_assets/35_software-tools/sample-spreadsheet-layout.md"
PROJECT_DIR = "aa_memory/10_projects/P-2026-01_Sample-Pavilion"
PROJECT_PATH = PROJECT_DIR + "/PROJECT.md"


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                          text=True).stdout


def _config(repo):
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "commit.gpgsign", "false")


def card(title="Sample spreadsheet layout", summary="Column order for a sample cost sheet.",
         body="Columns run code, description, unit, quantity.", state="active", origin=None,
         superseded_by=""):
    lines = ["---", f"title: {title}", f"summary: {summary}", "jd: 35.01",
             "keywords: [spreadsheet, rekenblad, tableur]", "updated: 2026-11-24",
             "basis: invented meeting, 2026-11-20, a partner", f"state: {state}",
             f"superseded_by: {superseded_by}"]
    if origin:
        lines.append(f"origin: {origin}")
    lines += ["---", f"# {title}", "", body, ""]
    return "\n".join(lines)


def project(decisions=()):
    lines = ["---", "title: Sample pavilion", "summary: An invented pavilion.", "jd: 11.01",
             "keywords: [pavilion, paviljoen, pavillon]", "updated: 2026-11-24",
             "basis: invented brief, 2026-11-01", "state: active", "superseded_by: ", "---",
             "# Sample pavilion", "", "## Recent decisions"]
    lines += [f"- {d}" for d in decisions] + [""]
    return "\n".join(lines)


class Aa:
    def __init__(self, root):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        self.origin = root / "aa.git"
        self.clone = root / "aa"
        self._other = root / "aa-colleague"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(root, "clone", "-q", str(self.origin), str(self.clone))
        _config(self.clone)
        git(self.clone, "checkout", "-q", "-B", "main")
        for d in DOMAINS:
            self.write(f"aa_memory/{d}/INDEX.md", f"# {d}\n")
        self.write(CARD_PATH, card())
        self.write(PROJECT_PATH, project())
        self.commit_push("initial")

    def write(self, rel, text, repo=None):
        p = Path(repo or self.clone) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def commit_push(self, message="change", repo=None, branch="main"):
        repo = repo or self.clone
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", message)
        git(repo, "push", "-q", "origin", f"HEAD:{branch}")
        git(repo, "fetch", "-q", "origin")

    def blob(self, rel):
        """The blob id of `rel` on origin/main as the clone last fetched it."""
        return git(self.clone, "rev-parse", f"origin/main:{rel}").strip()

    def remove(self, rel):
        git(self.clone, "rm", "-q", rel)
        self.commit_push(f"remove {rel}")

    def colleague_edit(self, rel, text):
        """Someone else's merged edit: pushed from another clone; ours does not see it until a fetch."""
        if not self._other.exists():
            git(self.origin.parent, "clone", "-q", str(self.origin), str(self._other))
            _config(self._other)
        git(self._other, "pull", "-q", "origin", "main")
        self.write(rel, text, repo=self._other)
        git(self._other, "add", "-A")
        git(self._other, "commit", "-q", "-m", "colleague edit")
        git(self._other, "push", "-q", "origin", "HEAD:main")

    def open_mr_branch(self, branch, rel, text):
        """A pushed promotion branch (an open MR), main left as it was."""
        git(self.clone, "checkout", "-q", "-b", branch, "origin/main")
        self.write(rel, text)
        self.commit_push(f"promote {rel}", branch=branch)
        git(self.clone, "checkout", "-q", "main")
        return git(self.clone, "rev-parse", f"origin/{branch}:{rel}").strip()


def make_aa(tmp_path):
    return Aa(tmp_path)
