import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { serve } from "../src/mcp";
import { PROFILE_VERSION, validateEntry } from "../src/profile";
import * as vault from "../src/vault";
import * as w from "../src/write";
import { CONFIG, FakeRepo, INDEX } from "./fake";

const ROOT = join(__dirname, "..", "..");
const SCRIPTS = join(ROOT, "scripts");
const FIXTURES = join(ROOT, "tests", "fixtures", "ledger");
const NOW = "2026-10-03 09:15";
const BY = "augment/connector";

type Fixture = Record<string, unknown>;
function load(dir: string): [string, Fixture][] {
  return readdirSync(join(FIXTURES, dir)).filter((f) => f.endsWith(".json")).sort()
    .map((f) => [f, JSON.parse(readFileSync(join(FIXTURES, dir, f), "utf-8")) as Fixture]);
}
function strip(f: Fixture): [Record<string, unknown>, string[]] {
  const { _expect, ...entry } = f;
  return [entry, (_expect as string[] | undefined) ?? []];
}

describe("parity: the connector refuses and accepts what scripts/ledger.py does", () => {
  const valid = load("valid"), invalid = load("invalid");
  it("finds the shared fixtures", () => {
    expect(valid.length).toBeGreaterThan(10);
    expect(invalid.length).toBeGreaterThan(10);
  });
  for (const [name, f] of valid) {
    it(`parity: valid fixture ${name} -> []`, () => expect(validateEntry(strip(f)[0])).toEqual([]));
  }
  for (const [name, f] of invalid) {
    it(`parity: invalid fixture ${name} -> each _expect substring present`, () => {
      const [entry, expect_] = strip(f);
      const problems = validateEntry(entry);
      expect(problems.length, `${name} must be refused`).toBeGreaterThan(0);
      expect(expect_.length, `${name} must say what it expects`).toBeGreaterThan(0);
      for (const want of expect_) expect(problems.some((p) => p.includes(want)), `${name}: ${want} in ${JSON.stringify(problems)}`).toBe(true);
    });
  }
  it("exports the profile's version", () => expect(PROFILE_VERSION).toBe(JSON.parse(readFileSync(join(ROOT, "schema", "write-profile.json"), "utf-8")).version));
});

// Entries that probe the places a port could drift: full matches, trailing newlines, booleans as
// counts, Unicode digits, the dot, whitespace-only text, unknown kinds, non-objects.
const SRC = { id: "notes/a.md", kind: "note", hash: "0a1b2c3d", status: "processed", processed: "2026-11-20", produced: [] as unknown[] };
const WIKI = { id: "augment_wiki/concept/x.md", type: "concept", kind: "principle", title: "T", status: "#current", compiled: "2026-11-20", compiled_from: [] as unknown[], flags: 0 };
const RUN = { id: "dream-run-2026-12-03", kind: "dream_run", ran: "2026-12-03" };
const PROMO = { id: "promotion:aa_memory/conventions/a.md#k", kind: "promotion", item: "augment_wiki/concept/a.md", aa_path: "aa_memory/conventions/a.md", item_hash: "0a1b2c3d", state: "queued", date: "2026-12-03" };
const PROBES: unknown[] = [
  SRC, { ...SRC, id: "notes/a.md\n" }, { ...SRC, id: "notes/a\r.md" }, { ...SRC, id: "notes/a\u2028b.md" }, { ...SRC, id: "/notes/a.md" },
  { ...SRC, id: "   " }, { ...SRC, id: "\u001f" }, { ...SRC, id: "\ufeff" }, { ...SRC, processed: "\uff12\uff10\uff12\uff16-11-20" }, { ...SRC, processed: "2026-11-20 10:00" },
  { ...SRC, produced: ["augment_wiki/a.md", "notes/x.md"] }, { ...SRC, produced: "augment_wiki/a.md" }, { ...SRC, produced: [1] },
  { ...SRC, run: "dream-2026-12-03" }, { ...SRC, run: "dream-2026-12-03\n" }, { ...SRC, auto: false }, { ...SRC, auto: 1 },
  { ...SRC, status: "renamed", renamed_to: "notes/b.md", renamed: "2026-11-21" }, { ...SRC, status: "excluded", declared: "2026-11-02" },
  { ...SRC, kind: "bogus" }, { ...SRC, hash: 12345678 }, { ...SRC, note: null },
  { id: "notes/a.md", kind: "note" }, { id: 5 }, { id: ["augment_wiki/a.md"], type: "concept" }, {}, [], null, "x", 7,
  WIKI, { ...WIKI, flags: true }, { ...WIKI, flags: 2.0 }, { ...WIKI, flags: -1 }, { ...WIKI, flags: "1" }, { ...WIKI, flags: 1e30 },
  { ...WIKI, title: "  \t " }, { ...WIKI, type: "tension", kind: undefined }, { ...WIKI, type: "tension" }, { ...WIKI, type: "bogus" },
  { ...WIKI, compiled_from: [{ source: "notes/a.md", hash: "0a1b2c3d", extra: 1 }, "x", { source: "augment_wiki/a.md", hash: "ZZ" }] },
  { ...WIKI, compiled_from: "none" }, { ...WIKI, rewrote: { from: "a", to: "b", count: 1 } }, { ...WIKI, rewrote: { from: "a", to: "b", count: true } },
  { ...WIKI, rewrote: [1] }, { ...WIKI, rewrote: { from: "a" } }, { ...WIKI, keep_citation: ["notes/a.md", "augment_wiki/b.md"] },
  { ...WIKI, flag_log: [{ any: "thing" }], retired: true, aliases: ["a"], prev: [] }, { ...WIKI, status: "#nope", compiled: "2026-1-1" },
  RUN, { ...RUN, ran: "2026-12-03 07:30" }, { ...RUN, ran: "2026-12-03 7:30" }, { ...RUN, kind: "dream_run\n" }, { ...RUN, extra: { open: true } },
  { ...RUN, id: "dream-run-2026-12-03b" }, { ...RUN, id: "dream-run-2026-12-03-x-1", kind: "dream_run" }, { ...RUN, id: "x-run-2026-12-03" },
  { ...RUN, id: "dream-run-2026-12-03\n" }, { ...RUN, id: "Dream-run-2026-12-03", kind: "Dream_run" }, { ...RUN, date: "2026-12-03" },
  { id: "comment-run-2026-10-03-a", kind: "comment_run", ran: "2026-10-03", source: "n.md", restaled: [] },
  { id: "notes/a.md", event: "comment", date: "2026-11-20" }, { id: "notes/a.md", event: "flag", date: "2026-11-20" }, { id: "notes/a.md", event: "comment" },
  { id: "notes/a.md", event: "comment", date: "2026-11-20", restales: ["augment_wiki/a.md", "notes/b.md"], by: "x", note: "y", more: 1 },
  { id: "restyle-queue", kind: "restyle", declared: "2026-11-20", batch: 3, pending: ["a"], done: [], completed: 1.0, closed: "2026-11-21" },
  PROMO, { ...PROMO, item_hash: "" }, { ...PROMO, item_hash: "", state: "linked" }, { ...PROMO, item_hash: "0a1b2c3d\n", state: "linked" }, { ...PROMO, state: "moved" },
  { ...PROMO, state: "moved", to: "augment_wiki/concept/y.md" }, { ...PROMO, state: "open" }, { ...PROMO, id: "promotion:notes/x.md#k" }, { ...PROMO, id: "promotion:aa_memory/a.md#k\n" },
  { ...PROMO, aa_path: "aa_memory/other.md" }, { ...PROMO, mr_iid: true }, { ...PROMO, mr_iid: 4.0 }, { ...PROMO, check: [1] }, { ...PROMO, check: { errors: 0 } }, { ...PROMO, extra: 1 },
  { id: "augment_wiki/concept/x.md", kind: "promotion", state: "queued" },
  { id: "restyle-queue", kind: "restyle", batch: 3.5, retired: false }, { id: "scope", kind: "scope", retired: true },
];

const havePython = existsSync(join(SCRIPTS, "ledger.py")) && (() => { try { execFileSync("python3", ["-c", "1"]); return true; } catch { return false; } })();

describe.runIf(havePython)("parity: problem lists equal ledger.validate's, message for message", () => {
  const all: [string, unknown][] = [
    ...load("valid").map(([n, f]) => [`valid/${n}`, strip(f)[0]] as [string, unknown]),
    ...load("invalid").map(([n, f]) => [`invalid/${n}`, strip(f)[0]] as [string, unknown]),
    ...PROBES.map((p, i) => [`probe ${i}`, p] as [string, unknown]),
  ];
  it("agrees on every fixture and probe", () => {
    const wire = JSON.stringify(all.map(([, e]) => (e === undefined ? null : e)));
    const out = execFileSync("python3", ["-c", `import json, sys, ledger
print(json.dumps([ledger.validate(e) for e in json.load(sys.stdin)]))`], { cwd: SCRIPTS, encoding: "utf-8", input: wire });
    const want = JSON.parse(out) as string[][];
    // JSON.stringify drops undefined-valued keys, so the TypeScript side validates the round-tripped entry.
    const got = JSON.parse(wire).map((e: unknown) => validateEntry(e));
    for (let i = 0; i < all.length; i++) {
      // 1.0 and 1 are the same number once parsed in JavaScript; Python prints the float with its point.
      const norm = (xs: string[]) => xs.map((x) => x.replace(/(\d)\.0\b/g, "$1"));
      expect(norm(got[i]), all[i][0]).toEqual(norm(want[i]));
    }
  });
});

// ledger.infer_kind raises TypeError on an unhashable kind (a list or object); the connector refuses it with a problem instead.
describe("an unhashable kind", () => {
  it("is refused, not a crash", () => {
    expect(validateEntry({ ...SRC, kind: ["note"] })).toContain("kind must be string, got ['note']");
    expect(validateEntry({ ...SRC, kind: { a: 1 } }).length).toBeGreaterThan(0);
  });
});

function repoWith(extra: Record<string, string> = {}) {
  return new FakeRepo({ "augment_wiki/config.yaml": CONFIG + "author: mdh\n", "augment_wiki/index.jsonl": INDEX, ...extra });
}
const parked = (repo: FakeRepo) => [...repo.files.keys()].filter((p) => p.startsWith("augment_wiki/history.pending/"));

describe("the connector's ledger writes", () => {
  beforeEach(() => vault.clearCache());

  it("appendHistory refuses a wiki entry without compiled_from and parks nothing", async () => {
    const repo = repoWith();
    const { compiled_from: _drop, ...bad } = WIKI;
    await expect(w.appendHistory(repo, [SRC, bad], NOW, BY)).rejects.toThrow(/entry 2 \(augment_wiki\/concept\/x\.md\): missing required key 'compiled_from'/);
    expect(parked(repo)).toEqual([]);
    expect(repo.commits).toEqual([]);
  });

  it("appendHistory lists every problem of every entry", async () => {
    const repo = repoWith();
    const err = await w.appendHistory(repo, [{ kind: "note" }, { ...SRC, hash: "short", colour: "blue" }, "x"], NOW, BY).catch((e) => e);
    expect(err).toBeInstanceOf(Error);
    for (const want of ["entry 1 (no id): missing required key 'id'", "entry 2 (notes/a.md): hash: 'short' does not match", "entry 2 (notes/a.md): unexpected key 'colour'", "entry 3 (not an object): entry is not a JSON object"])
      expect(err.message, want).toContain(want);
    expect(parked(repo)).toEqual([]);
  });

  it("appendHistory parks valid entries", async () => {
    const repo = repoWith();
    expect(await w.appendHistory(repo, [SRC, RUN], NOW, BY)).toMatch(/history\.pending\/202610030915-\w+\.jsonl/);
    expect(parked(repo)).toHaveLength(1);
  });

  it("comment_run entry from source_callout validates", async () => {
    const repo = repoWith({ "notes/40_LIBRARY/Pace layering.md": "---\naugment: \"#processed #linked\"\n---\n# Title\n\nBody.\n", "notes/40_LIBRARY/###.md": "# Symbols\n\nBody.\n" });
    await w.sourceCallout(repo, { path: "notes/40_LIBRARY/Pace layering.md", text: "An observation." }, NOW, BY);
    await w.sourceCallout(repo, { path: "notes/40_LIBRARY/###.md", text: "Another." }, NOW, BY);
    const entries = parked(repo).map((p) => JSON.parse(repo.files.get(p)!.text));
    expect(entries).toHaveLength(2);
    for (const e of entries) {
      expect(e.kind).toBe("comment_run");
      expect(validateEntry(e)).toEqual([]);
    }
  });

  it("source_set writes only the five statuses", async () => {
    const repo = repoWith({ "notes/40_LIBRARY/a.md": "---\naugment: \"#to-process\"\n---\n# A\n" });
    for (const v of ["#processed #linked", "#processed #unlinked", "#excluded", "#held", "#to-process"])
      await w.sourceSet(repo, { path: "notes/40_LIBRARY/a.md", key: "augment", value: v }, BY);
    for (const v of ["#processed", "#linked", "#processed  #linked", "#x", "processed", "#linked #processed"])
      await expect(w.sourceSet(repo, { path: "notes/40_LIBRARY/a.md", key: "augment", value: v }, BY), v).rejects.toThrow(/augment must be one of #to-process, #held, #excluded, #processed #linked, #processed #unlinked/);
    await w.sourceSet(repo, { path: "notes/40_LIBRARY/a.md", key: "updated", value: "2026-10-03 09:15" }, BY);
  });

  it("activate prints the profile version", async () => {
    const ctx = { repo: repoWith(), now: () => NOW, by: BY };
    const r = await (await serve(new Request("https://x/mcp", { method: "POST", body: JSON.stringify({ jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "activate", arguments: {} } }), headers: { "Content-Type": "application/json" } }), ctx)).json() as any;
    expect(r.result.content[0].text).toMatch(new RegExp(`^write profile v${PROFILE_VERSION}$`, "m"));
  });
});
