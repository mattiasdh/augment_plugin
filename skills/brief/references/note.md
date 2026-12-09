# Brief: the note's shape

Read at step 4, before writing the dated note. The skill body's judgements and Never list bind every line here.

```
---
type: "[[hub]]"
status: "#current"
calendar: <ok | not-attached | expired | error:<class>, omitted when no lookup was made>
generated:
  by: augment/brief
  at: <stamp>
window_since: "<window.since>"
window_until: "<window.until>"
vault_commit: <window.tip>
---
# <heading_date>

<The headline sentence.>

<The calendar sections, `references/calendar.md`, when the lookup came back ok.>

## Projects
### <context>
<One sentence: what changed, the note it changed in as a link, and the project's wiki note (`entity`) as a link when there is one.>

## For you
- **<Action in the person's words, ten words at most>** <Where it was written (link), and what it asks.> <!-- done: <ref> -->
- [x] **<Task ticked>** <where>.

## Sessions
- **[[<link without .md>|<id>]] <title>** <status, last recorded, and its first open next step>. [Open session](<session_url>), or [resume in a new chat](<resume_url>).

## Captured
- **<what>** <Claude's capture, comment or correction, linked>.

## Learned
- **[[<card link>|<card title>]]** <added, updated or superseded, in a phrase>.

## Overnight
- **<run id>** <what the nightly run did, in a sentence>.
- **<n> items wait for you in the [[augment_wiki/verify-queue#Queued for confirmation|review queue]]** <the oldest one or two, by id>.

<your_three.markdown, exactly as the facts give it>

---
Previous briefing: [[<previous_briefing>|<its date>]].
Agenda: connect the Microsoft 365 connector, and add it to the nightly routine, to see today's and the next working day's events here.
```

For you: end each open item with `<!-- done: <ref> -->`, the `ref` of the line it came from (`tasks_new`, `action_candidates` and `lines` carry one), copied exactly, never composed. It lets the page mark the item done, which ticks that line's box in the source, or adds `✅ <date>` at the end of a plain line. An item drawn from several lines takes the ref of the one that names the action; an item with no single line behind it gets no ref and stays read-only on the page. Ticked items (`tasks_done`) carry none.

Projects: at most six, the first three become the dashboard's columns, so put the three that matter most first. A section with nothing in it is left out, heading and all. Sessions lists only the records created or updated in the window (`written_in_window`); one not touched since is left out, however open. **Link everything that has a note behind it**, from the facts' `link`, `entity`, `path` and `previous_briefing` fields, never a path you composed: wikilinks by full path without `.md` (`[[notes/10_PROJECTS/…/memo|memo]]`), so they resolve in Obsidian; the page turns them into links to the note on GitHub (`briefing.repo_url`). The lines under the closing `---` are laid out small at the very end of the page: the previous briefing's link, left out when `previous_briefing` is null, and the agenda line, written only when the front matter carries no `calendar:` (no lookup was made although `look_ahead` asked for one); with a `calendar:` status the page's own status line says what to fix, and the note leaves the agenda line out. A Sessions item drops `[Open session], or` and starts `[Resume in a new chat]` when `session_url` is null (a Chat or Cowork conversation whose link was never given); the resume link is always there. Nothing in either list → one line under the headline, "Nothing was written down yesterday.", and the lists go.
