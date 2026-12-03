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
});
