#!/usr/bin/env python3
"""The pattern floor of the pre-MR content check for promotion to aa (design §5, decision 14).

    promote_check.py <file...> [--vault V] [--json]

Reads every line of each drafted aa file, frontmatter included (`basis` and `origin` too),
and flags what may not belong in the office memory: e-mail addresses, phone numbers,
IBAN/BIC, postal addresses, national register numbers, dates of birth, amounts or rates
next to a client, project or firm name (fee vocabulary alone is not flagged), dispute
vocabulary, names of people (those the vault knows as person entities, and capitalised
name pairs) and third-party opinion markers next to a name. Office number formats
(1.000, 2,5 m², 21.094 m²), dates, SfB codes and norm references are never read as phones.

With `--vault`, person names come from the vault's `augment_wiki/entity/*.md` notes of
kind person (title and aliases). Output is one line per finding, `file:line [class] text
(why)`, or a JSON list of {file, line, cls, text, why} with `--json`. It flags, it does not
decide: the exit status is 0 whatever was found (2 for a usage error). The skill reads the
drafted files itself for what patterns cannot see; this is the testable floor.
Limits are listed in the comments of the pattern section.
"""
import _cli
import glob
import json
import os
import re
import sys

# ---- patterns ---------------------------------------------------------------------------
# Known limits (flags only, so a miss costs more than a false alarm):
# - a capitalised word that is the first of its sentence counts as a possible name unless it
#   is on the stop list, so "Standard rate is 12 %" is flagged; a lower-case client or firm
#   name is missed, except that an amount with a currency next to a role word (client, klant,
#   bouwheer, maître d'ouvrage, opdrachtgever) flags; headings are read like any line, so a
#   Title Case heading of two words may flag as a name pair;
# - person-name pairs need two adjacent capitalised words; "van der Berg", initials-only and
#   single surnames are found only through the vault's person entities or opinion markers;
# - an 11-digit register number without separators and a bare IBAN-free account number are
#   not found; non-Belgian address shapes beyond the NL/FR/EN street forms are not found;
# - 02.12.34.56 style phones are found, but a dd.mm.yy date with 2-digit year is not masked.

CAP = r"[A-ZÀ-ÝŒ]"
LOW = r"[a-zà-ÿœ]"
WORD = r"[\wà-ÿ'’-]"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
BIC = re.compile(r"\b[A-Z]{4}BE[A-Z0-9]{2}(?:[A-Z0-9]{3})?\b|(?i:\b(?:bic|swift)\b)[: ]+([A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?)\b")
NATID = re.compile(r"(?<!\d)\d{2}\.\d{2}\.\d{2}-\d{3}\.\d{2}(?!\d)")

MONTHS = (r"(?i:januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december|"
          r"janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|septembre|octobre|novembre|décembre|decembre|"
          r"january|february|march|may|june|july|august|october)")
PLAIN_DATE = re.compile(r"(?<![\d.,/-])(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-](?:19|20)\d{2})(?![\d])")
ANY_DATE = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}(?:er|st|nd|rd|th)?\s+(?:de |of )?" + MONTHS + r"\s+\d{4}|" + MONTHS + r"\s+\d{1,2},?\s+\d{4}")
BIRTH = re.compile(r"(?i:\bgeboren\b|geboortedatum|\bgeb\.|\bnée?\b|date de naissance|\bborn\b|date of birth|\bdob\b)|°")

# Before a phone: not a word character or a number separator, and a dot only after a letter
# ("T.0475 12 34 56", "Tel.0475..."), never after a digit (1.0475 is a number).
_PB = r"(?<![\w,/+-])(?<!\d\.)"
PHONE = [
    re.compile(_PB + r"(?:\+|00)\d{2}[ .\-/]?\(?0?\)?(?:[ .\-/]?\d){8,9}(?!\d)"),
    re.compile(_PB + r"0\d{1,3}(?:[ /.-]\d{2,3}){2,4}(?!\w)(?![.,]\d)"),
    re.compile(_PB + r"0\d{8,9}(?!\w)(?![.,]\d)"),
]

STREET_KW = r"(?i:\b(?:rue|avenue|boulevard|bd|chaussée|allée|chemin|quai|square|impasse|place|steenweg)\b)"
ADDRESS = [
    re.compile(STREET_KW + r"[ ]+(?:(?:de la|de l'|de l’|d'|d’|du|des|de|op|l'|l’)\s?)*" + CAP + WORD + r"*(?:[ ]+" + CAP + WORD + r"*)*,?[ ]+\d+"),
    re.compile(r"\b" + CAP + r"[\wà-ÿ'’-]*(?:straat|laan|weg|steenweg|plein|markt|dreef|lei|kaai|singel|baan|vest|gracht)\s+\d+[a-z]?\b"),
    # a lower-case compound street name: kerkstraat 12, marktplein 3
    re.compile(r"(?<![\w'’-])[a-zà-ÿ][\wà-ÿ'’-]*(?:straat|laan|steenweg|plein|markt|dreef|kaai|singel|gracht)\s+\d+[a-z]?\b"),
    # capitalised name words, then the street word, then the number: Grote Markt 7, Baker Street 221
    re.compile(r"\b(?:" + CAP + r"[\wà-ÿ'’-]*\s+){1,3}(?:Markt|Plein|Straat|Laan|Steenweg|Street|Road|Avenue|Lane|Square|Place|Boulevard)\s+\d+[a-zA-Z]?\b"),
    re.compile(r"\b\d+[a-zA-Z]?\s+(?:" + CAP + r"[\w'’-]*\s+){1,3}(?:Street|Road|Avenue|Lane|Square|Place|Boulevard)\b"),
    re.compile(r"(?:(?<=, )|(?<=B-)|^)(?!(?:19|20[2-9])\d\d)[1-9]\d{3}[ ]+" + CAP + LOW + r"+"),
]

AMOUNT = re.compile(r"(?:€|\bEUR\b)\s?\d|\d[\d.,]*\s?(?:[kKM]€|€|\bEUR\b|\beuros?\b|%|(?i:procent|pour cent|percent)\b)|\b[kKM]€")
# An amount with a currency next to a role word flags even without a capitalised name.
CURRENCY = re.compile(r"(?:€|\bEUR\b)\s?\d|\d[\d.,]*\s?(?:[kKM]€|€|\bEUR\b|\beuros?\b)|\b[kKM]€")
ROLE = re.compile(r"(?i)\b(?:client|klant|bouwheer|ma[iî]tre d['’]ouvrage|opdrachtgever)s?\b")
SENTENCE = re.compile(r"(?<=[.!?;])\s+")
TOKEN = re.compile(r"(?<![\w'’-])[A-Za-zÀ-ÿŒœ]" + WORD + r"*")

DISPUTE = re.compile(r"(?i)\b(?:litige\w*|geschil\w*|dispute[sd]?|disputing|mises? en demeure|ingebrekestelling\w*|"
                     r"r[ée]clamation\w*|claims?|avocat\w*|advocaat|advocaten|lawyers?)\b")

OPINION_A = re.compile(r"(?i:\b(?:volgens|selon|according to)\b)\s+(?:(?i:M\.|Mme|dhr\.?|mevr\.?|Mr\.?|Mrs\.?|Ms\.?|Dr\.?|"
                       r"mevrouw|meneer|monsieur|madame)\s+)?(" + CAP + WORD + r"*)")
OPINION_B = re.compile(r"(?<![\w'’-])(" + CAP + WORD + r"*)\s+(?i:vindt|vinden|meent|denkt|estime|estiment|pense|trouve|thinks|believes|feels)\b")
PAIR = re.compile(r"(?<![\w'’-])(" + CAP + LOW + r"[a-zà-ÿœ'’-]*)[ \t]+(" + CAP + LOW + r"[a-zà-ÿœ'’-]*)(?![\w])")

_STOP = """
de het een the a an les le la l un une des du d van voor bij met zonder en and et of ou or maar but dat dit die
deze this that these those it he she they we you i ik jij hij zij wij ze je u nous vous il elle on ils elles in op
aan te naar per for from to at by with without as if when als wanneer dan then so also ook zo each elke chaque
every any all alle tous toutes tout both no geen pas niet not only slechts seulement see zie voir note nota
opmerking er is zijn est sont are was were there here daar hier voici dit
honoraires honoraire erelonen ereloon fees fee dagprijs honorarium tarif tarifs tarief tarieven rate rates prijs
prix price kost kosten cost costs coût cout budget standard default typical layout example voorbeeld exemple
januari februari maart april mei juni juli augustus september oktober november december
janvier février mars avril mai juin juillet août septembre octobre novembre décembre
january february march may june july august october
maandag dinsdag woensdag donderdag vrijdag zaterdag zondag lundi mardi mercredi jeudi vendredi samedi dimanche
monday tuesday wednesday thursday friday saturday sunday
nl fr en eur btw tva vat nbn nen iso sts tv nit wtcb cstc bbri eurocode peb epb vlarem code wetboek besluit kb ar
arrêté belgie belgië belgique belgium nederlands français english dutch french
street road avenue lane square place boulevard tower building
selon volgens according mevr dhr mme mr mrs ms dr monsieur madame mevrouw meneer
"""
STOP = set(_STOP.split())
PRONOUNS = {"he", "she", "it", "het", "hij", "zij", "il", "elle", "ze", "men", "on", "je", "ik", "nous", "vous",
            "wij", "we", "they", "i", "dat", "dit", "who", "wie", "qui", "this", "that"}
PAIR_SECOND_STOP = {"street", "road", "avenue", "lane", "square", "place", "boulevard", "tower", "building"}

WHY = {
    "email": "e-mail address: personal contact data",
    "phone": "phone number: personal contact data",
    "iban": "bank account (IBAN/BIC)",
    "address": "postal address",
    "national-id": "national register number",
    "birth-date": "date of birth",
    "amount": "amount, rate or percentage next to a client, project or firm name",
    "dispute": "dispute vocabulary: a dossier detail that stays on the office server",
    "person-name": "name of a person: aa holds a professional contact by name, firm and role only",
    "opinion": "third-party opinion next to a name: a judgement about a person or party",
}


# ---- helpers ----------------------------------------------------------------------------
def _mask(text, spans):
    chars = list(text)
    for a, b in spans:
        for i in range(a, b):
            chars[i] = " "
    return "".join(chars)


def _overlaps(a, spans):
    return any(a[0] < e and s < a[1] for s, e in spans)


def _is_name(tok):
    return bool(re.match(CAP, tok)) and tok.lower() not in STOP and len(tok) > 1 and not tok.isdigit()


def _has_name(sentence):
    return any(_is_name(t) for t in TOKEN.findall(sentence))


def _split_frontmatter(lines):
    """Line numbers (1-based) that sit inside a leading `---` fence."""
    inside = set()
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                inside = set(range(1, i + 2))
                break
    return inside


def check_line(text, in_fm=False, person_names=()):
    """Findings for one line: a list of (cls, matched text)."""
    out, taken = [], []

    def add(cls, m_or_span, text_=None):
        span = m_or_span.span() if hasattr(m_or_span, "span") else m_or_span
        out.append((cls, text_ if text_ is not None else text[span[0]:span[1]]))
        return span

    for m in EMAIL.finditer(text):
        taken.append(add("email", m))
    for m in IBAN.finditer(text):
        if 15 <= len(m.group(0).replace(" ", "")) <= 34:
            taken.append(add("iban", m))
    for m in BIC.finditer(text):
        sp = m.span(1) if m.group(1) else m.span()
        if not _overlaps(sp, taken):
            taken.append(add("iban", sp))
    for m in NATID.finditer(text):
        taken.append(add("national-id", m))

    for b in BIRTH.finditer(text):
        d = ANY_DATE.search(text, b.end(), b.end() + 45)
        if d and not _overlaps(d.span(), [s for s in taken]):
            add("birth-date", d)

    dates = [m.span() for m in PLAIN_DATE.finditer(text)]
    masked = _mask(text, taken + dates)
    for pat in PHONE:
        for m in pat.finditer(masked):
            if not _overlaps(m.span(), taken):
                taken.append(add("phone", m.span(), text[m.start():m.end()]))
    for pat in ADDRESS:
        for m in pat.finditer(masked):
            if not _overlaps(m.span(), [t for t in taken]):
                taken.append(add("address", m.span(), text[m.start():m.end()]))
                break

    body = re.sub(r"^\s*[A-Za-z_][\w-]*:\s+", "", text) if in_fm else text
    for s in SENTENCE.split(body):
        if AMOUNT.search(s) and (_has_name(s) or (CURRENCY.search(s) and ROLE.search(s))):
            m = AMOUNT.search(s)
            out.append(("amount", s.strip() if len(s.strip()) <= 120 else m.group(0)))
    for m in DISPUTE.finditer(text):
        add("dispute", m)
    for m in OPINION_A.finditer(text):
        if m.group(1).lower() not in STOP:
            add("opinion", m)
    for m in OPINION_B.finditer(text):
        if m.group(1).lower() not in STOP and m.group(1).lower() not in PRONOUNS:
            add("opinion", m)

    known = []
    for name in person_names:
        for m in re.finditer(r"(?<![\w])" + re.escape(name) + r"(?![\w])", text):
            known.append(m.span())
            add("person-name", m)
    # headings too: a name in a `#` line is still a name; the hashes are blanked, not cut
    plain = re.sub(r"^\s*#+\s*", lambda h: " " * len(h.group(0)), body)
    for m in PAIR.finditer(plain):
        if m.group(1).lower() in STOP or m.group(2).lower() in STOP or m.group(2).lower() in PAIR_SECOND_STOP:
            continue
        at = text.find(m.group(0))
        if at >= 0 and _overlaps((at, at + len(m.group(0))), known):
            continue
        out.append(("person-name", m.group(0)))
    return out


def check(paths, person_names=()):
    """Flag, per line of each file, what the pattern floor can see.

    Returns a list of dict(file, line, cls, text, why), in file then line order. Never
    raises on content; an unreadable file raises OSError for the caller to report.
    """
    person_names = [n for n in person_names if n and n.strip()]
    findings = []
    for path in paths:
        with open(path, encoding="utf-8") as f:
            lines = f.read().replace("\r\n", "\n").split("\n")
        fm = _split_frontmatter(lines)
        for i, line in enumerate(lines, 1):
            seen = set()
            for cls, matched in check_line(line, i in fm, person_names):
                if (cls, matched) in seen:
                    continue
                seen.add((cls, matched))
                findings.append({"file": str(path), "line": i, "cls": cls, "text": matched, "why": WHY[cls]})
    return findings


def _frontmatter_field(lines, key):
    """Scalar or list values of one top-level frontmatter key (no YAML dependency)."""
    out, grab = [], False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            grab = m.group(1) == key
            val = m.group(2).strip()
            if grab and val:
                out += [v.strip().strip("\"'") for v in val.strip("[]").split(",") if v.strip()]
        elif grab:
            m2 = re.match(r"^\s+-\s+(.*)$", line)
            if m2:
                out.append(m2.group(1).strip().strip("\"'"))
    return out


def vault_person_names(vault):
    """Titles and aliases of the vault's wiki entity notes of kind person."""
    names = []
    for p in sorted(glob.glob(os.path.join(vault, "augment_wiki", "entity", "*.md"))):
        try:
            lines = open(p, encoding="utf-8").read().split("\n")
        except OSError:
            continue
        if not lines or lines[0].strip() != "---":
            continue
        kind = " ".join(_frontmatter_field(lines, "kind"))
        if not re.search(r"\bperson\b", kind):
            continue
        title = next((l[2:].strip() for l in lines if l.startswith("# ")), None)
        if title:
            names.append(title)
        names += _frontmatter_field(lines, "aliases")
    return list(dict.fromkeys(n for n in names if n))


def main():
    _cli.help_guard(__doc__)
    args = sys.argv[1:]
    files, vault, as_json, i = [], None, False, 0
    while i < len(args):
        a = args[i]
        if a == "--json":
            as_json = True
        elif a == "--vault" and i + 1 < len(args):
            vault = args[i + 1]
            i += 1
        elif a.startswith("-"):
            print(f"promote_check.py: unknown option {a!r}. Try --help.", file=sys.stderr)
            sys.exit(2)
        else:
            files.append(a)
        i += 1
    if not files:
        print("promote_check.py: give at least one file. Try --help.", file=sys.stderr)
        sys.exit(2)
    try:
        found = check(files, vault_person_names(vault) if vault else ())
    except OSError as e:
        print(f"promote_check.py: {e}", file=sys.stderr)
        sys.exit(2)
    if as_json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
    else:
        for f in found:
            print(f"{f['file']}:{f['line']} [{f['cls']}] {f['text']} ({f['why']})")
        print(f"{len(found)} finding(s); patterns flag, they do not decide.")
    sys.exit(0)


if __name__ == "__main__":
    main()
