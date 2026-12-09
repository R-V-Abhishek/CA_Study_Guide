// F0 contract 2 and exit 2: the committed client matches the snapshot, and no source file
// declares an API shape by hand (aliases of `Schemas[...]` / `components[...]` are allowed).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, relative } from "node:path";
import * as prettier from "prettier";

const root = new URL("..", import.meta.url).pathname;
const committedPath = join(root, "src/api/generated.ts");
const fresh = join(mkdtempSync(join(tmpdir(), "castudy-api-")), "generated.ts");
execFileSync(
  join(root, "node_modules/.bin/openapi-typescript"),
  [join(root, "../docs/api/openapi.json"), "-o", fresh],
  { stdio: "pipe" },
);
const options = { ...(await prettier.resolveConfig(committedPath)), filepath: committedPath };
const expected = await prettier.format(readFileSync(fresh, "utf8"), options);
const committed = readFileSync(committedPath, "utf8");
let failed = false;
if (expected !== committed) {
  console.error("src/api/generated.ts is stale: run `pnpm gen:api` and commit it.");
  failed = true;
}

const schemaBlock = committed.slice(committed.indexOf("schemas: {"));
const names = new Set(
  [...schemaBlock.matchAll(/^ {4}"?([A-Za-z][\w-]*)"?: \{/gm)].map((m) => m[1].split("-")[0]),
);
const declaration = /\b(type|interface)\s+([A-Z]\w*)\b(?:<[^>]*>)?\s*(=?)\s*([^\n]*)/g;
function* sources(dir) {
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) yield* sources(path);
    else if (/\.(ts|tsx)$/.test(entry) && path !== committedPath) yield path;
  }
}
const offences = [];
for (const file of sources(join(root, "src"))) {
  for (const m of readFileSync(file, "utf8").matchAll(declaration)) {
    const [, kind, name, , rhs] = m;
    if (!names.has(name)) continue;
    if (kind === "type" && /^(Schemas|components)\[/.test(rhs.trim())) continue;
    offences.push(`${relative(root, file)}: ${kind} ${name} redeclares an API schema`);
  }
}
if (offences.length) {
  console.error("Hand-written API shapes (alias the generated type instead):");
  for (const line of offences) console.error(`  ${line}`);
  failed = true;
}
if (names.size === 0) {
  console.error("found no schema names in generated.ts; the check would test nothing");
  failed = true;
}
if (!failed) console.log(`api client fresh; ${names.size} schema names, no hand-written shapes`);
process.exit(failed ? 1 : 0);
