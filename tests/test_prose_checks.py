"""The prose checks: release_check's typography sweep and conformance's cleft advisory.

Every sentence here is invented for the test; the repository is public.
"""
import subprocess
import sys

import release_check as rc
from conftest import SCRIPTS, SOURCE_ID


def kinds(lines, lang=None):
    return [f.split(": ", 1)[1] for f in rc.typography(lines, lang)]


def test_unpaired_en_dash_flagged_ranges_and_pairs_kept():
    assert any("unpaired en dash" in k for k in kinds(["The shell stays – the services go."]))
    assert kinds(["Built 2019–2021, pages 3 – 5."]) == []
    assert kinds(["The shell – the older part – stays."]) == []


def test_spaced_hyphen_flagged_compounds_ranges_norms_lists_kept():
    assert any("hyphen spaced" in k for k in kinds(["The roof - the weak point - is redone."]))
    clean = ["- a list item", "A well-known detail to NBN EN 1991-1-4.", "For 10 - 20 years.",
             "| a | - |"]
    assert kinds(clean) == []


def test_number_unit_needs_non_breaking_space():
    assert any("number and unit" in k for k in kinds(["A floor of 1.000 m² here."]))
    assert any("number and unit" in k for k in kinds(["It reaches 40 %."]))
    assert kinds(["A floor of 1.000 m² here, 2 l'école, 3 maanden."]) == []


def test_french_spacing_only_when_marked_french():
    line = ["Quel est le débit? Voir https://example.org à 14:30."]
    assert any("; : ? !" in k for k in kinds(line, "fr"))
    assert kinds(line, None) == [] and kinds(line, "en") == []
    assert kinds(["Quel est le débit ? Note : rien.", "[^1]: Une source."], "fr") == []


def test_doc_language_reads_frontmatter_only():
    assert rc.doc_language("---\nlang: fr-BE\n---\nTexte.") == "fr"
    assert rc.doc_language("---\nlanguage: \"nl\"\n---\n") == "nl"
    assert rc.doc_language("lang: fr\nNo frontmatter.") is None


def test_fenced_code_and_inline_code_skipped():
    assert kinds(["```", "a - b – c 5 m", "```", "Use `a - b` here."]) == []


def test_check_reports_line_numbers_from_body(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text("---\nlang: fr\n---\nUne phrase - avec tiret.\n", encoding="utf-8")
    assert rc.check(str(f), None) == ["line 1: hyphen spaced as a dash (WRITE_FLOW §2)"]


def conformance(vault):
    r = subprocess.run([sys.executable, str(SCRIPTS / "conformance.py"), str(vault)],
                       capture_output=True, text=True)
    return r.stdout + r.stderr


def assisted(vault, body):
    (vault / SOURCE_ID).write_text(
        "---\nassisted_by: augment/claude-code\n---\n# Sample source\n\n" + body, encoding="utf-8")


def test_weight_pointers_raise_the_cleft_advisory(tmp_vault):
    assisted(tmp_vault, "On ne sait rien. Voilà le vrai sujet.\n\n"
                        "De ventilatie ontbreekt. Dat is de kern.\n\nDaar zit het probleem.\n\n"
                        "Rien n'est mesuré. Là est la difficulté.\n")
    out = conformance(tmp_vault)
    line = next(l for l in out.splitlines() if "weight pointer" in l)
    for form in ("voilà le vrai sujet", "dat is de kern", "daar zit het probleem",
                 "là est la"):
        assert form in line, line


def test_predication_and_mechanism_stay_clear(tmp_vault):
    assisted(tmp_vault, "De klassen zijn hoog. Dat verklaart de scheurvorming.\n\n"
                        "Dit is de kern van het gebouw. Celui-là est le plus ancien.\n")
    assert "weight pointer" not in conformance(tmp_vault)
