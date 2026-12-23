import assert from "node:assert/strict";
import fs from "node:fs";
import ts from "typescript";

const compiled = { exports: {} };
new Function(
  "module",
  "exports",
  ts.transpileModule(fs.readFileSync("src/lib/series-views.ts", "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText,
)(compiled, compiled.exports);
const { viewSeries, formatUnit } = compiled.exports;

const day = (n) => new Date(Date.UTC(2022, 0, 7) + n * 86_400_000).toISOString().slice(0, 10);
const weekly = Array.from({ length: 208 }, (_, i) => ({ date: day(i * 7), value: 100 + i }));

const indexed = viewSeries(weekly, "indexed", day(700));
assert.equal(indexed[0].value, 100);
assert.equal(indexed[0].date, day(700));

// 53 weeks earlier is the last reading at least a year old.
const yearly = viewSeries(weekly, "yearly", day(1400));
assert.ok(Math.abs(yearly[0].value - (300 / 247 - 1) * 100) < 1e-9);
const rate = viewSeries(weekly, "yearly", day(1400), "percent");
assert.equal(rate[0].value, 53);
assert.equal(viewSeries(weekly, "yearly", day(0))[0].date, day(371));

// A steady climb always sits the same distance above its own average.
const history = viewSeries(weekly, "history", day(1000));
assert.ok(history.every((point) => Math.abs(point.value - 1.7) < 0.05));
assert.deepEqual(viewSeries(weekly.map((p) => ({ ...p, value: 5 })), "history", day(0)), []);

assert.equal(formatUnit(5815409, "millions_usd"), "$5.82T");
assert.equal(formatUnit(3.58, "percent"), "3.58%");
assert.equal(formatUnit(0.1217, "usd"), "$0.1217");
assert.equal(formatUnit(-0.02, "percent"), "−0.02%");
console.log("Explorer views passed");
