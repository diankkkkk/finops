// Copy guard (copy pass, 2026-11-09). Scans the source of the Fraud screens for the user-facing prose and checks it against the
// house rules: no em dash, no banned filler or marketing words, no exclamation marks, no AI-tell sentence shapes, no internal
// terms outside the data-sources reveal, and a ceiling of two sentences and 15 words per line. The scan reads the source text,
// so it covers every literal the screens render (labels, buttons, banners, empty states, the word tables). Lines that carry
// the data-sources reveal's machinery (Source tags and their detail, Revealed blocks) are exempt from the ceiling and the
// internal-terms check: the reveal exists to show those words. A line that legitimately needs more room goes in EXCEPTIONS
// below, with its reason. Scope: the screens, the components and the word tables the copy pass owns. runs.tsx and the run
// items of signout.tsx belong to the join-flow rework and are not scanned.
import { readdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

const UI = resolve(__dirname, "..");
const FRAUD_COMPONENTS = resolve(UI, "components/fraud");

const SCOPE_FILES: string[] = [
  ...["routes/index.tsx", "routes/comparison.tsx", "routes/proposals.tsx", "routes/auth.$authorizationId.tsx", "routes/__root.tsx",
    "lib/errors.ts", "lib/contract.ts"].map((f) => resolve(UI, f)),
  ...readdirSync(FRAUD_COMPONENTS)
    .filter((f) => f.endsWith(".tsx") && f !== "runs.tsx")
    .map((f) => resolve(FRAUD_COMPONENTS, f)),
];

/** The data-sources reveal may name the machinery; nothing else may (its file is exempt from the internal-terms check). */
const REVEAL_FILE = "components/fraud/reveal.tsx";

/** Lines that may exceed the ceiling, each with the reason. Keep this list short. */
const EXCEPTIONS: { match: string; reason: string }[] = [
  { match: "How many good customers did the approved change stop declining", reason: "a trusted Genie sample question, word for word (CR-15)" },
];

/** Reveal-only labels that name the machinery, built by a helper or a table and shown only with Show data sources on. */
const INTERNAL_EXEMPT: { match: string; reason: string }[] = [
  { match: "the approval broker", reason: "reveal label for the approval layer (LAYER_WORDS)" },
  { match: "the Unity Catalog grant on", reason: "reveal label for the approval layer (LAYER_WORDS)" },
  { match: "the Lakebase role on", reason: "reveal label for the approval layer (LAYER_WORDS)" },
  { match: "Features from Lakebase", reason: "feature source text, shown only inside a Source tag (reveal)" },
  { match: "No feature row for this card", reason: "feature source text, shown only inside a Source tag (reveal)" },
  { match: "Features as of this authorization", reason: "feature source text, shown only inside a Source tag (reveal)" },
];

/** Markers of the reveal's machinery on a line: Source tags, their detail text, and Revealed blocks. */
const REVEAL_MARKERS = [
  "<Source", "<RecordSource", "<ReplaySource", "<ExternalSource", "<FeatureSource", "<CasesSource", "<NotLiveTag",
  "detail=", "source=", "object=", "Revealed", "data-testid=\"source-",
];

const BANNED = /\b(please|simply|just|easily|seamless|seamlessly|robust|unlock|leverage|effortless|effortlessly|powerful|best-in-class|supercharge|game-changing|delve|empower)\b/i;
const INTERNAL = /\b(OBO|Lakebase|SCIM|SP|warehouse|broker|service principal|Unity Catalog|AI Gateway|Model Serving|endpoint|TreeSHAP|digest)\b/;
const internalExempt = (p: Prose) => INTERNAL_EXEMPT.some((e) => p.text.includes(e.match));
const AI_TELL_NEGATION = /\b(isn't|aren't|doesn't|it's not)\b[^.]*\.\s+It(?:'|’)s\b|\bnot [^,.]+, but\b/i;
const COLON_STEM = /^[A-Z][a-z]+( [a-z]+){0,3}: [A-Za-z]/;

interface Prose {
  file: string;
  line: number;
  text: string;
  reveal: boolean;
}

/** The source with comments removed, line by line. */
function codeLines(src: string): string[] {
  const out: string[] = [];
  let inBlock = false;
  for (const raw of src.split("\n")) {
    let line = raw;
    if (inBlock) {
      const end = line.indexOf("*/");
      if (end < 0) { out.push(""); continue; }
      line = line.slice(end + 2);
      inBlock = false;
    }
    line = line.replace(/\/\*.*?\*\//g, "");
    const open = line.indexOf("/*");
    if (open >= 0) { inBlock = true; line = line.slice(0, open); }
    line = line.replace(/(^|\s)\/\/\s.*$/, "$1");
    out.push(line);
  }
  return out;
}

/** A quoted or JSX-text literal that reads as prose (not a class list, a token or a code expression). */
function isProse(s: string): boolean {
  const t = s.trim();
  if (!/[A-Za-z]/.test(t) || !/\s/.test(t)) return false;
  if (/[${}=>]|https?:|\\n|^[\w-]+\(/.test(t)) return false;
  if (/^[a-z0-9_\-\s]+$/.test(t) && (/[-_]/.test(t) || t.split(/\s+/).length <= 3)) return false;
  return true;
}

function literalsOf(line: string): string[] {
  const found: string[] = [];
  for (const m of line.matchAll(/"((?:[^"\\]|\\.)*)"/g)) found.push(m[1]);
  for (const m of line.matchAll(/`((?:[^`\\$]|\\.|\$(?!\{))*)`/g)) found.push(m[1]);
  // JSX text: the fragments between tags and braces.
  for (const frag of line.split(/<[^>]*>|\{[^}]*\}/)) {
    const t = frag.trim();
    if (/^[A-Z]/.test(t) && !/[=;()]/.test(t) && !/&&|\|\|/.test(t)) found.push(t);
  }
  return found;
}

function collectProse(): Prose[] {
  const out: Prose[] = [];
  for (const file of SCOPE_FILES) {
    const rel = file.slice(UI.length + 1);
    const lines = codeLines(readFileSync(file, "utf8"));
    lines.forEach((line, i) => {
      const reveal = rel === REVEAL_FILE || REVEAL_MARKERS.some((m) => line.includes(m));
      for (const s of literalsOf(line)) {
        if (isProse(s)) out.push({ file: rel, line: i + 1, text: s, reveal });
      }
    });
  }
  return out;
}

const PROSE = collectProse();
const where = (p: Prose) => `${p.file}:${p.line} "${p.text}"`;
const excepted = (p: Prose) => EXCEPTIONS.some((e) => p.text.includes(e.match));

function sentences(text: string): number {
  return text.split(/[.!?](?:\s|$)/).filter((s) => s.trim().length > 0).length;
}

describe("copy guard: the Fraud screens", () => {
  it("scans the screens (sanity: the scope is not empty)", () => {
    expect(SCOPE_FILES.length).toBeGreaterThan(20);
    expect(PROSE.length).toBeGreaterThan(100);
  });

  it("has no em dash, literal or escaped, in any user-facing string", () => {
    const hits = PROSE.filter((p) => p.text.includes("\u2014") || p.text.includes("\\u2014")).map(where);
    expect(hits).toEqual([]);
  });

  it("has no banned filler or marketing word", () => {
    const hits = PROSE.filter((p) => BANNED.test(p.text)).map(where);
    expect(hits).toEqual([]);
  });

  it("has no exclamation mark", () => {
    const hits = PROSE.filter((p) => p.text.includes("!")).map(where);
    expect(hits).toEqual([]);
  });

  it("has no AI-tell sentence shapes (negation-then-correction, colon-led stems)", () => {
    const hits = PROSE.filter((p) => !p.reveal && (AI_TELL_NEGATION.test(p.text) || COLON_STEM.test(p.text))).map(where);
    expect(hits).toEqual([]);
  });

  it("keeps the internal terms inside the data-sources reveal", () => {
    const hits = PROSE.filter((p) => !p.reveal && !internalExempt(p) && INTERNAL.test(p.text)).map(where);
    expect(hits).toEqual([]);
  });

  it("holds every instructional line to two sentences and 15 words", () => {
    const hits = PROSE
      .filter((p) => !p.reveal && !excepted(p))
      .filter((p) => p.text.trim().split(/\s+/).length > 15 || sentences(p.text) > 2)
      .map((p) => `${where(p)} (${p.text.trim().split(/\s+/).length} words)`);
    expect(hits).toEqual([]);
  });
});
