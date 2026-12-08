import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { setMark, tick } from "../src/briefing";
import * as w from "../src/write";
import { CONFIG, FakeRepo, INDEX } from "./fake";

const SCRIPTS = join(__dirname, "..", "..", "scripts");
const BY = "augment/connector";
const PATH = "augment_wiki/view/briefings/briefing-20261208.md";

const NOTE = [
  "# Briefing 8 December",
  "",
  "- [ ] Q-261206-2 r2 · outside the section, never touched",
  "",
  "## Your three",
  "- [ ] Q-261206-2 r2 · 3 files deleted under notes/40_LIBRARY/Fire · recommend approve: keep citations",
  "  - my own sub-bullet, kept",
  "- CV-261204-1 r1 · a-note gets Keyword another-note · recommend hold: needs a talk · answer in a sweep",
  "- MB-261203-4 r1 · a split of one note · recommend hold: needs the target notes · answer in a sweep",
  "",
  "Tick: [x] approve, [-] reject, [>] hold. Unticked lines stay open.",
  "",
  "---",
  "- [ ] Q-261207-1 r1 · after the rule",
  "",
].join("\n");

const LINE = "- [ ] Q-261206-2 r2 · 3 files deleted under notes/40_LIBRARY/Fire · recommend approve: keep citations";

function diffs(a: string, b: string): number {
  const x = a.split("\n"), y = b.split("\n");
  expect(y.length).toBe(x.length);
  return x.filter((l, i) => l !== y[i]).length;
}

function repo(extra: Record<string, string> = {}) {
  return new FakeRepo({ "augment_wiki/config.yaml": CONFIG, "augment_wiki/index.jsonl": INDEX, [PATH]: NOTE, ...extra });
}

describe("setMark", () => {
  it("ticks one box and nothing else", () => {
    const out = setMark(NOTE, "Q-261206-2", 2, "approve");
    expect(diffs(NOTE, out)).toBe(1);
    expect(out).toContain(LINE.replace("- [ ]", "- [x]"));
    expect(out).toContain("- [ ] Q-261206-2 r2 · outside the section, never touched");
  });

  it("writes each mark, and moves an existing one", () => {
    expect(setMark(NOTE, "Q-261206-2", 2, "reject")).toContain("- [-] Q-261206-2 r2 ·");
    expect(setMark(NOTE, "Q-261206-2", 2, "hold")).toContain("- [>] Q-261206-2 r2 ·");
    const x = setMark(NOTE, "Q-261206-2", 2, "approve");
    expect(setMark(x, "Q-261206-2", 2, "clear")).toBe(NOTE);
    const h = setMark(x, "Q-261206-2", 2, "hold");
    expect(h).toContain("- [>] Q-261206-2 r2 ·");
    expect(diffs(NOTE, h)).toBe(1);
  });

  it("keeps the owner's words after the line and under it byte for byte", () => {
    const mine = NOTE.replace(LINE, LINE + " — but ask Jan first  ");
    const out = setMark(mine, "Q-261206-2", 2, "approve");
    expect(out).toContain("- [x] Q-261206-2 r2 · 3 files deleted under notes/40_LIBRARY/Fire · recommend approve: keep citations — but ask Jan first  ");
    expect(out).toContain("\n  - my own sub-bullet, kept\n");
    expect(diffs(mine, out)).toBe(1);
  });

  it("refuses a stale revision, a sweep-only line, an absent id, a bad mark", () => {
    expect(() => setMark(NOTE, "Q-261206-2", 3, "approve")).toThrow("Q-261206-2 is at r2 in the note, the page showed r3: reload the page");
    expect(() => setMark(NOTE, "CV-261204-1", 1, "approve")).toThrow(/answer in a sweep/);
    expect(() => setMark(NOTE, "Q-261207-1", 1, "approve")).toThrow(/not in Your three/);
    expect(() => setMark(NOTE, "Q-261206-2", 2, "maybe")).toThrow(/mark/);
    for (const bad of ["toString", "__proto__", "constructor"]) expect(() => setMark(NOTE, "Q-261206-2", 2, bad)).toThrow(/mark must be/);
    expect(() => setMark(NOTE, "nonsense", 2, "approve")).toThrow(/id/);
  });

  it("refuses a box holding an unknown mark", () => {
    const odd = NOTE.replace(LINE, LINE.replace("- [ ]", "- [xx]"));
    expect(() => setMark(odd, "Q-261206-2", 2, "approve")).toThrow(/unknown mark/);
  });
});

describe("tick", () => {
  it("commits one change to exactly that path", async () => {
    const r = repo();
    const before = new Map(r.files);
    const msg = await tick(r, { date: "2026-12-08", id: "Q-261206-2", rev: 2, mark: "approve" }, BY);
    expect(msg).toBe(`ticked Q-261206-2 r2 approve in ${PATH}`);
    expect(r.commits).toHaveLength(1);
    expect(r.commits[0]).toMatch(/^TICK: Q-261206-2 r2 approve in briefing-20261208\n\nAssisted-by: augment\/connector$/);
    for (const [p, f] of r.files) if (p !== PATH) expect(f).toBe(before.get(p));
    expect(diffs(NOTE, r.files.get(PATH)!.text)).toBe(1);
    await tick(r, { date: "20261208", id: "Q-261206-2", rev: 2, mark: "hold" }, BY);
    expect(r.files.get(PATH)!.text).toContain("- [>] Q-261206-2 r2 ·");
  });

  it("ticks a CRLF note and keeps its line endings byte for byte", async () => {
    const crlf = NOTE.replace(/\n/g, "\r\n");
    const r = repo({ [PATH]: crlf });
    await tick(r, { date: "2026-12-08", id: "Q-261206-2", rev: 2, mark: "approve" }, BY);
    expect(r.files.get(PATH)!.text).toBe(crlf.replace(LINE, LINE.replace("- [ ]", "- [x]")));
  });

  it("commits nothing when the box already holds the mark", async () => {
    const r = repo();
    await tick(r, { date: "2026-12-08", id: "Q-261206-2", rev: 2, mark: "hold" }, BY);
    const msg = await tick(r, { date: "2026-12-08", id: "Q-261206-2", rev: 2, mark: "hold" }, BY);
    expect(msg).toBe(`already hold: Q-261206-2 r2 in ${PATH}`);
    expect(r.commits).toHaveLength(1);
  });

  it("refuses a date without a briefing, and a date that is not one, writing nothing", async () => {
    const r = repo();
    await expect(tick(r, { date: "2026-12-12", id: "Q-261206-2", rev: 2, mark: "approve" }, BY)).rejects.toThrow("no briefing for 2026-12-12");
    await expect(tick(r, { date: "../x", id: "Q-261206-2", rev: 2, mark: "approve" }, BY)).rejects.toThrow(/date/);
    expect(r.commits).toHaveLength(0);
  });

  it("vault_write and vault_edit still refuse the briefing", async () => {
    const r = repo();
    await expect(w.write(r, { path: PATH, content: NOTE.replace("[ ]", "[x]") }, "2026-12-08", BY)).rejects.toThrow(/briefing_tick/);
    await expect(w.edit(r, { path: PATH, old: "- [ ] Q-261206-2 r2 · 3", new: "- [x] Q-261206-2 r2 · 3" }, "2026-12-08", BY)).rejects.toThrow(/wiki note/);
    expect(r.commits).toHaveLength(0);
  });
});

function python(code: string): string | null {
  try { return execFileSync("python3", ["-c", code], { cwd: SCRIPTS, encoding: "utf-8" }); } catch { return null; }
}
const havePython = existsSync(join(SCRIPTS, "_ticks.py")) && python("import _ticks") !== null;

describe.runIf(havePython)("setMark agrees with _ticks.py", () => {
  it("parses the written line as the mark it set", () => {
    const out = setMark(NOTE, "Q-261206-2", 2, "approve");
    const got = python(`import _ticks, json\nprint(json.dumps(_ticks.parse(${JSON.stringify(out)})))`);
    const items = JSON.parse(got!);
    expect(items[0]).toMatchObject({ id: "Q-261206-2", rev: 2, verdict: "approve", boxed: true });
  });
});
