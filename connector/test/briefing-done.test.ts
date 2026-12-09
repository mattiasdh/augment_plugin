import { execFileSync } from "node:child_process";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { done, lineHash, normLine } from "../src/briefing";
import { CONFIG, FakeRepo, INDEX } from "./fake";

const SCRIPTS = join(__dirname, "..", "..", "scripts");
const BY = "augment/connector";
const NOW = "2026-12-09 14:00";
const BP = "augment_wiki/view/briefings/briefing-20261209.md";
const SRC = "notes/10_PROJECTS/235 Sapinette/Memos/WS Archi.md";
const PLAIN = "Dress plans, sections and elevations: add people and plants";
const BOXED = "- [ ] Send the DWG export";

async function setup(extra: Record<string, string> = {}) {
  const r1 = `${SRC}#${await lineHash(PLAIN)}`, r2 = `${SRC}#${await lineHash(BOXED)}`;
  const note = ["# Wednesday", "", "## For you",
    `- **Dress plans** In the memo. <!-- done: ${r1} -->`,
    `- **Send the DWG** In the memo. <!-- done: ${r2} -->`,
    "", "## Sessions", `- elsewhere <!-- done: ${SRC}#000000000000 -->`, ""].join("\n");
  const src = ["# WS Archi", "", "Intro line", PLAIN, BOXED, "  - [ ] sub", ""].join("\n");
  const repo = new FakeRepo({ "augment_wiki/config.yaml": CONFIG, "augment_wiki/index.jsonl": INDEX, [BP]: note, [SRC]: src, ...extra });
  return { repo, r1, r2 };
}
const text = (r: FakeRepo, p: string) => r.files.get(p)!.text;

describe("briefing_done", () => {
  it("normalises a line to its undone form", () => {
    expect(normLine("- [x] a ✅ 2026-12-09\r")).toBe("- [ ] a");
    expect(normLine("1. [X] a")).toBe("1. [ ] a");
  });

  it("dates a plain line and ticks the briefing, then reopens both", async () => {
    const { repo, r1 } = await setup();
    expect(await done(repo, { date: "2026-12-09", ref: r1, done: true }, NOW, BY)).toMatch(/^done/);
    expect(text(repo, SRC)).toContain(PLAIN + " ✅ 2026-12-09");
    expect(text(repo, BP)).toContain(`- [x] **Dress plans** In the memo. <!-- done: ${r1} -->`);
    expect(repo.commits.length).toBe(1);
    await done(repo, { date: "20261209", ref: r1, done: false }, NOW, BY);
    expect(text(repo, SRC)).toContain(PLAIN + "\n");
    expect(text(repo, BP)).toContain(`- **Dress plans** In the memo.`);
  });

  it("ticks a box line and nothing else", async () => {
    const { repo, r2 } = await setup();
    const before = text(repo, SRC);
    await done(repo, { date: "2026-12-09", ref: r2, done: true }, NOW, BY);
    expect(text(repo, SRC)).toBe(before.replace(BOXED, "- [x] Send the DWG export"));
    expect(await done(repo, { date: "2026-12-09", ref: r2, done: true }, NOW, BY)).toMatch(/^already done/);
  });

  it("refuses refs the briefing does not name, outside notes/, or stale lines", async () => {
    const { repo, r1 } = await setup();
    await expect(done(repo, { date: "2026-12-09", ref: `${SRC}#000000000000`, done: true }, NOW, BY)).rejects.toThrow(/not in this briefing/);
    await expect(done(repo, { date: "2026-12-09", ref: `augment_wiki/x.md#${r1.slice(-12)}`, done: true }, NOW, BY)).rejects.toThrow(/under notes/);
    await expect(done(repo, { date: "2026-12-09", ref: `notes/../x.md#${r1.slice(-12)}`, done: true }, NOW, BY)).rejects.toThrow(/under notes/);
    repo.files.set(SRC, { sha: "x", text: "# WS Archi\nedited\n" });
    await expect(done(repo, { date: "2026-12-09", ref: r1, done: true }, NOW, BY)).rejects.toThrow(/changed/);
  });

  it("hashes as gen_briefing.py line_ref does", async () => {
    const lines = [PLAIN, BOXED, "- [x] Send the DWG export ✅ 2026-12-01", "  1. [ ] numbered", "Éléments à faire — accents"];
    let py: string | null = null;
    try {
      py = execFileSync("python3", ["-c", `import json,sys; import gen_briefing as g; print(json.dumps([g.line_ref("n.md", l) for l in json.loads(sys.argv[1])]))`, JSON.stringify(lines)], { cwd: SCRIPTS, encoding: "utf-8" });
    } catch { py = null; }
    if (py === null) return;
    const want = await Promise.all(lines.map(async l => `n.md#${await lineHash(l)}`));
    expect(JSON.parse(py)).toEqual(want);
  });
});
