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

// ---- briefing_done: the For you items ----
/**
 * briefing_done: the page marks one For you item done, as the owner would in Obsidian. The
 * briefing note carries, at the end of each item it can tick, `<!-- done: <path>#<hash> -->`:
 * the source note under notes/ and a hash of the line the item came from (gen_briefing.py's
 * `ref`). Only a ref the briefing names is accepted, and only that one source line changes:
 * a `- [ ]` box becomes `- [x]`; any other line gets ` ✅ YYYY-MM-DD` at its end (the Tasks
 * plugin's done date). Undo reverses exactly that. The briefing's own line gets `[x]` too.
 */
const FOR_YOU = "## For you";
const DONE_DATE = /[ \t]+✅[ \t]*\d{4}-\d{2}-\d{2}[ \t]*$/;
const BOX_DONE = /^([ \t]*(?:[-*+]|\d+\.)[ \t]+\[)([xX])(\])/;
const BOX_OPEN = /^([ \t]*(?:[-*+]|\d+\.)[ \t]+\[) (\])/;

/** The line as it reads undone, trimmed: what the hash is taken of, so ticking keeps the ref. */
export function normLine(line: string): string {
  return line.replace(/\r$/, "").replace(DONE_DATE, "").replace(BOX_DONE, "$1 $3").trim();
}

export async function lineHash(line: string): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(normLine(line)));
  return Array.from(new Uint8Array(d)).map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 12);
}

export function splitRef(ref: string): [string, string] {
  const r = String(ref ?? "").trim(), i = r.lastIndexOf("#");
  const path = r.slice(0, i), hash = r.slice(i + 1);
  if (i < 0 || !/^[0-9a-f]{12}$/.test(hash)) throw new Refused(`${r} is not a done reference`);
  if (!/^notes\/.+\.md$/.test(path) || path.split("/").some(p => p === ".." || p === "." || !p))
    throw new Refused(`${path} is not a source note under notes/`);
  return [path, hash];
}

/** The briefing with the For you line carrying `ref` boxed [x] or unboxed. */
export function setForYou(text: string, ref: string, done: boolean): string {
  const tag = `<!-- done: ${ref} -->`;
  const lines = text.split("\n");
  let inside = false, seen = false;
  const hits: number[] = [];
  for (let i = 0; i < lines.length; i++) {
    const ln = lines[i].replace(/\r$/, "");
    if (inside) {
      if (ln.startsWith("## ") || ln.trim() === "---") break;
      if (/^[-*+][ \t]/.test(ln) && ln.includes(tag)) hits.push(i);
    } else if (ln.trim() === FOR_YOU) inside = seen = true;
  }
  if (!seen) throw new Refused("the briefing has no For you section");
  if (hits.length !== 1) throw new Refused(hits.length ? "that item is on several lines of For you; tick it in Obsidian" : "that item is not in this briefing's For you");
  const i = hits[0];
  const body = lines[i].replace(/^[-*+][ \t]+(?:\[[ xX]\][ \t]+)?/, "");
  lines[i] = (done ? "- [x] " : "- ") + body;
  return lines.join("\n");
}

/** The source with the one line hashing to `hash` marked done or open. */
export async function setSourceDone(text: string, hash: string, done: boolean, day: string): Promise<string> {
  const lines = text.split("\n");
  const hits: number[] = [];
  for (let i = 0; i < lines.length; i++) if (lines[i].trim() && (await lineHash(lines[i])) === hash) hits.push(i);
  if (!hits.length) throw new Refused("the line has changed in the note since the briefing; mark it in Obsidian");
  if (hits.length > 1) throw new Refused("that line appears more than once in the note; mark it in Obsidian");
  const i = hits[0], cr = lines[i].endsWith("\r") ? "\r" : "";
  let ln = lines[i].replace(/\r$/, "");
  if (BOX_OPEN.test(ln) || BOX_DONE.test(ln)) ln = ln.replace(/^([ \t]*(?:[-*+]|\d+\.)[ \t]+\[)[ xX](\])/, `$1${done ? "x" : " "}$2`);
  else { ln = ln.replace(DONE_DATE, "").replace(/[ \t]+$/, ""); if (done) ln += ` ✅ ${day}`; }
  lines[i] = ln + cr;
  return lines.join("\n");
}

export async function done(repo: Repo, a: { date: string; ref: string; done: boolean }, now: string, by: string): Promise<string> {
  const ymd = day(a.date);
  const bpath = `augment_wiki/view/briefings/briefing-${ymd}.md`;
  const [path, hash] = splitRef(a.ref);
  const ref = `${path}#${hash}`, on = a.done !== false;
  let same = false;
  await commitFresh(repo, `DONE: ${on ? "" : "reopened "}${path.split("/").pop()} from briefing-${ymd}\n\nAssisted-by: ${by}`, async () => {
    const b = await repo.readExact(bpath);
    if (!b) throw new Refused(`no briefing for ${String(a.date).trim()}`);
    const bout = setForYou(b.text, ref, on);              // first: the ref must be one this briefing names
    const s = await repo.readExact(path);
    if (!s) throw new Refused(`${path} is not in the vault`);
    const sout = await setSourceDone(s.text, hash, on, String(now).slice(0, 10));
    const out = [];
    if (bout !== b.text) out.push({ path: bpath, text: bout });
    if (sout !== s.text) out.push({ path, text: sout });
    same = !out.length;
    return out;
  });
  return same ? `already ${on ? "done" : "open"}: ${path}` : `${on ? "done" : "reopened"}: ${path}`;
}
