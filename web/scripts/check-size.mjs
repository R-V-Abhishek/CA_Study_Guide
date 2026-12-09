// Exit 9: the production build's initial JS (entry script plus its modulepreloads) is at most
// 250 KB gzip. Lazy page chunks are not counted.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const BUDGET = 250 * 1024;
const dist = join(new URL("..", import.meta.url).pathname, process.argv[2] ?? "dist");
const html = readFileSync(join(dist, "index.html"), "utf8");
const files = [
  ...html.matchAll(/<script[^>]+src="([^"]+\.js)"/g),
  ...html.matchAll(/<link[^>]+rel="modulepreload"[^>]+href="([^"]+\.js)"/g),
].map((m) => m[1]);
if (files.length === 0) {
  console.error("no entry scripts found in index.html");
  process.exit(1);
}
let total = 0;
for (const file of new Set(files)) {
  const size = gzipSync(readFileSync(join(dist, file))).length;
  total += size;
  console.log(`${(size / 1024).toFixed(1).padStart(7)} KB  ${file}`);
}
console.log(`${(total / 1024).toFixed(1).padStart(7)} KB  initial JS gzip (budget 250 KB)`);
process.exit(total <= BUDGET ? 0 : 1);
