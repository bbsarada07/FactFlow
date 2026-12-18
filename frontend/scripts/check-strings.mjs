// Every interface string has English, Hindi and Telugu text with the same placeholders, and every key the code
// uses exists. Run: node scripts/check-strings.mjs (also part of `npm run check:strings`).
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = readFileSync(join(root, "lib", "strings.js"), "utf8").replace("export const STRINGS =", "return");
const STRINGS = new Function(src)();
const LANGS = ["en", "hi", "te"];
const problems = [];
const vars = (s) => [...(s.match(/\{\w+\}/g) || [])].sort().join(",");
for (const [key, entry] of Object.entries(STRINGS)) {
  for (const l of LANGS) {
    if (!entry[l] || !entry[l].trim()) problems.push(`${key}: missing ${l}`);
    else if (vars(entry[l]) !== vars(entry.en)) problems.push(`${key}: placeholders differ in ${l}`);
  }
}
const used = new Set();
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) walk(p);
    else if (p.endsWith(".js")) {
      const code = readFileSync(p, "utf8");
      for (const m of code.matchAll(/\b(?:t|tr)\(\s*"([a-zA-Z0-9.]+)"/g)) used.add(m[1]);
      for (const m of code.matchAll(/label: "((?:nav|shield|digest|review)\.[a-zA-Z0-9]+)"/g)) used.add(m[1]);
      for (const m of code.matchAll(/(?:title|body): "(onb\.\d\.(?:title|body))"/g)) used.add(m[1]);
      for (const m of code.matchAll(/return "(alert\.[a-zA-Z]+)"/g)) used.add(m[1]);
    }
  }
};
for (const d of ["pages", "components", "lib"]) walk(join(root, d));
for (const k of used) if (!STRINGS[k]) problems.push(`used but not defined: ${k}`);
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log(`${Object.keys(STRINGS).length} strings, each in ${LANGS.join("/")}; ${used.size} keys used in the code, all defined.`);
