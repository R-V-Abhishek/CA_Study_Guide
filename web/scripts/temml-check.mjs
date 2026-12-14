// Renders TeX to MathML with the Temml in web/node_modules (R1 check K4 and the sheet loader).
// stdin: a JSON array of TeX strings. stdout: a JSON array of {ok, mathml} or {ok, error}, one
// per input and in order. Exit 1 when any formula fails to render, 2 on bad input.
import temml from "temml";

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);

let formulas;
try {
  formulas = JSON.parse(Buffer.concat(chunks).toString("utf8"));
  if (!Array.isArray(formulas) || !formulas.every((f) => typeof f === "string")) {
    throw new Error("expected a JSON array of strings");
  }
} catch (error) {
  process.stderr.write(`temml-check: ${error.message}\n`);
  process.exit(2);
}

const results = formulas.map((tex) => {
  try {
    return {
      ok: true,
      mathml: temml.renderToString(tex, { displayMode: true, throwOnError: true }),
    };
  } catch (error) {
    return { ok: false, error: String(error.message ?? error) };
  }
});
process.stdout.write(JSON.stringify(results));
process.exit(results.every((r) => r.ok) ? 0 : 1);
