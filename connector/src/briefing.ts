/**
 * briefing_tick: the morning-briefing page ticks one line of "Your three" in a dated briefing
 * note, as the owner would in Obsidian. The grammar is `scripts/_ticks.py`'s: a line
 * `- [<mark>] <ID> r<rev> · ...` at the left margin inside `## Your three`, which ends at the
 * next `## ` heading or a `---` rule. Only the box of that one line changes; the rest of the
 * note, the owner's words after the line and under it included, is kept byte for byte.
 * This is the one write the connector makes under augment_wiki/view/briefings/; vault_write
 * and vault_edit refuse those notes.
 */
import type { Repo } from "./github";
import { Refused } from "./memory";
import { commitFresh } from "./write";

const HEADING = "## Your three";
const SEP = " · ";
const SWEEP = "answer in a sweep";
/** What each verdict writes in the box; `_ticks.MARKS` reads `x` and `X` as approve. */
const BOX: Record<string, string> = { approve: "x", reject: "-", hold: ">", clear: " " };
const KNOWN = new Set(["x", "X", "-", ">", " "]);

// Ported from scripts/ledger.py QUEUE_ID_RE and scripts/_ticks.py.
const ID = String.raw`\b(?:Q|CV|MB|RM|SL|PR)-(?:\d{4}-\d{2}-\d{2}|\d{6}|\d{4})-\d+(?![\w-])`;
const ID_ONLY = new RegExp(`^${ID}$`);
const BULLET = /^[-*+][ \t]+(.*?)[ \t]*$/;
const TICK = new RegExp(String.raw`^\[([^\]]*)\][ \t]+(${ID})[ \t]+r(\d+)\b[ \t]*(.*)$`);
const PLAIN = new RegExp(String.raw`^(${ID})[ \t]+r(\d+)\b[ \t]*(.*)$`);
/** The box of a column-0 bullet, split so only its content is replaced. */
const BOXED = /^([-*+][ \t]+\[)([^\]]*)(\].*)$/s;

export const BRIEFING_PATH = /^augment_wiki\/view\/briefings\/briefing-\d{8}\.md$/;

function isSweepOnly(rest: string): boolean {
  return new RegExp(SEP.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + SWEEP + String.raw`(?!\w)`).test(SEP + rest);
}

/** The note with the box of `id`'s line in Your three set to `mark`; refuses anything else. */
export function setMark(text: string, id: string, rev: number, mark: string): string {
  if (!ID_ONLY.test(id)) throw new Refused(`${id} is not a queue id`);
  if (!Object.hasOwn(BOX, mark)) throw new Refused(`mark must be approve, reject, hold or clear, not ${mark}`);
  if (!Number.isInteger(rev) || rev < 0) throw new Refused(`rev must be a whole number, not ${rev}`);
  const lines = text.split("\n");
  let inside = false, seen = false;
  const hits: number[] = [];
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i].replace(/\r$/, "");  // a CRLF note: match without the \r, keep it in the file
    if (inside) {
      if (ln.startsWith("## ") || ln.trim() === "---") break;
      const b = BULLET.exec(ln);
      if (!b) continue;
      const body = b[1].trim();
      const t = TICK.exec(body);
      if ((t ? t[2] : PLAIN.exec(body)?.[1]) === id) hits.push(i);
    } else if (ln.trim() === HEADING) inside = seen = true;
  }
  if (!seen) throw new Refused("the note has no Your three section");
  if (!hits.length) throw new Refused(`${id} is not in Your three`);
  if (hits.length > 1) throw new Refused(`${id} is on ${hits.length} lines of Your three; tick it in Obsidian`);
  const i = hits[0];
  const body = BULLET.exec(lines[i].replace(/\r$/, ""))![1].trim();
  const t = TICK.exec(body);
  if (!t) {
    const p = PLAIN.exec(body)!;
    let rest = p[3].trim();
    if (rest.startsWith("·")) rest = rest.slice(1).trim();
    throw new Refused(isSweepOnly(rest) ? `${id} has no box: answer in a sweep` : `${id} has no box to tick`);
  }
  if (Number(t[3]) !== rev) throw new Refused(`${id} is at r${t[3]} in the note, the page showed r${rev}: reload the page`);
  if (!KNOWN.has(t[1])) throw new Refused(`${id}'s box holds an unknown mark [${t[1]}]; fix it in Obsidian`);
  lines[i] = lines[i].replace(BOXED, (_all, a: string, _old: string, c: string) => a + BOX[mark] + c);
  return lines.join("\n");
}

function day(date: string): string {
  const d = String(date ?? "").trim();
  const m = /^(\d{4})-?(\d{2})-?(\d{2})$/.exec(d);
  if (!m || (d.includes("-") && d.length !== 10)) throw new Refused(`date must be YYYY-MM-DD or YYYYMMDD, not ${d}`);
  return m[1] + m[2] + m[3];
}

export async function tick(repo: Repo, a: { date: string; id: string; rev: number; mark: string }, by: string): Promise<string> {
  const ymd = day(a.date);
  const path = `augment_wiki/view/briefings/briefing-${ymd}.md`;
  if (!BRIEFING_PATH.test(path)) throw new Refused(`${path} is not a briefing`);
  const id = String(a.id ?? "").trim(), rev = Number(a.rev), mark = String(a.mark ?? "");
  let same = false;
  await commitFresh(repo, `TICK: ${id} r${rev} ${mark} in briefing-${ymd}\n\nAssisted-by: ${by}`, async () => {
    const cur = await repo.readExact(path);
    if (!cur) throw new Refused(`no briefing for ${String(a.date).trim()}`);
    const out = setMark(cur.text, id, rev, mark);
    same = out === cur.text;
    return same ? [] : [{ path, text: out }];
  });
  if (same) return `already ${mark}: ${id} r${rev} in ${path}`;
  return `ticked ${id} r${rev} ${mark} in ${path}`;
}
