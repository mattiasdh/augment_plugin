# Linking the existing pairs, once (design §9)

Before promotion existed, conventions reached aa by hand, linked to augment only by a free-text `basis` such as `aa+ vault note "…", 2026-11-24`. The link pass records those pairs once, so they enter the sync instead of drifting.

## 1. Propose

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/promote_link.py" <vault> --aa <clone> --json
```

It writes nothing. It reads aa's cards and proposes, per card, at most three augment items: first those named by the card's `basis` (a vault note by title, or vault memory cards on a topic), then those found by title and keyword overlap. **aa's `prose-*` cards are excluded**: they rest on augment's writing method and keep their manual path through aa's prose add-on (decision 12). Cards that already carry `origin` or a promotion record are not proposed again.

## 2. mdh confirms, in one sitting

Show the proposals as one list, grouped by aa card: the aa path, each proposed item, the reason (`basis` or overlap) and the score. mdh confirms or rejects each pair. Never record a pair mdh did not confirm; an unconfirmed pair is simply not recorded, and a later link pass may propose it again.

A confirmed pair:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/promote_record.py" <vault> link --item <item> --aa-path <aa path> \
  [--key '<key>'] --blob "$(git -C <clone> rev-parse "origin/main:<aa path>")"
```

A proposal whose reason is "origin names it" is a card promoted before but unrecorded in this vault; a decision card's proposal carries its `key`, passed quoted.

A `linked` record has no `item_hash`: nothing has been promoted from augment yet. Its `aa_blob` is the current aa card, so a later colleague edit still reads as aa-changed.

## 3. Offer the first promotion

At the end of the session, offer to promote the linked pairs, in one MR or several, mdh's choice. Each runs `references/procedure.md` as an update (the plan reports a `linked` pair as `update`), showing mdh the full difference between the augment item and the aa card, not only a recent change, since nothing was promoted before.

**The rewrite basis** (decision 11): the first promotion of a linked pair rewrites its old `basis` ("aa+ vault note …", "aa+ vault memory cards on …") to meet decision 3: the real source and its date, plus who and in what role. Where the convention is mdh's own position, `basis` reads "mdh, managing partner, <date>", and the MR !6 duty applies. When the augment item does not say who, ask mdh; never draft the basis without it. The same promotion adds `origin`.

Pairs mdh does not promote now stay `linked` and are listed in the promotions view. They are not queued as drift.
