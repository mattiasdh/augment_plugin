"""vault_query.py: the Python twin of the connector's vault_search, pinned by a shared fixture."""
import json
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import pytest

import vault_query as V

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "vault_query.py"
FIX = ROOT / "tests" / "fixtures" / "search"
DEMO = "notes/10_PROJECTS/999 Demo"


@pytest.fixture
def vault(tmp_path):
    (tmp_path / "augment_wiki").mkdir()
    shutil.copy(FIX / "search.json", tmp_path / "augment_wiki" / "search.json")
    return str(tmp_path)


def ids(hits):
    return [h["id"] for h in hits]


def test_parity_with_fixture_queries(vault):
    cases = json.loads((FIX / "queries.json").read_text(encoding="utf-8"))
    assert len(cases) >= 10
    for c in cases:
        # The connector side runs with sources:false; the fixture pins the notes.
        got = [{"id": h["id"], "score": h["score"]} for h in V.query(vault, c["query"], limit=100, sources=False)]
        assert got == c["hits"], c["query"]


def test_parity_with_fixture_queries_with_sources_on(vault):
    """Notes and sources in one list, as the connector's vault_search (sources on) orders them."""
    cases = json.loads((FIX / "queries-with-sources.json").read_text(encoding="utf-8"))
    assert len(cases) >= 6 and any(h["type"] == "source" for c in cases for h in c["hits"])
    for c in cases:
        got = [{"id": h["id"], "score": h["score"], "type": "source" if h["type"] == "source" else "note"}
               for h in V.query(vault, c["query"], limit=100)]
        assert got == c["hits"], c["query"]


def test_a_source_row_prints_as_the_connector_prints_it(vault):
    out = run(vault, "tender").stdout.splitlines()
    assert out[-1] == "  1  notes/40_LIBRARY/Tender documents.md  [source, cited by 1 note(s)]"
    assert "      cited by" not in "\n".join(out)                 # no title or summary line under a source


def test_accented_and_nfd_queries_match(vault):
    nfc = unicodedata.normalize("NFC", "métré")
    nfd = unicodedata.normalize("NFD", "métré")
    assert nfc != nfd
    a, b = V.query(vault, nfc), V.query(vault, nfd)
    assert ids(a) == ids(b) == ["augment_wiki/concept/quantity-takeoff-method.md"]
    assert ids(V.query(vault, "reemploi")) == ids(V.query(vault, "réemploi")) == ["augment_wiki/concept/material-reuse-channels.md"]


def test_type_and_status_filters(vault):
    got = V.query(vault, "takeoff", type_="concept")
    assert got and all(h["type"] == "concept" for h in got)
    assert ids(V.query(vault, "takeoff", status="superseded")) == ["augment_wiki/concept/takeoff-software-notes.md"]
    assert ids(V.query(vault, "takeoff", status="#superseded")) == ids(V.query(vault, "takeoff", status="superseded"))
    assert ids(V.query(vault, "demo", type_="entity", status="#stale")) == ["augment_wiki/entity/demo-hall-contractor.md"]
    # A direct hit under the filters is never replaced by the widened search.
    assert V.search(vault, "demo", type_="entity")[1] == ""
    # Sources are a type of their own: the paths whose words match.
    src = V.query(vault, "tender", type_="source")
    assert [h["id"] for h in src] == ["notes/40_LIBRARY/Tender documents.md"]
    assert src[0]["type"] == "source"


def test_source_filter_finds_project_notes(vault):
    # Title words reach the project's notes through the filter on what they cite.
    got = V.query(vault, "demo hall", source=DEMO, sources=False)
    assert ids(got) == ["augment_wiki/entity/demo-hall-contractor.md", "augment_wiki/entity/demo-hall-renovation.md"]
    assert ids(V.query(vault, "demo hall", source="999 demo", sources=False)) == ids(got)
    assert ids(V.query(vault, "demo", source="notes/40_LIBRARY")) == []
    # A word only a cited source's path carries: no note holds it, the widening finds the note.
    only, note = V.search(vault, "brief", source=DEMO)
    assert ids(only) == ["augment_wiki/entity/demo-hall-renovation.md", f"{DEMO}/Brief.md"]
    assert "source" in note
    assert V.query(vault, "brief") == V.query(vault, "brief", source=DEMO)
    assert V.query(vault, "brief", source="notes/40_LIBRARY") == []


def test_wrong_type_widens_to_other_types(vault):
    hits, note = V.search(vault, "warranty", type_="theme")
    assert ids(hits) == ["augment_wiki/tension/reuse-versus-warranty.md"]
    assert "theme" in note


def test_zero_hits_widens_then_says_none(vault):
    r = run(vault, "xyzzy plugh")
    assert r.returncode == 0
    assert "nothing in the wiki" in r.stdout
    assert V.query(vault, "xyzzy plugh") == []
    j = run(vault, "xyzzy plugh", "--json")
    assert json.loads(j.stdout) == []
    wide = run(vault, "brief", "--type", "theme")
    assert "Demo hall renovation project" in wide.stdout and "sources they cite" in wide.stdout


def test_unsearchable_query_and_missing_index_are_refused(vault, tmp_path):
    r = run(vault, "the of and")
    assert r.returncode != 0 and "no searchable words" in (r.stderr + r.stdout)
    empty = tmp_path / "empty"
    empty.mkdir()
    r = run(str(empty), "takeoff")
    assert r.returncode != 0 and "gen_search.py" in (r.stderr + r.stdout)


def test_usage_annotates_never_reorders(vault):
    hits = V.query(vault, "takeoff volumes", sources=False)
    assert [h["score"] for h in hits] == [6, 6, 4]
    assert hits[0]["used"] == "2026-11-20"           # area-versus-volume
    assert hits[2]["used"] == "never"                # recording is on, this note was not used
    text = run(vault, "takeoff volumes", "--type", "concept").stdout
    assert "(last used 2026-11-20)" in text and "(not used since usage recording began)" in text


def test_limit_counts_the_rest(vault):
    out = run(vault, "takeoff", "--type", "concept", "--limit", "1").stdout
    assert "... 2 more; narrow the query" in out
    assert len(V.query(vault, "takeoff", limit=2)) == 2
    assert V.LIMIT == 12


def test_help_prints_the_docstring():
    r = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "vault_search" in r.stdout


def test_cli_json_shape(vault):
    r = run(vault, "takeoff volumes", "--json", "--limit", "2")
    assert r.returncode == 0, r.stderr
    hits = json.loads(r.stdout)
    assert len(hits) == 2
    assert set(hits[0]) == {"id", "title", "type", "kind", "status", "score", "used", "summary"}
    assert hits[0] == {"id": "augment_wiki/concept/area-versus-volume.md", "title": "Area versus volume takeoff",
                       "type": "concept", "kind": "method", "status": "#current", "score": 6, "used": "2026-11-20",
                       "summary": "Volumes need thickness, areas need only a boundary."}


def _with_orphan(vault):
    """A source no note cites, whose path words are found nowhere else."""
    p = Path(vault) / "augment_wiki" / "search.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["sources"].append({"id": "notes/40_LIBRARY/Zebra census.md", "cited_by": [], "t": ["40_library", "census", "library", "note", "zebra"], "n": ["census", "zebra"]})
    p.write_text(json.dumps(d), encoding="utf-8")


def test_default_output_lists_matching_sources_with_the_notes(vault):
    hits, note = V.search(vault, "tender")
    assert note == ""
    assert ids(hits) == ["augment_wiki/concept/bill-of-quantities-layout.md", "augment_wiki/entity/demo-hall-contractor.md",
                         "notes/40_LIBRARY/Tender documents.md"]
    assert hits[-1]["type"] == "source" and "cited by 1 note(s)" in hits[-1]["summary"]
    # A note-type or status filter asks for notes only.
    assert ids(V.query(vault, "tender", type_="concept")) == ["augment_wiki/concept/bill-of-quantities-layout.md"]
    assert all(h["type"] != "source" for h in V.query(vault, "takeoff", status="superseded"))
    out = run(vault, "tender").stdout
    assert "notes/40_LIBRARY/Tender documents.md  [source" in out
    # The connector's own parity fixtures run without sources.
    assert ids(V.query(vault, "tender", sources=False)) == ids(hits)[:2]


def test_uncited_matching_source_survives_the_widening(vault):
    _with_orphan(vault)
    only, note = V.search(vault, "zebra")
    assert ids(only) == ["notes/40_LIBRARY/Zebra census.md"] and note == ""
    wide, note = V.search(vault, "zebra", type_="theme")
    assert ids(wide) == ["notes/40_LIBRARY/Zebra census.md"]
    assert "theme" in note
    assert "Zebra census" in run(vault, "zebra", "--type", "theme").stdout
    assert "nothing in the wiki" in run(vault, "zebra", "--type", "theme", "--status", "current").stdout


def test_type_source_with_zero_hits_widens_like_any_other_type(vault):
    hits, note = V.search(vault, "warranty", type_="source")
    assert ids(hits) == ["augment_wiki/tension/reuse-versus-warranty.md"]
    assert "source" in note and "other types" in note
    out = run(vault, "warranty", "--type", "source").stdout
    assert "reuse-versus-warranty" in out and "nothing of type source" in out
    assert "nothing in the wiki" in run(vault, "xyzzy", "--type", "source").stdout


def run(vault, *args):
    return subprocess.run([sys.executable, str(SCRIPT), vault, *args], capture_output=True, text=True)
