"""promote_check.py: the pattern floor of the pre-MR content check (design §5, decision 14)."""
import json
import sys
from pathlib import Path

import pytest

import promote_check

FX = Path(__file__).parent / "fixtures" / "promote" / "check"


def classes_by_line(findings):
    out = {}
    for f in findings:
        out.setdefault(f["line"], set()).add(f["cls"])
    return out


def check_text(tmp_path, text, **kw):
    p = tmp_path / "card.md"
    p.write_text(text, encoding="utf-8")
    return promote_check.check([str(p)], **kw)


def test_clean_fixture_has_no_findings():
    assert promote_check.check([str(FX / "clean.md")]) == []


@pytest.mark.parametrize("name, expected", [
    ("flags_nl.md", {2: {"email"}, 3: {"phone"}, 4: {"iban"}, 5: {"address"}, 6: {"national-id"},
                     7: {"birth-date"}, 8: {"amount"}, 9: {"dispute"}, 10: {"opinion"}, 11: {"opinion"}}),
    ("flags_fr.md", {2: {"email"}, 3: {"phone"}, 4: {"iban"}, 5: {"address"},
                     6: {"birth-date", "national-id"}, 7: {"amount"}, 8: {"dispute"}, 9: {"opinion"}}),
    ("flags_en.md", {2: {"email"}, 3: {"phone"}, 4: {"iban"}, 5: {"address"},
                     6: {"birth-date", "national-id"}, 7: {"amount"}, 8: {"dispute"},
                     9: {"opinion"}, 10: {"person-name"}}),
])
def test_each_class_found_per_language(name, expected):
    found = classes_by_line(promote_check.check([str(FX / name)]))
    for line, cls in expected.items():
        assert cls <= found.get(line, set()), (line, cls, found)
    assert set(found) <= set(expected), found


def test_all_phone_shapes_found_on_one_line():
    f = [x for x in promote_check.check([str(FX / "flags_nl.md")]) if x["cls"] == "phone"]
    assert {x["text"] for x in f} == {"+32 2 123 45 67", "02/123.45.67", "0471 12 34 56"}


def test_bic_flagged_with_iban_class():
    f = [x for x in promote_check.check([str(FX / "flags_fr.md")]) if x["line"] == 4]
    assert {x["text"] for x in f} == {"BE68 5390 0754 7034", "GEBABEBB"}


@pytest.mark.parametrize("text", [
    "De vloer is 1.000 m² groot.",
    "Wand van 2,5 m² en 21.094 m².",
    "Volume 1.250 m³, prijs-schaal 1.000.000.",
    "Datum 2026-11-24 en 24/11/2026 en 01/12/2026 en 01.12.2026.",
    "Bouwdelen 21_Me, 32_Pi_07, 43_FS_NN.",
    "Zie NBN S 21-208-1 en NBN EN 1992-1-1.",
    "Hoek 0,5 graden, tolerantie 0.25 mm.",
])
def test_office_formats_are_not_phones(tmp_path, text):
    assert check_text(tmp_path, text + "\n") == []


@pytest.mark.parametrize("text", [
    "Les honoraires sont présentés par phase.",
    "De erelonen volgen de fasering; the fees follow the phases.",
    "Een dagprijs wordt apart vermeld.",
    "Fee tables show the layout of the rates.",
    "Voorbeeldbouw is the client of this project.",
    "Het project meet 12 % minder dan gepland.",
])
def test_fee_vocabulary_alone_or_name_alone_not_flagged(tmp_path, text):
    assert check_text(tmp_path, text + "\n") == []


@pytest.mark.parametrize("text", [
    "De erelonen voor Voorbeeldbouw zijn 12 % van de bouwkost.",
    "Les honoraires de Exemplebouw: 85 €/h.",
    "Fees for Examplebuild stand at 45 €/m².",
    "Dagprijs bij Voorbeeldbouw: 650 EUR.",
    "Voor het project Zonnedael rekenen we 25 k€.",
    "Examplebuild paid 1,2 M€ in fees.",
])
def test_amount_next_to_a_name_flagged(tmp_path, text):
    cls = [f["cls"] for f in check_text(tmp_path, text + "\n")]
    assert "amount" in cls, text


def test_amount_in_another_sentence_not_flagged(tmp_path):
    f = check_text(tmp_path, "Voorbeeldbouw is the client. The default rate is 12 % of the cost.\n")
    assert f == []


@pytest.mark.parametrize("word", ["litige", "geschil", "dispute", "mise en demeure", "ingebrekestelling",
                                  "réclamation", "claim", "avocat", "advocaat", "lawyer"])
def test_dispute_vocabulary(tmp_path, word):
    f = check_text(tmp_path, f"Er is een {word} gemeld.\n")
    assert [x["cls"] for x in f] == ["dispute"]


@pytest.mark.parametrize("text", [
    "Peeters vindt dat het te zwaar is.",
    "Volgens Janssens is het te krap.",
    "Selon Dupont, le mur est trop épais.",
    "L'architecte Dupont estime que c'est trop.",
    "Smith thinks it is heavy.",
    "According to Jones it is late.",
])
def test_opinion_markers_with_a_name(tmp_path, text):
    assert "opinion" in [f["cls"] for f in check_text(tmp_path, text + "\n")], text


@pytest.mark.parametrize("text", [
    "Volgens het bestek geldt dit.",
    "According to the specification this holds.",
    "Selon le cahier des charges, oui.",
    "Volgens NBN S 21-208-1 geldt dit.",
    "He thinks so and it vindt plaats.",
])
def test_opinion_markers_without_a_name_not_flagged(tmp_path, text):
    assert check_text(tmp_path, text + "\n") == []


def test_frontmatter_basis_and_origin_are_checked():
    found = promote_check.check([str(FX / "frontmatter.md")])
    by_line = classes_by_line(found)
    assert {"email", "person-name"} <= by_line[3]
    assert by_line[4] == {"phone"}
    assert 2 not in by_line and 1 not in by_line


def test_capitalised_pair_flagged_as_person_name(tmp_path):
    f = check_text(tmp_path, "Besloten door Jan Peeters in de vergadering.\n")
    assert [(x["cls"], x["text"]) for x in f] == [("person-name", "Jan Peeters")]


def test_known_person_names_from_argument(tmp_path):
    f = check_text(tmp_path, "besloten door sam devos in de vergadering, en Sam Devos tekende.\n",
                   person_names=["Sam Devos"])
    assert [x["text"] for x in f] == ["Sam Devos"]
    assert f[0]["cls"] == "person-name"


def test_findings_carry_file_line_text_why(tmp_path):
    f = check_text(tmp_path, "ok\nMail a@b.be\n")
    assert len(f) == 1
    assert set(f[0]) == {"file", "line", "cls", "text", "why"}
    assert f[0]["line"] == 2 and f[0]["text"] == "a@b.be" and f[0]["file"].endswith("card.md") and f[0]["why"]


def vault_with_people(tmp_path):
    ent = tmp_path / "augment_wiki" / "entity"
    ent.mkdir(parents=True)
    (ent / "sam-devos.md").write_text(
        '---\ntype: "[[entity]]"\nkind: "[[person]]"\nstatus: "#current"\naliases:\n  - S. Devos\n---\n'
        "# Sam Devos\n\nA fictional contact.\n", encoding="utf-8")
    (ent / "voorbeeldbouw.md").write_text(
        '---\ntype: "[[entity]]"\nkind: "[[organisation]]"\n---\n# Voorbeeldbouw\n', encoding="utf-8")
    return tmp_path


def test_person_names_from_vault_entities(tmp_path):
    names = promote_check.vault_person_names(vault_with_people(tmp_path))
    assert "Sam Devos" in names and "S. Devos" in names and "Voorbeeldbouw" not in names


def test_cli_with_vault_json(tmp_path, capsys, monkeypatch):
    vault = vault_with_people(tmp_path)
    card = tmp_path / "card.md"
    card.write_text("Sam Devos was there.\nWrite a@b.be\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["promote_check.py", str(card), "--vault", str(vault), "--json"])
    with pytest.raises(SystemExit) as e:
        promote_check.main()
    assert e.value.code == 0
    out = json.loads(capsys.readouterr().out)
    assert [(f["line"], f["cls"]) for f in out] == [(1, "person-name"), (2, "email")]


def test_cli_text_output_and_exit_zero_when_flagged(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["promote_check.py", str(FX / "flags_en.md")])
    with pytest.raises(SystemExit) as e:
        promote_check.main()
    assert e.value.code == 0
    assert "email" in capsys.readouterr().out


def test_cli_help(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["promote_check.py", "--help"])
    with pytest.raises(SystemExit) as e:
        promote_check.main()
    assert e.value.code == 0


def test_cli_without_files_is_usage_error(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["promote_check.py"])
    with pytest.raises(SystemExit) as e:
        promote_check.main()
    assert e.value.code == 2


# ---- review fixes: false negatives ----

@pytest.mark.parametrize("text,cls", [
    ("## Overleg met Jan Peeters", "person-name"),
    ("# Jan Peeters", "person-name"),
    ("Bereikbaar via T.0475 12 34 56.", "phone"),
    ("tel: 0475 12 34 56", "phone"),
    ("Tel.0475123456", "phone"),
    ("Ereloon 7 procent voor Voorbeeldbouw.", "amount"),
    ("Les honoraires: 7 pour cent pour Dupont.", "amount"),
    ("Fee 7 percent for Acme.", "amount"),
    ("De klant betaalt 5.000 euro voor de studie.", "amount"),
    ("Le maître d'ouvrage paie 5.000 € par phase.", "amount"),
    ("De opdrachtgever betaalt 1.200 EUR per maand.", "amount"),
    ("De bouwheer legt € 3.000 in.", "amount"),
    ("The client pays 400 euros per visit.", "amount"),
    ("Kantoor op de Grote Markt 7, Brugge.", "address"),
    ("Afspraak in de kerkstraat 12.", "address"),
    ("221B Baker Street", "address"),
    ("Baker Street 221", "address"),
    ("Werf aan de Oude Markt 13", "address"),
    ("Siège: Boulevard Anspach 1", "address"),
])
def test_false_negatives_now_flagged(tmp_path, text, cls):
    found = {f["cls"] for f in check_text(tmp_path, text + "\n")}
    assert cls in found, (text, found)


@pytest.mark.parametrize("text", [
    "# Cijfers en codes",
    "## Fee table layout",
    "De klant krijgt de tabel per fase.",
    "Het project meet 12 procent minder dan gepland.",
    "Versie 1.0475 van het bestand.",
])
def test_review_fixes_stay_quiet(tmp_path, text):
    assert check_text(tmp_path, text + "\n") == []
