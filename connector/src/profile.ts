/**
 * The write profile, read in TypeScript: the same `schema/write-profile.json` that
 * `scripts/ledger.py` reads, applied by the same rules, so a phone write and a Code
 * session refuse the same things. This is a port of `ledger.validate`, kept
 * line-for-line with it on purpose; the parity test runs both over the shared
 * fixtures and compares the problem lists message for message.
 *
 * Where JavaScript and Python differ, the port follows Python:
 *   - patterns and formats are full matches (`^(?:...)$`, no multiline flag, so no
 *     trailing-newline slack); `(?P<name>` is rewritten to `(?<name>`;
 *   - `.` matches everything but a newline (as in Python), and `\d` any Unicode digit;
 *   - `text` is empty by Python's `str.strip()` (its whitespace set, not JavaScript's);
 *   - `count` is an integral number >= 0, never a boolean;
 *   - values in messages are printed as Python's repr prints them (after JSON.parse a
 *     float with no fraction is indistinguishable from an int, so `1.0` prints `1`).
 */
import profileJson from "../../schema/write-profile.json";

type Table = {
  open?: boolean;
  required?: Record<string, string>;
  optional?: Record<string, string>;
  forbidden?: Record<string, string>;
  enums?: Record<string, string[]>;
  patterns?: Record<string, string>;
  when?: { if: Record<string, string[]>; required?: string[]; optional?: string[]; forbidden?: string[]; patterns?: Record<string, string> }[];
  from_id?: Record<string, string>;
  items?: Record<string, Table>;
};
type Profile = { version: string; formats: Record<string, string>; kinds: Record<string, Table> };

const PROFILE = profileJson as unknown as Profile;
export const PROFILE_VERSION: string = PROFILE.version;

// ---- Python's regular expressions, in JavaScript ----

const compiled = new Map<string, RegExp>();

/** A Python pattern as a JavaScript RegExp that matches the whole string, as `re.fullmatch` does. */
function fullmatch(pattern: string): RegExp {
  let re = compiled.get(pattern);
  if (re) return re;
  let src = "";
  let inClass = false;
  for (let i = 0; i < pattern.length; i++) {
    const c = pattern[i];
    if (c === "\\") {
      const n = pattern[i + 1] ?? "";
      src += n === "d" ? "\\p{Nd}" : c + n;
      i++;
    } else if (inClass) {
      if (c === "]") inClass = false;
      src += c;
    } else if (c === "[") {
      inClass = true;
      src += c;
      if (pattern[i + 1] === "^") { src += "^"; i++; }
      if (pattern[i + 1] === "]") { src += "\\]"; i++; }
    } else if (c === "(" && pattern.startsWith("(?P<", i)) {
      src += "(?<";
      i += 3;
    } else if (c === ".") {
      src += "[^\\n]";
    } else src += c;
  }
  re = new RegExp(`^(?:${src})$`, "u");
  compiled.set(pattern, re);
  return re;
}

const matches = (pattern: string, value: string) => fullmatch(pattern).test(value);

// ---- Python's repr, for the messages ----

function reprStr(s: string): string {
  const q = s.includes("'") && !s.includes('"') ? '"' : "'";
  let out = q;
  for (const ch of s) {
    const code = ch.codePointAt(0)!;
    if (ch === q || ch === "\\") out += "\\" + ch;
    else if (ch === "\n") out += "\\n";
    else if (ch === "\r") out += "\\r";
    else if (ch === "\t") out += "\\t";
    else if (ch !== " " && /^[\p{C}\p{Z}]$/u.test(ch)) {      // not printable, as Python's str.isprintable says
      const hex = code.toString(16);
      out += code < 0x100 ? "\\x" + hex.padStart(2, "0") : code < 0x10000 ? "\\u" + hex.padStart(4, "0") : "\\U" + hex.padStart(8, "0");
    } else out += ch;
  }
  return out + q;
}

function repr(v: unknown): string {
  if (v === null || v === undefined) return "None";
  if (v === true) return "True";
  if (v === false) return "False";
  if (typeof v === "string") return reprStr(v);
  if (typeof v === "number") return String(v);
  if (Array.isArray(v)) return `[${v.map(repr).join(", ")}]`;
  if (typeof v === "object") return `{${Object.entries(v as object).map(([k, x]) => `${reprStr(k)}: ${repr(x)}`).join(", ")}}`;
  return String(v);
}

// ---- types ----

const PY_SPACE = /^[\t\n\v\f\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]*$/;

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);
const has = (o: object, k: string) => Object.prototype.hasOwnProperty.call(o, k);

function typeProblem(key: string, value: unknown, typ: string): string | null {
  let ok: boolean;
  if (typ === "any") return null;
  if (typ === "string") ok = typeof value === "string";
  else if (typ === "text") {
    if (typeof value === "string" && !PY_SPACE.test(value)) return null;
    return `${key} must be a non-empty string, got ${repr(value)}`;
  } else if (has(PROFILE.formats, typ)) ok = typeof value === "string" && matches(PROFILE.formats[typ], value);
  else if (typ === "count") ok = typeof value === "number" && Number.isInteger(value) && value >= 0;
  else if (typ === "true") ok = value === true;
  else if (typ === "string[]") ok = Array.isArray(value) && value.every((v) => typeof v === "string");
  else if (typ === "object") ok = isObject(value);
  else if (typ === "object[]") ok = Array.isArray(value) && value.every(isObject);
  else return `${key}: the profile names an unknown type ${repr(typ)}`;
  return ok ? null : `${key} must be ${typ}, got ${repr(value)}`;
}

// ---- one table ----

function check(entry: Record<string, unknown>, spec: Table, kind: string, prefix = ""): string[] {
  const problems: string[] = [];
  const required: Record<string, string> = { ...(spec.required ?? {}) };
  const optional: Record<string, string> = { ...(spec.optional ?? {}) };
  const forbidden: Record<string, string> = { ...(spec.forbidden ?? {}) };
  const patterns: Record<string, string> = { ...(spec.patterns ?? {}) };
  const rules = (spec.when ?? []).filter((r) => Object.entries(r.if).every(([k, vs]) => vs.includes(entry[k] as string)));
  for (const rule of rules) {
    Object.assign(patterns, rule.patterns ?? {});
    const cond = Object.entries(rule.if).map(([k, vs]) => `${k} is ${vs.join(" or ")}`).join(" and ");
    for (const key of rule.optional ?? []) {
      if (has(required, key)) { optional[key] = required[key]; delete required[key]; }
    }
    for (const key of rule.forbidden ?? []) {
      delete required[key];
      forbidden[key] = `${key} is not written when ${cond}`;
    }
    for (const key of rule.required ?? []) {
      if (!has(entry, key)) problems.push(`${prefix}missing required key ${repr(key)} (required when ${cond})`);
    }
  }
  for (const [key, typ] of Object.entries(required)) {
    if (!has(entry, key)) problems.push(`${prefix}missing required key ${repr(key)}`);
    else {
      const p = typeProblem(prefix + key, entry[key], typ);
      if (p) problems.push(p);
    }
  }
  for (const [key, typ] of Object.entries(optional)) {
    if (has(entry, key)) {
      const p = typeProblem(prefix + key, entry[key], typ);
      if (p) problems.push(p);
    }
  }
  for (const [key, reason] of Object.entries(forbidden)) if (has(entry, key)) problems.push(prefix + reason);
  if (!spec.open) {
    const allowed = new Set([...Object.keys(spec.required ?? {}), ...Object.keys(spec.optional ?? {})]);
    for (const key of Object.keys(entry)) {
      if (!allowed.has(key) && !has(forbidden, key)) problems.push(`${prefix}unexpected key ${repr(key)} for a ${kind} entry`);
    }
  }
  for (const [key, values] of Object.entries(spec.enums ?? {})) {
    if (has(entry, key) && !values.includes(entry[key] as string)) problems.push(`${prefix}${key}: ${repr(entry[key])} is not one of ${repr(values)}`);
  }
  for (const [key, pattern] of Object.entries(patterns)) {
    const value = entry[key];
    for (const v of Array.isArray(value) ? value : [value]) {
      if (typeof v === "string" && !matches(pattern, v)) problems.push(`${prefix}${key}: ${repr(v)} does not match ${pattern}`);
    }
  }
  if (spec.from_id) {
    const m = typeof entry.id === "string" ? fullmatch(spec.patterns!.id).exec(entry.id) : null;
    if (m) {
      for (const [key, template] of Object.entries(spec.from_id)) {
        const want = template.replace(/\{(\w+)\}/g, (_, name: string) => String(m.groups?.[name] ?? "None"));
        if (has(entry, key) && entry[key] !== want) problems.push(`${prefix}${key}: ${repr(entry[key])} does not match the id, expected ${repr(want)}`);
      }
    }
  }
  for (const [key, itemSpec] of Object.entries(spec.items ?? {})) {
    const value = entry[key];
    if (isObject(value)) problems.push(...check(value, itemSpec, kind, `${prefix}${key}: `));
    else if (Array.isArray(value)) {
      value.forEach((item, n) => {
        if (isObject(item)) problems.push(...check(item, itemSpec, kind, `${prefix}${key}[${n}]: `));
      });
    }
  }
  return problems;
}

// ---- entry point ----

const TOOLING_KINDS = new Set(PROFILE.kinds.tooling.enums?.kind ?? []);

/** Which profile kind an entry is checked against, in the order `ledger.infer_kind` tries. */
function inferKind(entry: Record<string, unknown>): string {
  if (has(entry, "event")) return "event";
  const kind = entry.kind;
  if (typeof kind === "string" && kind.endsWith("_run")) return "run";
  if (typeof kind === "string" && TOOLING_KINDS.has(kind)) return "tooling";
  if (kind === "promotion") return "promotion";
  if (typeof entry.id === "string" && entry.id.startsWith("augment_wiki/")) return "wiki";
  return "source";
}

/** Every problem with a new ledger line, as strings; [] when it may be written. */
export function validateEntry(entry: unknown): string[] {
  if (!isObject(entry)) return ["entry is not a JSON object"];
  const kind = inferKind(entry);
  return check(entry, PROFILE.kinds[kind], kind);
}
