import { createFullIcu } from "../../cliff-js/packages/i18n/dist/index.js";
import {
	parse,
	serialize,
	inspectIdentity,
	checkRenderedWidth,
	prepareMf2,
	resolveEntry,
} from "../../cliff-js/packages/core/dist/index.js";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const fixtures = "../tests/conformance/1.2/";
const fixture = (name) =>
	JSON.parse(readFileSync(new URL(fixtures + name + ".json", import.meta.url)));
for (const name of ["cases", "identity", "inheritance", "acceptance"]) {
	for (const directory of [
		"../../cliff-js/fixtures/upstream/conformance/1.2/",
		"../../cliff-dotnet/tests/CliffFormat.Tests/Fixtures/conformance/",
	]) {
		const data = readFileSync(
			new URL(directory + name + ".json", import.meta.url),
		);
		assert.deepEqual(JSON.parse(data), fixture(name));
	}
}
const source = readFileSync(
	new URL(fixtures + "hud.zh-CN.cliff", import.meta.url),
);
const reference = fixture("hud-resolved");
const doc = parse(source);
let count = 0;
for (const group of doc.groups)
	for (const entry of group.entries) {
		const actual = resolveEntry(doc, group, entry);
		const expected = reference["[" + group.path + "]<" + entry.id + ">"];
		for (const field of ["format", "type", "emotion", "context"])
			assert.deepEqual(actual[field] ?? null, expected[field]);
		assert.equal(actual.maxWidth ?? null, expected["max-width"]);
		assert.equal(entry.target ?? null, expected.target);
		assert.equal(entry.source, expected.source);
		count++;
	}
console.log("HUD entries", count);
const c = fixture("identity").find(
	(c) => c.completeInput && c.expected.batches[0].length,
);
const decoder = new TextDecoder("utf-8", { fatal: true });
const bytes = Buffer.from(c.document);
let chunked = "";
for (let i = 0; i < bytes.length; i += 7)
	chunked += decoder.decode(bytes.slice(i, i + 7), { stream: true });
chunked += decoder.decode();
const conflict = parse(chunked);
assert.deepEqual(inspectIdentity(conflict, false).batches, []);
assert.throws(() => serialize(conflict));
// Simulate an editor that publishes results only for its latest revision.
let revision = 0;
const published = [];
async function check(input, delay) {
	const current = ++revision;
	const output = inspectIdentity(input);
	await delay;
	if (current === revision) published.push(output);
}
let release;
const first = check(conflict, new Promise((ok) => (release = ok)));
await check(doc, Promise.resolve());
release();
await first;
assert.deepEqual(published, [inspectIdentity(doc)]);
console.log("chunked, cancelled, stale batch, blocked export passed");
const runtime = createFullIcu();
const render = (s, p) => runtime.format(s, "en-US", p, { dialect: "mf1" });
const outputs = ["A", "Ada"].map((name) => render("Hi {name}", { name }).text);
assert.equal(
	checkRenderedWidth(4, outputs.slice(0, 1), { covered: true }).status,
	"pass",
);
assert.equal(checkRenderedWidth(4, outputs, { covered: true }).status, "fail");
console.log(
	outputs,
	checkRenderedWidth(4, outputs.slice(0, 1), { covered: true }),
	checkRenderedWidth(4, outputs, { covered: true }),
);
assert.deepEqual(outputs, ["Hi A", "Hi Ada"]);
const twice = "{flag,select,yes {A} other {B}}{flag,select,yes {X} other {Y}}";
const paths = ["yes", "no"].map((flag) => render(twice, { flag }).text);
assert.deepEqual(paths, ["AX", "BY"]);
console.log("observed paths", paths);
for (const m of fixture("acceptance").backend) {
	if (m.id === "M4") {
		const normalized = prepareMf2(m.decoded);
		assert(!normalized.includes("one") && normalized.includes("two"));
		console.log("M4", normalized);
	}
	if (m.id === "M7") {
		const result = runtime.format(
			m.decoded,
			"en-US",
			{ x: 3 },
			{ dialect: "mf2" },
		);
		assert(result.errors.some((e) => e.type === "unknown-function"));
		console.log(
			"M7",
			result.errors.map((e) => e.type),
		);
	}
}
for (const item of fixture("cases").filter((c) => c.expected === "accept")) {
	const output = serialize(parse(Buffer.from(item.document)));
	assert.deepEqual(Buffer.from(output), Buffer.from(item.canonical));
}
console.log("all accepted UTF-8 outputs passed");
