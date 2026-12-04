# Write: capture

Read when the mode is capture: material worth keeping that has no source note yet. The skill body's hard rules and Never list bind every step here.

**0. Check it is not already there.** A second copy of something the person already holds splits it in two, and each half then compiles on its own. Before drafting the file, score the draft against the wiki and the source layer:

```
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/similar_notes.py" <vault> --sources --title "<title>" --text-file <draft>
```

It reads only what scope allows, plus the inbox. On a `source` hit marked `LIKELY SAME`, read it: if it already holds the material, offer a comment on that source instead, and capture only when the person confirms the new material differs. On a `wiki` hit, say the content is already compiled, naming the note and its sources, and let the person decide. Read the top `RELATED` hit too, since a short paraphrase of an existing note lands there. In Tier 2 the same call goes through `run_script`.

**1. The destination decides whether processing follows.** Where the person names a home in the source tree, write there, and the note is in scope and ready. Otherwise write to `_inbox/`, which is the default: inbox notes are unaddressed and out of scope until the person assigns them an address. **Never invent an address**, and never infer one from the session's topic.

**2. Write the frontmatter,** the three system keys and nothing else, plus `assisted_by:` where the model drafted any prose.

**3. Record the citekey** for an external source, with the full reference at the foot of the note.

**Be selective.** At the end of substantial work, offer to capture what was established, not a transcript of it. Most sessions are scaffolding rather than source material, and an over-full tree exhausts its addresses fast. If it will not be returned to, do not file it.
