// Runs each module of tests/tidy_fuzz.py before and after the clean-up pass.
// Results, traps, calls to the import, globals and memory must agree.
import { readFileSync } from "node:fs";

const work = process.argv[2];
const signatures = JSON.parse(readFileSync(`${work}/modules.json`));
const ROUNDS = 4;
const ARGUMENTS = { i: [0, 1, -1, 17, 65000], l: [0n, 1n, -1n, 99n, 1n << 40n], d: [0, 1.5, -2, 1e10, NaN] };

function split(file) {
  const bytes = readFileSync(file);
  const modules = [];
  let at = 0;
  while (at < bytes.length) {
    let size = 0;
    for (let shift = 0; ; shift += 7) {
      const byte = bytes[at++];
      size += (byte & 127) * 2 ** shift;
      if (byte < 128) break;
    }
    modules.push(bytes.subarray(at, at + size));
    at += size;
  }
  return modules;
}

const text = (value) => (typeof value === "number" && Number.isNaN(value) ? "nan" : String(value));

let traps = 0;
function run(bytes, signature, round) {
  let log = [];
  let calls = 0;
  const imports = { e: { l: (value) => {
    log.push(value);
    if (++calls > 5000) throw new Error("too many calls");
    return Number(value & 7n);
  } } };
  let module;
  try { module = new WebAssembly.Module(bytes); } catch (error) { return ["invalid: " + error.message]; }
  const { exports } = new WebAssembly.Instance(module, imports);
  const memory = new Uint8Array(exports.memory.buffer);
  for (let i = 0; i < 4096; i++) memory[i] = i * 7 + round;
  const seen = [];
  signature.forEach((letters, index) => {
    const values = [...letters].map((letter, k) => ARGUMENTS[letter][(round + k * 3 + index) % 5]);
    let result;
    try { result = text(exports["f" + index](...values)); } catch (error) { result = "trap: " + error.message; traps++; }
    seen.push(`f${index} = ${result}; log ${log.join()}; globals ${text(exports.i.value)}, ${text(exports.l.value)}, ${text(exports.d.value)}`);
    log = [];
  });
  let hash = 0;
  for (const byte of memory) hash = (hash * 31 + byte) | 0;
  seen.push("memory " + hash);
  return seen;
}

const before = split(`${work}/before`);
const after = split(`${work}/after`);
const different = [];
signatures.forEach(([seed, , signature], index) => {
  for (let round = 0; round < ROUNDS; round++) {
    const want = run(before[index], signature, round);
    if (want[0].startsWith("invalid")) throw new Error(`seed ${seed} made an invalid module: ${want[0]}`);
    const got = run(after[index], signature, round);
    const line = want.findIndex((value, k) => value !== got[k]);
    if (line >= 0) {
      different.push([seed, want[line].slice(0, 300), got[Math.min(line, got.length - 1)].slice(0, 300)]);
      break;
    }
  }
});
const bytes = (modules) => modules.reduce((sum, module) => sum + module.length, 0);
console.log(JSON.stringify({ modules: before.length, traps, before: bytes(before), after: bytes(after), different }));
