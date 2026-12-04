# augment

A Claude Code plugin for running an **intelligence-augmentation vault**: a tree of notes you wrote, plus a wiki of concept, entity, theme and tension notes the model compiles from them and maintains on its own.

It is not a Zettelkasten tool and not an automation. The division of labour is fixed: you write the sources and decide what is worth reading; the model writes and maintains every wiki note, cross-references them, detects contradictions and drift, and reports what needs your judgement. You never edit a wiki note, because it is compiled output and the next build would overwrite it. Corrections travel through the sources.

## What it gives you

Thirteen skills plus a dispatcher, each one verb: seven for the vault, one briefing, one for handing a session's work over, three for the memory layer, one for promoting work to aa, the office memory.

| Skill | What it does |
|---|---|
| `/augment:wiki` | Routes a request, and carries the rules that bind every other skill |
| `/augment:write` | Writes into your own layer: capture a source, comment on one, file a correction |
| `/augment:process` | Compiles sources into wiki notes, rebuilds what went stale, harvests project decisions |
| `/augment:answer` | Retrieves notes, or synthesises an answer that closes with what the vault does not know |
| `/augment:discuss` | Thinks a question through against the vault, and argues back |
| `/augment:mint` | Generates one node you name and wires it into the graph |
| `/augment:dream` | The nightly cycle: detect, rebuild, consolidate, check, connect, regenerate, report |
| `/augment:verify` | The weekly sweep: audit what the cycle wrote, decide what it may not decide alone |
| `/augment:brief` | The morning briefing: yesterday's projects, the actions you wrote down, open sessions, what was captured and learned, what the night did; a note in the vault and a dashboard page |
| `/augment:record` | Saves where a conversation's work stands as a session record, and resumes it later from Chat, Cowork or Code |
| `/augment:remember` | Records how the work is done: a tool's real behaviour, a file convention, a reusable script, a working sequence |
| `/augment:recall` | Searches that memory before a task a past session may have learned from |
| `/augment:activate` | Starts a Chat conversation with the vault connected and the memory loaded, since Chat runs no hooks |
| `/augment:promote` | Promotes a ready item (a wiki note, a project decision, a convention card) to aa as a card proposed by merge request, checked first and recorded both ways, and again when it changes |

Most of the time you do not type these. The skills carry trigger phrases, so asking what the archive knows about something reaches `answer` on its own.

## Install

```bash
claude plugin marketplace add mattiasdh/augment_plugin
claude plugin install augment@augment-plugin
```

For local development, point the marketplace at a checkout instead:

```bash
claude plugin marketplace add ./augment_plugin
```

To declare it for a project rather than per user, put it in that project's `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "augment-plugin": { "source": { "source": "github", "repo": "mattiasdh/augment_plugin" } }
  },
  "enabledPlugins": { "augment@augment-plugin": true }
}
```

The plugin ships two `SessionStart` hooks, one finding the vault and one loading its memory, and two `UserPromptSubmit` hooks, one checking that your working copy is not behind the remote and one re-asserting the writing register on a prose-shaped prompt. **All of them exit silently outside a vault**, so the plugin sits quietly alongside other plugins in projects that have no wiki.

## What a vault looks like

```
your-vault/
├── notes/              your own notes, in whatever scheme you use
│   └── _inbox/         unaddressed, triaged or discarded
└── augment_wiki/
    ├── config.yaml     the one file you edit: language, author, scope, harvest
    ├── index.jsonl     current state, one entry per note or source
    ├── history.jsonl   append-only, every entry ever written
    ├── concept/  entity/  theme/  tension/
    └── hub/  view/     generated indexes and cross-cutting views
└── augment_memory/     how the work is done, written by the model, never compiled
    ├── index.md        generated, one line per active card
    ├── card/           one memory per file
    └── offers/         content found while working, waiting for the source layer
```

## Memory

Beside the wiki sits a small memory layer for what the model learns while working rather than what the archive says: how a connector really behaves, which file conventions the person expects, a script worth reusing. **It never duplicates the notes.** Anything that would matter without Claude is offered to the source layer as an assisted note instead, and a memory that settles leaves for a skill or the person's standing preferences at the sweep. It has no ledger, since nothing is compiled from it; git history is its record. In Code and Cowork the cards that apply are loaded at session start and again after a compaction; in Chat, `activate` loads them. The contract is `reference/memory.md`.

A third model-written layer, `augment_sessions/`, holds session records: where one conversation's work stands (goal, state, next steps, what it touched, how to resume), keyed by an id the first RECORD mints because Chat shows Claude neither its conversation's id nor its title. A later RECORD in the same conversation replaces the state; open records are listed at session start and in the morning briefing. The contract is `reference/sessions.md`.

The method lives here in the plugin and is versioned separately, so a vault carries its content and its declarations and nothing about how the system behaves. `config.yaml` records which release last compiled it.

## Reaching the vault from the web and the phone

`connector/` is a remote MCP server for Claude on the web and the mobile apps, where no shell and no local server run. It is a Cloudflare Worker on the free plan that reaches the vault through GitHub: it loads and writes memory, searches and reads what the vault's scope rules allow, and captures new notes into the inbox. Compiling stays where the scripts run. Setup and the security model are in `connector/README.md`.

## Tests

`evals/routing/` checks that each request reaches the skill meant for it, the memory/content boundary included; run it with `claude plugin eval . --ablation none --tag routing --scaffold` after changing any skill's description. See `evals/README.md`.

## Starting from an existing archive

Point it at a tree you already have. **Nothing is processed until you say so.** The first cycle reports how many sources await declaration rather than sweeping them in, because in an archive holding client or confidential work, deciding on your behalf is the dangerous error. You declare whole folders at a time during the sweep, and a folder nobody has ruled on stays visibly undecided rather than being quietly treated as excluded.

## How it is built

Each skill loads only the rules and reference fragments it needs, so a read-only question does not pay for the compiler's contract.

- `rules/` binds every skill: the epistemic duties, the writing rules, the freshness duty.
- `reference/` is the contract, split by subject: layout, note shape, statuses, provenance, links, scope and the ledger, hubs and views.
- `scripts/` is deterministic and is run, never read. Hash comparison, index compaction, conformance, the relations overlay and the generators are all code, because a model that recomputes a hash is waste that can also get it subtly wrong.
- `schema/` types the ledger, so a line of `index.jsonl` or `history.jsonl` can be validated rather than trusted.

## Licence

MIT. See `LICENSE`.
