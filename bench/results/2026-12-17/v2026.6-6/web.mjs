import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [oldHost, newHost, module] = process.argv.slice(2);
const hosts = await Promise.all([oldHost, newHost].map(path => import(pathToFileURL(path))));
const bytes = readFileSync(module);
const guest = await WebAssembly.compile(bytes);
const report = {
  node: process.version,
  guest: createHash("sha256").update(bytes).digest("hex"),
  trials: [],
};

async function measure(name, run) {
  const row = {name, before: [], after: []};
  for (let i = -1; i < 8; i++) {
    for (const j of i % 2 ? [1, 0] : [0, 1]) {
      const ms = await run(hosts[j]);
      if (i >= 0) row[j ? "after" : "before"].push(ms);
    }
  }
  report.trials.push(row);
}

for (const sharedQueue of [false, true]) {
  await measure(sharedQueue ? "shared" : "local", async host => {
    const result = await host.runGoose(guest, {sharedQueue, sharedQueueSlots: 8});
    assert.equal(result.stdout, "ok\n");
    return result.durationMs;
  });
}
const block = new Uint8Array(1024).fill(13);
const expected = new Uint8Array(2048 * block.length).fill(13);
await measure("append", ({MemoryFS}) => {
  const fs = new MemoryFS();
  const start = performance.now();
  for (let k = 0; k < 2048; k++) fs.appendFile("/a", block);
  const elapsed = performance.now() - start;
  assert.deepEqual(fs.readFile("/a"), expected);
  return elapsed;
});
console.log(JSON.stringify(report, null, 2));
