# The pre-MR content check (design §5)

aa is in the office's GDPR Art. 30 register. Before anything is pushed, every drafted aa file is checked for what may not belong there, and mdh answers every finding. **Nothing is pushed while a finding is unanswered.**

## 1. The pattern floor

Run the script over every drafted file, frontmatter and headings included (`basis` and `origin` too):

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/promote_check.py" <drafted file>... --vault <vault> --json
```

`--vault` adds the names of the vault's person entities. It flags e-mail addresses, phone numbers, IBAN and BIC, postal addresses, national register numbers, dates of birth, amounts or rates in the same sentence as a client, project or firm name, dispute vocabulary, names of people, and third-party opinion markers next to a name. Fee vocabulary alone is not flagged (decision 14): a layout convention for fee tables passes. Office number formats (1.000, 2,5 m²) are never read as phone numbers.

The script flags; it does not decide, and it always exits 0. Its findings are the floor, not the check.

## 2. Your own reading

Then read every drafted file yourself, line by line, against two texts in the clone, read on this run:

- aa's `access.md` in aa's plugin rules folder, its Writing section: professional contacts by name, firm and role only; no private personal data; no client dossiers; nothing from JD domains 60 and 90.
- aa's `CONTRIBUTING.md`, "What never goes in".

Add what patterns cannot see: a judgement about a person, a client dossier detail, a contract or fee matter named indirectly, JD 60 or 90 content, a `basis` too vague for a colleague to find the source, a name the patterns read as harmless. A pattern-only check is an anti-goal; so is a model-only one, which is why both run.

## 3. One list for mdh

Merge the script's findings and yours into **one finding list**, numbered, in file and line order, without duplicates. Per finding:

- the file and line, and the text in question;
- why it may not belong in aa (the class, or the rule of `access.md` or CONTRIBUTING it touches);
- a proposed rewrite, or removal.

```
3 findings in aa_memory/40_library/41_standards/fee-table-layout.md
1. line 12, "agreed at 7,5 % with <firm>": an amount next to a firm name. Proposed: drop the figure, keep the layout rule.
2. line 4, basis "<name> thinks…": a third-party opinion. Proposed: "<name>, <firm>, <role>, meeting of 2026-11-24".
3. line 18, a private mobile number. Proposed: remove.
```

## 4. mdh's answers

mdh answers each finding: **keep**, **rewrite** (yours or mdh's wording) or **drop**, or excludes the whole file from the run. Apply each answer, re-run the script on the changed files, and show any new finding the same way.

- No push, no commit to aa and no MR while any finding has no answer. "Looks fine" for the list as a whole answers nothing: ask per finding.
- A file mdh excludes leaves the run; its pair is not recorded as proposed.
- With no findings, say so in one line before proposing.

## 5. The last check, immediately before the push

The first check reads the drafts; what is pushed can differ from them, after an answer is applied or aa's `build_index.py` and `validate.py` made fixes. So the script runs once more, **immediately before** every `git push` (a new MR, or an update of an open MR's branch), on the **final staged files** and on the **MR description** text, written to a file first (`references/procedure.md`, step 6). A new finding goes through steps 3 and 4 before the push; after any change, stage and check again. Never push on the first check's result alone.

## 6. What is recorded

The counts only, never the finding text, go into the `propose` line's `--check`:

```json
{"flagged": 3, "kept": 1, "changed": 1, "dropped": 1}
```

The merge request description carries the same counts (`references/mr-description.md`).
