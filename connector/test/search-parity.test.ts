import { readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import * as vault from "../src/vault";
import { CONFIG, FakeRepo } from "./fake";

// The same two fixture files tests/test_vault_query.py reads: a synthetic search.json and, for each
// query, the ordered note ids with their scores. scripts/vault_query.py must rank them identically.
const FIXTURES = join(__dirname, "..", "..", "tests", "fixtures", "search");
const SEARCH = readFileSync(join(FIXTURES, "search.json"), "utf-8");
const CASES: { query: string; hits: { id: string; score: number }[] }[] = JSON.parse(readFileSync(join(FIXTURES, "queries.json"), "utf-8"));

// The same queries with the sources on: notes and sources in one list, by score, notes before sources on a tie.
// (The Python side widens a query that no note carries to the notes citing a matching source; those cases are not here.)
const WITH_SOURCES: { query: string; hits: { id: string; score: number; type: "note" | "source" }[] }[] =
  JSON.parse(readFileSync(join(FIXTURES, "queries-with-sources.json"), "utf-8"));

beforeEach(() => vault.clearCache());

describe("search parity with scripts/vault_query.py", () => {
  const repo = () => new FakeRepo({ "augment_wiki/config.yaml": CONFIG, "augment_wiki/search.json": SEARCH });

  it.each(CASES.map((c) => [c.query, c] as const))("ranks %s as the fixture says", async (_q, c) => {
    const out = await vault.search(repo(), c.query, { sources: false, limit: 100 });
    if (!c.hits.length) {
      expect(out).toMatch(/^nothing matches/);
      return;
    }
    const got = out.split("\n").map((l) => /^\s*(\d+)\s{2}(\S+)\s{2}\[/.exec(l)).filter((m) => m).map((m) => ({ id: m![2], score: Number(m![1]) }));
    expect(got).toEqual(c.hits);
  });

  // search.json lists in-scope sources only; the fixture's project sources need their folder in scope here.
  const wide = () => new FakeRepo({ "augment_wiki/config.yaml": CONFIG.replace("  rules:\n", '  rules:\n    - path: "notes/10_PROJECTS"\n      in_scope: true\n'),
                                    "augment_wiki/search.json": SEARCH });

  it.each(WITH_SOURCES.map((c) => [c.query, c] as const))("ranks %s with its sources as the fixture says", async (_q, c) => {
    const out = await vault.search(wide(), c.query, { limit: 100 });
    const got = out.split("\n").map((l) => /^\s*(\d+)\s{2}(.+?)\s{2}\[(source,)?/.exec(l)).filter((m) => m)
      .map((m) => ({ id: m![2], score: Number(m![1]), type: m![3] ? "source" : "note" }));
    expect(got).toEqual(c.hits);
  });
});
