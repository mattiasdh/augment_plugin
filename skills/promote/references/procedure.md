# Promotion procedure (design §4)

The steps of one promotion run, with the exact commands. `S` is the plugin's scripts folder and `AA` the aa clone; `<vault>` is the vault root.

```bash
S="${CLAUDE_PLUGIN_ROOT}/scripts"
AA=<promote.aa_clone from config.yaml>
```

One run may carry several items. By default one run opens one merge request; when mdh asks, group the files by aa domain folder and open one per folder.

## 0. The clone and the queue

1. **The clone.** When `promote.aa_clone` is unset or the folder is missing, clone aa into the session's working area and use that path as `AA` for this session only. Never write a cloud session's path into `config.yaml`: the vault is shared with the person's computer, whose own clone path must stay there.

   ```bash
   git clone https://gitlab.com/architectesassoc/aa.git "$AA"
   git -C "$AA" fetch origin main
   ```

   A clone or fetch refused for credentials stops the run: say that pushing to GitLab needs credentials in this session (gitlab.com in the cloud environment, `glab` or a git credential on the Mac).

2. **Merge state and drift.** Bring the records up to date before planning:

   ```bash
   python3 "$S/promote_status.py" <vault> --aa "$AA" --fetch
   ```

   It moves `proposed` pairs to `merged` (the aa file on `origin/main` carries the recorded `origin` hash, or GitLab says merged) or `closed` (the MR was closed unmerged), and lists drift: `merged` or `held` pairs whose augment item changed since the promoted version and since any held version. Its `needs_attention` list names pairs whose item is missing, has moved (record the move, step 1) or whose decision line changed, each with a reason: show them to mdh before planning. Use `--dry-run` to see the transitions without writing them, `--json` to read them. An unreachable aa skips the merge part with one line; drift is still listed. Offer the drift to mdh as items to promote in this run.

   **GitLab unreachable (cloud).** The REST API answers 404 for the private aa project there. When `promote_status.py` reports GitLab unreachable and the session has the GitLab connector (tools like `get_merge_request` and `save_merge_request` of the `gitlab` MCP server), read each `proposed` pair's MR state with `get_merge_request` (project `architectesassoc/aa`, its `mr_iid`) and record `merged` or `closed` through `promote_record.py`. Record `merged` only when the aa file on `origin/main` carries the origin hash; otherwise leave the pair `proposed` and say so.

3. **No argument: the queued records.** List the pairs in state `queued`:

   ```bash
   python3 "$S/promote_record.py" <vault> list --state queued
   ```

   Each record's `item` (with `#decisions` when it carries a `key`) is an item for the plan. When mdh asks to queue a pair for later instead of promoting it now:

   ```bash
   python3 "$S/promote_record.py" <vault> queue --item <item> --aa-path <aa path> [--key '<decision key>']
   ```

## 1. Plan

```bash
python3 "$S/promote_plan.py" <vault> <item>... --aa "$AA" --json
```

Read-only. One row per (item, aa file) pair, with `status`:

| Status | What the skill does |
|---|---|
| `new` | Propose the destination following aa's "where a card goes"; mdh confirms it |
| `update` | Draft the update from the current aa card (step 4) |
| `unchanged` | Stop for that item and say so |
| `aa-changed` | Stop. Show `aa_diff` beside `augment_diff`; mdh folds the aa change in or drops the update |
| `aa-superseded` | Stop as for `aa-changed`, and say the card's `aa_state`; never reactivate it |
| `aa-missing` | Report it; record `closed` only when mdh confirms the card is gone |
| `mr-open` | Do not stack a new MR; offer to update the open MR's branch (step 6, "mr-open"), or to wait |
| `item-missing` | Report the item and its `candidates`; never guess which one was meant |
| `decision-changed` | Show the same-date `candidates`; mdh confirms which line is the promoted decision |

**A move first.** When a row carries `move`, tell mdh and record it before anything else:

```bash
python3 "$S/promote_record.py" <vault> move --item <move.item> --aa-path <move.aa_path> --to <move.to> [--key '<key>']
```

A closed card after mdh confirms it is gone from aa:

```bash
python3 "$S/promote_record.py" <vault> closed --item <item> --aa-path <aa path> [--key '<key>']
```

## 2. Read aa's format, from the clone

On every run, after the fetch, read from `$AA`:

- `aa_plugin/skills/write/SKILL.md`, sections 1 to 3 (and section 4 for the MR's destination and alternative);
- `aa_plugin/skills/write/references/cards.md`;
- for a project: `aa_plugin/skills/write/references/project-folder.md` and the templates in `aa_plugin/skills/write/assets/` (`decision.md`, the `PROJECT.md` template);
- for the check: `access.md` in aa's plugin rules folder (its Writing section) and `CONTRIBUTING.md` ("What never goes in").

Never from a copy in augment. aa's format changes by its own merge requests, and a stale copy writes wrong cards.

## 3. Check against aa

As aa's `write` step 2 does: read the destination folder's `INDEX.md` and the related cards. Extend an existing card rather than add a second one on the same subject. Where the augment item contradicts an aa card, draft a contested card as aa's rules say; the merge request is where the disagreement is judged.

## 4. Draft

- **New card**: from aa's card shape (`cards.md`) or, for a project, from aa's templates. A project decision becomes `10_projects/<code>_<slug>/decisions/YYYY-MM-DD_slug.md` plus the `PROJECT.md` update `project-folder.md` requires (the three most recent decisions, `updated`). A project's first promotion also writes `PROJECT.md` from the template, with the code, `phase` and `status` mdh gave.
- **Update**: start from the current aa card on `origin/main` and apply only what changed in augment since the record's `vault_commit` (`augment_diff`). Show mdh the augment diff and the resulting aa diff.
- **Adapted conventions** (decision 2b): the card may be narrowed to the office case, aligned to the card it extends, or translated. The augment item is not rewritten to match.
- **Language**: the language of the source the card rests on, never asked and never translated away from it. `keywords` in NL, FR and EN.
- **`basis`** per decisions 3, 11 and 13: meeting or document, date, who and role. Rewrite an old "aa+ vault …" basis on the first re-promotion. mdh's own position reads "mdh, managing partner, <date>". When the item does not say who, ask, and do not draft until mdh answers.
- **`applies`** where `cards.md` says to (design preferences, software quirks).
- **`origin`**: one `augment <vault path> @ <hash>` per augment item drawn from, separated by `; `. The hash is the row's `item_hash_now` (for a decision, the last part of its key). Get it alone with:

  ```bash
  python3 "$S/promote_hash.py" <vault> <path> [--kind concept|theme|identity|memory]
  python3 "$S/promote_hash.py" <vault> <entity path> --decisions
  ```

- **Office number format** everywhere: 1.000, 2,5, m², m³.

**MR !6.** Before drafting a card that rests on a partner's position, check aa MR !6:

```bash
glab mr view 6 -R architectesassoc/aa
# or, without glab (in a cloud session the proxy adds the credential; elsewhere pass a token header):
curl -s "https://gitlab.com/api/v4/projects/architectesassoc%2Faa/merge_requests/6" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("state"))'
```

While it is `opened`, or when its state cannot be read, warn mdh: the card relies on the rule !6 adds, so mdh merges !6 first or with this MR, and the MR description names it.

## 5. Content check

`references/check.md`. Nothing goes further while any finding is unanswered.

## 6. Propose

```bash
BR=promote/$(date +%Y%m%d)-<slug>
git -C "$AA" fetch origin main
git -C "$AA" switch -c "$BR" origin/main
# write the drafted files into $AA
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' && echo "aa checks can run"
```

- **Python 3.10 or later**: run aa's `build_index.py`, then `validate.py`, from the clone, the way aa's CONTRIBUTING and CI run them (both live in the clone's `aa_plugin` scripts folder). Fix what they report before committing.
- **Older Python**: do not run them. Push, rely on aa's CI, and tell mdh the checks run there only.
- **Never `build_digest.py`**, whatever a check suggests: it writes `aa_plugin/digest.md` inside the core plugin. aa's non-blocking job reports the trailing digest.

Write the MR description (`references/mr-description.md`) to a file outside the clone, `DESC=$(mktemp)`, before the push: it is checked with the files.

**The last check, immediately before the push.** aa's `build_index.py` and `validate.py` fixes, and every answer applied in step 5, change the files after the first check. So stage the final files, then run `promote_check.py` once more on the staged files and on the MR description text:

```bash
git -C "$AA" add <files>
FILES=$(git -C "$AA" diff --cached --name-only --diff-filter=AMR)
(cd "$AA" && python3 "$S/promote_check.py" $FILES "$DESC" --vault <vault> --json)
```

A new finding goes through `references/check.md` steps 3 and 4 before anything is pushed; after any change, stage and run this check again. Only then commit and push:

```bash
git -C "$AA" commit -m "Promote <what> from augment"
git -C "$AA" push -u origin "$BR" \
  -o merge_request.create \
  -o merge_request.target=main \
  -o merge_request.title="<title>"
```

The push output prints the merge request link (`remote: View merge request for …: https://gitlab.com/architectesassoc/aa/-/merge_requests/<iid>`). **Report the MR only from that output**, and keep the IID it ends in. When the output holds no link, say no MR was opened, and stop before recording.

Set the description from `$DESC`, the text just checked, with `glab mr update <iid> -R architectesassoc/aa --description "$(cat "$DESC")"`; when glab is absent, with the GitLab connector's `save_merge_request` (project `architectesassoc/aa`, `merge_request_iid`, `description`); otherwise print it for mdh to paste. Push options cannot carry newlines, so the description is never passed as a push option.

### mr-open: update the open MR's branch

When the plan says `mr-open` and mdh chooses to update that MR rather than wait, the update goes on the MR's own branch, never a new MR. Its source branch is in the MR (`glab mr view <iid> -R architectesassoc/aa`, or `source_branch` from the GitLab API):

```bash
BR=<the MR's source branch>
git -C "$AA" fetch origin main "$BR"
git -C "$AA" switch -C "$BR" "origin/$BR"
# apply the update to the drafted files in $AA (steps 4 and 5, from the branch's version of the card)
```

Run aa's `build_index.py` and `validate.py` as above (Python 3.10 or later), and fix what they report. Then the same last check, on the final staged files and the updated description, immediately before the push:

```bash
git -C "$AA" add <files>
FILES=$(git -C "$AA" diff --cached --name-only --diff-filter=AMR)
(cd "$AA" && python3 "$S/promote_check.py" $FILES "$DESC" --vault <vault> --json)
git -C "$AA" commit -m "Update the promotion of <what> from augment"
git -C "$AA" push origin "$BR"
```

Update the description from `$DESC` as above, then record as step 7 does, with the same `--mr` and `--mr-iid` (a `proposed` pair may be proposed again).

## 7. Record

**The item is committed first.** `vault_commit` must name the promoted version, so before recording, `git -C <vault> status --porcelain -- <item>` must print nothing; if it prints anything, commit the item first as the working agreements say, then record.

For each promoted pair, with the blob of the pushed file:

```bash
BLOB=$(git -C "$AA" rev-parse "HEAD:<aa path>")
python3 "$S/promote_record.py" <vault> propose --item <item> --aa-path <aa path> [--key '<decision key>'] \
  --hash <item_hash_now> --commit "$(git -C <vault> rev-parse HEAD)" --blob "$BLOB" \
  --mr <MR URL> --mr-iid <iid> --lang <lang> \
  --check '{"flagged": 3, "kept": 1, "changed": 1, "dropped": 1}'
```

Then, **after every push**, refresh the blob of every aa file the push touched, with the MR's IID, so promotion's own edit is never read as someone else's change (a decision promotion touching `PROJECT.md` marks the identity pair). It records the pushed blob as `pending_blob`; `promote_status.py` sets `aa_blob` from `origin/main` once the MR merges:

```bash
python3 "$S/promote_record.py" <vault> refresh-blob --aa-path <aa path> --blob "$(git -C "$AA" rev-parse "HEAD:<aa path>")" --mr-iid <iid>
```

Exit 3 from `refresh-blob` means no live pair on that path, which is not an error. Exit 2 or 3 from `propose` means nothing was written: report it, never retry with altered fields.

When mdh declines an item, or holds it at this version (the held version is not offered again; a later change is):

```bash
python3 "$S/promote_record.py" <vault> decline --item <item> --aa-path <aa path> [--key '<key>']
python3 "$S/promote_record.py" <vault> hold --item <item> --aa-path <aa path> [--key '<key>'] --hash <item_hash_now>
```

**A live `PR-` item for a pair this run proposed, held or declined is settled here**, or its answer would later try a transition the pair no longer allows (approve's `queue` on a `proposed` pair is refused). Find it with `sweep_queue.py <vault> list --open` (its text names the item and the aa path) and close it:

```bash
python3 "$S/sweep_queue.py" <vault> resolve <PR id> --note "promoted in the promote session of <date>"
```

Regenerate the view and commit the vault as the working agreements say, message `PROMOTE: <what>`:

```bash
python3 "$S/gen_promotions_view.py" <vault>
```
