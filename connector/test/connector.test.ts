import { parse as parseYaml } from "yaml";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { Memory, render, renderIndex, slugify, tokens, jaccard, cardTokens, settingsFrom } from "../src/memory";
import { serve, TOOLS } from "../src/mcp";
import * as vault from "../src/vault";
import { CONFIG, FakeRepo, INDEX, SEARCH } from "./fake";

const NOW = "2026-09-27 14:02";
const BY = "augment/connector";
const SCRIPTS = join(__dirname, "..", "..", "scripts");

function python(code: string): string | null {
  try {
    return execFileSync("python3", ["-c", code], { cwd: SCRIPTS, encoding: "utf-8" });
  } catch {
    return null;
  }
}
const havePython = existsSync(join(SCRIPTS, "_memory.py")) && python("import yaml") !== null;

function vaultRepo(extra: Record<string, string> = {}) {
  return new FakeRepo({ "augment_wiki/config.yaml": CONFIG, "augment_wiki/index.jsonl": INDEX, ...extra });
}

beforeEach(() => vault.clearCache());

describe.runIf(havePython)("parity with the plugin's Python", () => {
  const cases = [
    "Obsidian REST patch rewrites the whole file",
    "Déliverable naming: YYMMDD_project_subject.pdf (always)",
    "git push --force-with-lease, never plain --force",
    "Reuse the pdf2md skill's links/ folder",
    "La maîtrise d'ouvrage et le réemploi, façade",
  ];

  it("tokenises, slugifies and scores as _memory.py does", () => {
    const out = python(`import json, _memory as M
cases = ${JSON.stringify(cases)}
print(json.dumps({"tokens": [sorted(M.tokens(c)) for c in cases], "slugs": [M.slugify(c) for c in cases],
  "jac": M.jaccard(M.tokens(cases[0]), M.tokens(cases[1] + " " + cases[0]))}))`);
    const py = JSON.parse(out!);
    expect(cases.map((c) => [...tokens(c)].sort())).toEqual(py.tokens);
    expect(cases.map(slugify)).toEqual(py.slugs);
    expect(jaccard(tokens(cases[0]), tokens(cases[1] + " " + cases[0]))).toBeCloseTo(py.jac, 10);
  });

  it("renders a card byte for byte as memory_write.py does", () => {
    const fm = { type: "preference", title: 'Naming "deliverables"', summary: "Date first: YYMMDD_project_subject.pdf; é ok.",
      status: "active", scope: ["memos", "bim-template"], keywords: ["naming", "pdf"], seen: 2, created: NOW, updated: NOW, by: BY };
    const body = "\n\nThe body.\n\n```bash\necho hi\n```\n\n";
    const out = python(`import json, _memory as M
print(M.render(json.loads(${JSON.stringify(JSON.stringify(fm))}), ${JSON.stringify(body)}), end="")`);
    expect(render(fm, body)).toBe(out);
    const single = { ...fm, scope: ["global"], keywords: [] };
    const out2 = python(`import json, _memory as M
print(M.render(json.loads(${JSON.stringify(JSON.stringify(single))}), ""), end="")`);
    expect(render(single, "")).toBe(out2);
  });

  it("renders index.md as gen_memory_index.py does", () => {
    const cards = [
      { slug: "b-card", sha: "", body: "", fm: { type: "tool", title: "B", summary: "second", status: "active", scope: ["global"], seen: 1, updated: "2026-09-01 10:00" } },
      { slug: "a-card", sha: "", body: "", fm: { type: "tool", title: "A", summary: "first, réemploi", status: "active", scope: ["200 Example Hall"], seen: 3, updated: "2026-08-01 10:00" } },
      { slug: "p-card", sha: "", body: "", fm: { type: "preference", title: "P", summary: "pref", status: "active", scope: ["global"], seen: 1, updated: "2026-09-02 10:00" } },
      { slug: "old", sha: "", body: "", fm: { type: "tool", title: "O", summary: "gone", status: "superseded", superseded_by: "a-card", scope: ["global"], seen: 1, updated: "2026-09-02 10:00" } },
    ];
    const out = python(`import json, sys, _memory as M
cards = [(c["slug"], c["fm"], c["body"]) for c in json.loads(sys.argv[1] if len(sys.argv) > 1 else ${JSON.stringify(JSON.stringify(cards))})]
print(json.dumps([M.render_index(cards, 150)[0], M.render_index(cards, 2)[0]]))`);
    expect(JSON.parse(out!)).toEqual([renderIndex(cards as never, 150), renderIndex(cards as never, 2)]);
  });

  it("decides scope as _gen_util.scope_of does", () => {
    const paths = ["notes/40_LIBRARY/a.md", "notes/40_LIBRARY/private/b.md", "notes/_inbox/c.md", "notes/PERSONAL/d.md",
      "notes/PERSONAL/READING/e.md", "notes/OTHER/f.md", "notes/40_LIBRARYX/g.md",
      "notes/PROJECTS/840 Example/x.md", "notes/PROJECTS/199 Small/x.md", "notes/PROJECTS/176 Old exception/x.md",
      "notes/PROJECTS/230309_969_dated.md", "notes/PROJECTS/2000/x.md", "notes/PROJECTS/readme.md", "notes/PROJECTS/200.md"];
    const out = python(`import json, yaml, _gen_util as G
cfg = yaml.safe_load(${JSON.stringify(CONFIG)})
print(json.dumps([G.scope_of(p, cfg) for p in ${JSON.stringify(paths)}]))`);
    const cfg = parseYaml(CONFIG);
    expect(paths.map((p) => vault.scopeOf(p, cfg))).toEqual(JSON.parse(out!));
    expect(paths.slice(7).map((p) => vault.scopeOf(p, cfg))).toEqual(["in", "out", "in", "out", "out", "out", "in"]);
  });
});

describe("memory", () => {
  let repo: FakeRepo;
  let m: Memory;
  beforeEach(() => {
    repo = vaultRepo();
    m = new Memory(repo, settingsFrom({}), () => NOW, BY);
  });

  it("adds a card, then refuses a near-duplicate and names it", async () => {
    await m.add({ type: "tool", title: "Obsidian REST patch rewrites the whole file", summary: "vault_patch rewrites the file; use source_write.py for sources.", keywords: "obsidian,rest" });
    expect(repo.files.has("augment_memory/card/tool/obsidian-rest-patch-rewrites-the-whole-file.md")).toBe(true);
    await expect(m.add({ type: "tool", title: "Obsidian REST patch rewrites whole file", summary: "vault_patch rewrites the file", keywords: ["obsidian", "rest"] }))
      .rejects.toThrow(/LIKELY SAME as active card obsidian-rest-patch-rewrites-the-whole-file/);
    expect(repo.commits[0]).toMatch(/^MEMORY: add obsidian-rest-patch-rewrites-the-whole-file\n\nAssisted-by: augment\/connector/);
  });

  it("refuses secrets, long titles and bad types", async () => {
    await expect(m.add({ type: "snippet", title: "Push", summary: "x", body: 'token = "ghp_abcdefghijklmnopqrstuvwxyz0123"' })).rejects.toThrow(/secret/);
    await expect(m.add({ type: "tool", title: "one two three four five six seven eight nine ten eleven", summary: "x" })).rejects.toThrow(/ten at most/);
    await expect(m.add({ type: "fact", title: "x", summary: "x" })).rejects.toThrow(/type must be/);
    await expect(m.add({ type: "tool", title: "x", summary: "a".repeat(161) })).rejects.toThrow(/160/);
  });

  it("confirms, updates and supersedes by compare-and-swap", async () => {
    await m.add({ type: "preference", title: "Deliverable file naming", summary: "YYMMDD_project_subject.pdf" });
    expect(await m.seen("deliverable-file-naming")).toBe("deliverable-file-naming: seen 2");
    await m.update("deliverable-file-naming", { summary: "Date first: YYMMDD_project_subject.pdf", scope: "memos" });
    const text = (await repo.read("augment_memory/card/preference/deliverable-file-naming.md"))!.text;
    expect(text).toContain('summary: "Date first: YYMMDD_project_subject.pdf"');
    expect(text).toContain("scope: memos");
    expect(text).toContain("seen: 2");
    await m.add({ type: "preference", title: "Folder naming for exports", summary: "Exports go in a dated folder" });
    await m.supersede("deliverable-file-naming", "folder-naming-for-exports");
    expect((await repo.read("augment_memory/card/preference/deliverable-file-naming.md"))!.text).toContain("status: superseded\nsuperseded_by: folder-naming-for-exports");
    await expect(m.seen("../../notes/x")).rejects.toThrow(/not a card slug/);
  });

  it("reads flat cards from an unmigrated vault, and moves a card to its type folder on a retype", async () => {
    const flat = "---\ntype: tool\ntitle: \"Old flat card\"\nsummary: \"Written before type folders\"\nstatus: active\nscope: global\nseen: 1\ncreated: 2026-09-01 10:00\nupdated: 2026-09-01 10:00\nby: augment/claude-code\n---\nBody.\n";
    repo.files.set("augment_memory/card/old-flat-card.md", { sha: "s1", text: flat });
    expect(await m.get("old-flat-card")).toContain("Old flat card");
    expect(await m.search("flat card")).toContain("old-flat-card");
    await m.update("old-flat-card", { type: "snippet" });
    expect(repo.files.has("augment_memory/card/old-flat-card.md")).toBe(false);
    expect(repo.files.get("augment_memory/card/snippet/old-flat-card.md")!.text).toContain("type: snippet");
    await m.update("old-flat-card", { summary: "Still a snippet" });
    expect(repo.files.has("augment_memory/card/snippet/old-flat-card.md")).toBe(true);
  });

  it("supersedes a card by a skill's MEMORY.md", async () => {
    await m.add({ type: "procedure", title: "Skill lessons for the drawing tool", summary: "How the drawing skill behaves" });
    await expect(m.supersede("skill-lessons-for-the-drawing-tool", "augment_skills/drawing/MEMORY.md")).rejects.toThrow(/no skill memory/);
    repo.files.set("augment_skills/drawing/MEMORY.md", { sha: "s2", text: "---\nskill: drawing\n---\nLessons.\n" });
    expect(await m.supersede("skill-lessons-for-the-drawing-tool", "augment_skills/drawing/MEMORY.md")).toContain("superseded by augment_skills/drawing/MEMORY.md");
  });

  it("loads project cards first, then global, then cards scoped elsewhere, and searches", async () => {
    await m.add({ type: "tool", title: "Archicad export quirk", summary: "IFC export drops zone names", scope: "bim-template" });
    await m.add({ type: "preference", title: "British spelling", summary: "EN-UK spelling in English deliverables" });
    await m.add({ type: "tool", title: "Unrelated project tool", summary: "only for another repo", scope: "other" });
    const ctx = await m.context("bim-template");
    const lines = ctx.split("\n");
    expect(lines[0]).toMatch(/3 cards for this session \(1 scoped to bim-template, 1 global, 1 scoped elsewhere/);
    expect(lines[1]).toContain("[[archicad-export-quirk]]");
    expect(lines[2]).toContain("[[british-spelling]]");
    expect(lines[3]).toContain("[[unrelated-project-tool]]");
    expect(await m.search("ifc zone")).toContain("archicad-export-quirk");
  });

  it("parks an offer and respects memory.enabled", async () => {
    expect(await m.offer({ title: "TOTEM export drops the bio-based flag", body: "Seen while exporting.", kind: "correction", target: "notes/40_LIBRARY/a.md" }))
      .toContain("augment_memory/offers/2026-09-27-totem-export-drops-the-bio-based-flag.md");
    const off = new Memory(repo, settingsFrom({ memory: { enabled: false } }), () => NOW, BY);
    await expect(off.add({ type: "tool", title: "x", summary: "y" })).rejects.toThrow(/disabled/);
  });

  it("refuses a body past the cap and keeps index.md in step with every write", async () => {
    await expect(m.add({ type: "procedure", title: "Whole skill pasted", summary: "x", body: "a".repeat(3001) })).rejects.toThrow(/3000 at most.*skill's reference/);
    await m.add({ type: "tool", title: "Coda canvas cells", summary: "Canvas cells via the per-cell URI" });
    expect(repo.files.get("augment_memory/index.md")!.text).toContain("Canvas cells via the per-cell URI");
    await m.update("coda-canvas-cells", { summary: "Canvas cells only through the per-cell URI" });
    const idx = repo.files.get("augment_memory/index.md")!.text;
    expect(idx).toContain("Canvas cells only through the per-cell URI");
    expect(idx).not.toContain("Canvas cells via the per-cell URI");
    await expect(m.update("coda-canvas-cells", { body: "b".repeat(3001) })).rejects.toThrow(/3000 at most/);
  });

  it("agrees with its own token measure on a card read back", async () => {
    await m.add({ type: "tool", title: "Card one here", summary: "first summary line", keywords: "alpha" });
    const [c] = await m.cards();
    expect(cardTokens(c.fm)).toEqual(tokens("Card one here first summary line alpha"));
  });
});

describe("vault", () => {
  it("reads the wiki and in-scope sources, and refuses the rest with the reason", async () => {
    const repo = vaultRepo({
      "augment_wiki/concept/pace-layering.md": "---\ntype: concept\n---\nWiki.",
      "notes/40_LIBRARY/Pace layering.md": "---\naugment: \"#processed\"\n---\nSource.",
      "notes/40_LIBRARY/Tagged.md": "---\naugment: \"#excluded\"\n---\nNo.",
      "notes/40_LIBRARY/Excluded thing.md": "No.",
      "notes/40_LIBRARY/private/x.md": "No.",
      "notes/_inbox/y.md": "Fresh capture.",
      "notes/_inbox/q.md": "---\naugment: \"#excluded\"\n---\nNo.",
      "notes/NEW/z.md": "No.",
    });
    expect(await vault.read(repo, "augment_wiki/concept/pace-layering.md")).toContain("Wiki.");
    expect(await vault.read(repo, "notes/40_LIBRARY/Pace layering.md")).toContain("Source.");
    await expect(vault.read(repo, "notes/40_LIBRARY/Tagged.md")).rejects.toThrow(/#excluded/);
    await expect(vault.read(repo, "notes/40_LIBRARY/Excluded thing.md")).rejects.toThrow(/#excluded/);
    await expect(vault.read(repo, "notes/40_LIBRARY/private/x.md")).rejects.toThrow(/rules out of scope/);
    expect(await vault.read(repo, "notes/_inbox/y.md")).toBe("Fresh capture.");
    await expect(vault.read(repo, "notes/_inbox/q.md")).rejects.toThrow(/#excluded/);
    await expect(vault.read(repo, "notes/NEW/z.md")).rejects.toThrow(/not ruled on/);
    await expect(vault.read(repo, "notes/40_LIBRARY/../PERSONAL/d.md")).rejects.toThrow(/not a vault path/);
    await expect(vault.read(repo, "augment_wiki/config.yaml")).rejects.toThrow(/markdown/);
  });

  it("reads a skill's files under the declared skills root, though the root is out of the wiki's scope", async () => {
    const repo = vaultRepo({
      "notes/ASSETS/skills/client-socials/SKILL.md": "---\nname: client-socials\n---\nThin.",
      "notes/ASSETS/skills/client-socials/references/VOICE.md": "Voice rules.",
      "notes/ASSETS/skillset/x.md": "No.",
    });
    expect(await vault.read(repo, "notes/ASSETS/skills/client-socials/references/VOICE.md")).toBe("Voice rules.");
    expect(await vault.read(repo, "notes/ASSETS/skills/client-socials/SKILL.md")).toContain("Thin.");
    await expect(vault.read(repo, "notes/ASSETS/skillset/x.md")).rejects.toThrow(/not ruled on/);
    expect(vault.skillsRoot({ skills: { root: "../etc" } })).toBe("");
  });

  it("searches wiki titles and in-scope source paths only", async () => {
    const out = await vault.search(vaultRepo(), "pace layering");
    expect(out).toContain("augment_wiki/concept/pace-layering.md");
    expect(out).toContain("notes/40_LIBRARY/Pace layering.md");
    expect(out).not.toContain("PERSONAL");
    expect(out.indexOf("augment_wiki")).toBeLessThan(out.indexOf("notes/40_LIBRARY"));
  });

  it("captures into the inbox, create-only, marked by authorship", async () => {
    const repo = vaultRepo();
    const r = await vault.capture(repo, { title: "Site visit: roof / gutters", body: "Moss on the north slope.", authorship: "model", provenance: "Drafted from the person's voice memo." }, NOW, BY);
    expect(r).toContain("notes/_inbox/Site visit roof gutters.md");
    const text = (await repo.read("notes/_inbox/Site visit roof gutters.md"))!.text;
    expect(text).toBe(`---\naugment: "#to-process"\ncreated: ${NOW}\nupdated: ${NOW}\nassisted_by: ${BY}\n---\n\n# Site visit: roof / gutters\n\n> [!ai] ${BY}, 2026-09-27\n> Drafted from the person's voice memo.\n\nMoss on the north slope.\n`);
    await expect(vault.capture(repo, { title: "Site visit: roof / gutters", body: "again", authorship: "model" }, NOW, BY)).rejects.toThrow(/exists already/);
    await vault.capture(repo, { title: "My own words", body: "Mine.", authorship: "person" }, NOW, BY);
    const mine = (await repo.read("notes/_inbox/My own words.md"))!.text;
    expect(mine).not.toContain("assisted_by");
    expect(mine).not.toContain("[!ai]");
  });

  it("keeps a body's own title and provenance instead of adding a second of each", async () => {
    const repo = vaultRepo();
    await vault.capture(repo, { title: "Plan", body: "# Plan for the roof\n\n> [!ai] augment/connector, 2026-09-27\n> From the call.\n\nText.", authorship: "model" }, NOW, BY);
    const both = (await repo.read("notes/_inbox/Plan.md"))!.text;
    expect(both.match(/^# /gm)).toHaveLength(1);
    expect(both.match(/\[!ai\]/g)).toHaveLength(1);
    expect(both).toContain("# Plan for the roof\n\n> [!ai]");
    await vault.capture(repo, { title: "Titled", body: "# Titled note\n\nText.", authorship: "model", provenance: "From a memo." }, NOW, BY);
    expect((await repo.read("notes/_inbox/Titled.md"))!.text).toContain(`---\n\n# Titled note\n\n> [!ai] ${BY}, 2026-09-27\n> From a memo.\n\nText.\n`);
    await vault.capture(repo, { title: "Mine titled", body: "# Mine\n\nWords.", authorship: "person" }, NOW, BY);
    expect((await repo.read("notes/_inbox/Mine titled.md"))!.text).toContain("---\n\n# Mine\n\nWords.\n");
  });
});

describe("config sections", () => {
  it("parses the sections the connector reads exactly as the whole file", async () => {
    const { parse } = await import("yaml");
    const full = parse(CONFIG) as Record<string, unknown>;
    const part = parse(vault.configSections(CONFIG)) as Record<string, unknown>;
    for (const k of ["scope", "source_root", "memory"]) expect(part[k]).toEqual(full[k]);
    expect(part.house_language).toBeUndefined();
  });
});

describe("search.json", () => {
  const withSearch = () => vaultRepo({ "augment_wiki/search.json": SEARCH });

  it("finds a note by an alias in its sources' language, accents or not", async () => {
    for (const q of ["réemploi", "reemploi", "hergebruik"]) {
      expect(await vault.search(withSearch(), q)).toContain("augment_wiki/concept/regional-reuse-channels.md");
    }
    expect(await vault.search(withSearch(), "tempolagen")).toContain("pace-layering.md");
  });

  it("ranks the note above its source and never lists an out-of-scope source", async () => {
    const out = await vault.search(withSearch(), "pace layering");
    expect(out.indexOf("augment_wiki/concept/pace-layering.md")).toBeLessThan(out.indexOf("notes/40_LIBRARY/Pace layering.md"));
    expect(out).toContain("cited by 1 note(s)");
    expect(out).not.toContain("PERSONAL");
  });

  it("falls back to index.jsonl when search.json is absent", async () => {
    const out = await vault.search(vaultRepo(), "pace layering");
    expect(out).toContain("augment_wiki/concept/pace-layering.md");
    expect(await vault.search(vaultRepo(), "reemploi")).toMatch(/^nothing in the index matches/);
  });

  it("warns on a capture that looks like a note already there, and still writes it", async () => {
    const repo = withSearch();
    const r = await vault.capture(repo, { title: "Pace layering orders change", body: "x", authorship: "model" }, NOW, BY);
    expect(r).toContain("captured notes/_inbox/Pace layering orders change.md");
    expect(r).toMatch(/Possible duplicates already in the vault: augment_wiki\/concept\/pace-layering.md/);
    const clean = await vault.capture(repo, { title: "Rainwater cistern sizing", body: "x", authorship: "model" }, NOW, BY);
    expect(clean).not.toContain("Possible duplicates");
  });
});

describe("mcp", () => {
  const ctx = () => ({ repo: vaultRepo(), now: () => NOW, by: BY });
  const post = (body: unknown) => new Request("https://x/mcp", { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } });

  it("initialises, lists tools, and answers a notification with 202", async () => {
    const init = await (await serve(post({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18" } }), ctx())).json() as any;
    expect(init.result.protocolVersion).toBe("2025-06-18");
    expect(init.result.instructions).toMatch(/would this still matter/);
    const list = await (await serve(post({ jsonrpc: "2.0", id: 2, method: "tools/list" }), ctx())).json() as any;
    expect(list.result.tools.map((t: any) => t.name)).toEqual(TOOLS.map((t) => t.name));
    expect((await serve(post({ jsonrpc: "2.0", method: "notifications/initialized" }), ctx())).status).toBe(202);
    expect((await serve(new Request("https://x/mcp"), ctx())).status).toBe(405);
  });

  it("returns refusals as tool errors, and activates", async () => {
    const r = await (await serve(post({ jsonrpc: "2.0", id: 3, method: "tools/call", params: { name: "vault_read", arguments: { path: "notes/PERSONAL/d.md" } } }), ctx())).json() as any;
    expect(r.result.isError).toBe(true);
    expect(r.result.content[0].text).toMatch(/^REFUSED: /);
    const a = await (await serve(post([{ jsonrpc: "2.0", id: 4, method: "tools/call", params: { name: "activate", arguments: {} } }]), ctx())).json() as any;
    expect(a[0].result.content[0].text).toMatch(/commit abcdef1/);
    expect(a[0].result.content[0].text).toContain("No author: is set");
    const named = { repo: new FakeRepo({ "augment_wiki/config.yaml": CONFIG + "author: mdh\n", "augment_wiki/index.jsonl": INDEX }), now: () => NOW, by: BY };
    vault.clearCache();
    const b = await (await serve(post({ jsonrpc: "2.0", id: 5, method: "tools/call", params: { name: "activate", arguments: {} } }), named)).json() as any;
    expect(b.result.content[0].text).toContain("The person is mdh");
    expect(a[0].result.content[0].text).toContain(`serves ${TOOLS.length} tools: ${TOOLS.map((t) => t.name).join(", ")}.`);
  });
});
