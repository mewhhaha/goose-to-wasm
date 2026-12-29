#!/usr/bin/env node
// Minimal Node/V8 host for the direct compiler's documented scalar ABI.
import { openSync, readSync, closeSync, readFileSync, writeFileSync, appendFileSync, statSync, unlinkSync, renameSync, realpathSync, mkdirSync, rmdirSync, readdirSync } from "node:fs";
import { dirname, resolve as resolvePath, sep as pathSep } from "node:path";
import { availableParallelism } from "node:os";
import { randomBytes } from "node:crypto";
import { pathToFileURL } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import v8 from "node:v8";
import { GooseThreadCoordinator, createWorkerRpcClient, createThreadImports, ensureOwnedBytes, normalizeWorkerTrap, transferListFor } from "../host/web/threads.js";

// 64-bit memories (--wasm-memory64 modules, and the C oracle's standalone
// profile) are behind a flag before V8 13.3. It has to be set before the
// first module is compiled, on every thread that compiles one.
{
  const [major, minor] = process.versions.v8.split(".").map(Number);
  if (major < 13 || (major === 13 && minor < 3)) v8.setFlagsFromString("--experimental-wasm-memory64");
}

// A program that recurses deeply (the compiler compiled to Wasm does, over
// its syntax trees) needs more stack than V8 gives the main thread: a module
// given program arguments runs on a worker with this much.
const STACK_MB = 256;

// The shortest scientific text of a positive finite f32, chosen as native
// gs_fmt_f32 chooses it: the fewest significant digits that read back as the
// same f32, of those the nearest to its exact value, and of two as near the
// even one. Exact integers decide each step. toPrecision rounds a decimal tie
// up, and one rounded candidate per length misses shorter text below a power
// of two, where the gap to the next f32 down is half the gap up.
function f32Scientific(magnitude) {
  const view = new DataView(new ArrayBuffer(4));
  view.setFloat32(0, magnitude);
  const bits = view.getUint32(0);
  const biased = bits >>> 23;
  const fraction = bits & 0x7fffff;
  const significand = biased ? fraction | 0x800000 : fraction;
  // The value is quarter * 2^binary; what reads back as it reaches from
  // quarter - below to quarter + 2 in the same unit, ends included when the
  // significand is even, since reading rounds a tie to the even significand.
  const quarter = BigInt(significand) * 4n;
  const binary = (biased || 1) - 152;
  const below = fraction === 0 && biased > 1 ? 1n : 2n;
  const inclusive = significand % 2 === 0;
  // Integers proportional to one unit of the value and one unit of 10^scale.
  const scaled = (scale) => [
    (binary > 0 ? 1n << BigInt(binary) : 1n) * (scale < 0 ? 10n ** BigInt(-scale) : 1n),
    (binary < 0 ? 1n << BigInt(-binary) : 1n) * (scale > 0 ? 10n ** BigInt(scale) : 1n),
  ];
  let exponent = Math.floor(Math.log10(magnitude));
  for (;;) {
    const [valueUnit, decimalUnit] = scaled(exponent);
    const leading = quarter * valueUnit / decimalUnit;
    if (leading >= 10n) exponent++;
    else if (leading < 1n) exponent--;
    else break;
  }
  for (let precision = 1; ; precision++) {
    const [valueUnit, decimalUnit] = scaled(exponent - precision + 1);
    const exact = quarter * valueUnit;
    const low = (quarter - below) * valueUnit;
    const high = (quarter + 2n) * valueUnit;
    const truncated = exact / decimalUnit;
    let best;
    let bestDistance;
    for (const digits of [truncated, truncated + 1n]) {
      const candidate = digits * decimalUnit;
      if (inclusive ? candidate < low || candidate > high : candidate <= low || candidate >= high) continue;
      const distance = candidate > exact ? candidate - exact : exact - candidate;
      if (best === undefined || distance < bestDistance || (distance === bestDistance && digits % 2n === 0n)) {
        best = digits;
        bestDistance = distance;
      }
    }
    if (best !== undefined) {
      // A carry to 10^precision spells one more digit at the next power.
      const text = best.toString();
      const digits = text.replace(/0+$/, "");
      return digits[0] + (digits.length > 1 ? "." + digits.slice(1) : "") + "e" + (exponent + text.length - precision);
    }
  }
}

export function gooseFloat(value, bits = 64) {
  if (bits === 32) value = Math.fround(value);
  if (Number.isNaN(value)) return "nan";
  if (value === Infinity) return "inf";
  if (value === -Infinity) return "-inf";
  const negative = value < 0 || Object.is(value, -0);
  if (value === 0) return negative ? "-0.0" : "0.0";
  const magnitude = Math.abs(value);
  const shortest = bits === 32 ? f32Scientific(magnitude) : magnitude.toString();
  const [mantissa, exponentText = "0"] = shortest.toLowerCase().split("e");
  const point = mantissa.includes(".") ? mantissa.indexOf(".") : mantissa.length;
  let digits = mantissa.replace(".", "");
  let leading = 0;
  while (digits[leading] === "0") leading++;
  const exponent = Number(exponentText) + point - leading - 1;
  digits = digits.slice(leading).replace(/0+$/, "");
  let text;
  if (exponent < -4 || exponent >= Math.max(15, digits.length)) {
    text = digits[0];
    if (digits.length > 1) text += "." + digits.slice(1);
    text += "e" + (exponent < 0 ? "-" : "+") + String(Math.abs(exponent)).padStart(2, "0");
  } else if (exponent < 0) {
    text = "0." + "0".repeat(-exponent - 1) + digits;
  } else if (digits.length <= exponent + 1) {
    text = digits + "0".repeat(exponent + 1 - digits.length) + ".0";
  } else {
    text = digits.slice(0, exponent + 1) + "." + digits.slice(exponent + 1);
  }
  return (negative ? "-" : "") + text;
}

function cRound(x) {
  if (!Number.isFinite(x) || x === 0) return x;
  const a = Math.abs(x);
  const t = Math.trunc(a);
  const r = a - t >= 0.5 ? t + 1 : t;
  return x < 0 ? -r : r;
}

const f64Buf = new ArrayBuffer(8);
const f64View = new DataView(f64Buf);
function pureFrexp(x) {
  if (x === 0 || !Number.isFinite(x)) return [x, 0];
  f64View.setFloat64(0, x, true);
  let bits = f64View.getBigUint64(0, true);
  let exp = Number((bits >> 52n) & 0x7ffn);
  let adjust = 0;
  if (exp === 0) {
    f64View.setFloat64(0, x * 18014398509481984.0, true); // 2^54
    bits = f64View.getBigUint64(0, true);
    exp = Number((bits >> 52n) & 0x7ffn);
    adjust = -54;
  }
  const e = exp - 1022 + adjust;
  f64View.setBigUint64(0, (bits & 0x800fffffffffffffn) | (1022n << 52n), true);
  return [f64View.getFloat64(0, true), e];
}

function pureLdexp(x, exp) {
  if (x === 0 || !Number.isFinite(x) || exp === 0) return x;
  let v = x;
  let e = exp | 0;
  while (e > 1023) {
    v *= 8.98846567431158e307; // 2^1023
    e -= 1023;
    if (!Number.isFinite(v)) return v;
  }
  while (e < -1022) {
    v *= 2.2250738585072014e-308; // 2^-1022
    e += 1022;
    if (v === 0) return v;
  }
  f64View.setBigUint64(0, BigInt(e + 1023) << 52n, true);
  return v * f64View.getFloat64(0, true);
}

class ProgramExit extends Error {
  constructor(code) {
    super("program exit");
    this.code = code;
  }
}

// `input` is stdin: bytes as given, or a string as its UTF-8 bytes. fd_read
// sees exactly those bytes. Scalar imports read tokens from a byte-for-byte
// latin1 view, split on ASCII whitespace as the C++ host splits them.
// `programArguments` are what the program's os.arg sees, the program first.
export async function runModule(bytes, input = "", programArguments = ["program"], resourceDir = null, options = {}) {
  // The CLI passes null. Only a guest read should wait for stdin to close.
  let buffer = input === null ? null : Buffer.from(input);
  const readInput = () => buffer ??= readFileSync(0);
  let tokens;
  let cursor = 0;
  let instance;
  let sink = 0n;
  const chunks = [];
  const errors = [];
  let stdinPosition = 0;
  const append = (text) => {
    const buf = Buffer.from(text);
    if (options.onStdout) options.onStdout(buf);
    else chunks.push(buf);
  };
  const writeStdout = (buf) => {
    if (options.onStdout) options.onStdout(buf);
    else chunks.push(buf);
  };
  const contained = Boolean(options.contained);
  const token = () => {
    tokens ??= readInput().toString("latin1").split(/[ \t\n\r\f\v]+/).filter(Boolean);
    if (cursor >= tokens.length) throw new Error("host input exhausted");
    return tokens[cursor++];
  };
  const address = (value) => {
    if (typeof value === "number") {
      if (!Number.isSafeInteger(value) || value < -2147483648) throw new Error("invalid host address");
      // Direct i32 pointers arrive signed; WASI64 pointers already converted to
      // Number must retain all their bits, including addresses above 4 GiB.
      return value < 0 ? value >>> 0 : value;
    }
    const unsigned = BigInt.asUintN(64, value);
    if (unsigned > BigInt(Number.MAX_SAFE_INTEGER)) throw new Error("host address is too large");
    return Number(unsigned);
  };
  const memoryView = (pointer, length) => {
    if (!instance) throw new Error("host memory is unavailable during module initialization");
    const start = address(pointer);
    const size = address(length);
    const memory = instance.exports.memory;
    if (!(memory instanceof WebAssembly.Memory) || start > memory.buffer.byteLength || size > memory.buffer.byteLength - start) {
      throw new Error("host write is outside exported memory");
    }
    return new Uint8Array(memory.buffer, start, size);
  };
  const memoryBytes = (pointer, length) => Buffer.from(memoryView(pointer, length));
  const formatFloat = (pointer, value, bits) => {
    const text = Buffer.from(gooseFloat(value, bits));
    if (text.length > 32) throw new Error("formatted float exceeds host buffer");
    memoryView(pointer, 32).set(text);
    return text.length;
  };
  const write64 = (pointer, value) => {
    const bytes = memoryView(pointer, 8);
    new DataView(bytes.buffer, bytes.byteOffset, 8).setBigUint64(0, BigInt(value), true);
  };
  const read64 = (pointer) => {
    const bytes = memoryView(pointer, 8);
    return new DataView(bytes.buffer, bytes.byteOffset, 8).getBigUint64(0, true);
  };
  const iovecs = (pointer, count) => {
    const base = address(pointer);
    const length = address(count);
    memoryView(base, length * 16);
    const result = [];
    for (let i = 0; i < length; i++) result.push([read64(base + i * 16), read64(base + i * 16 + 8)]);
    return result;
  };
  // A slice argument. A 32-bit module passes one i64 of pointer (low 32 bits)
  // and element count; a 64-bit one passes the pointer and the count as two
  // i64, since its slice, a v128, cannot cross to the host. `sliced` gives an
  // import the same arguments either way: `kinds` has an "s" for each slice
  // parameter, which arrives as its bytes, and another letter for each other.
  const sliced = (kinds, action) => (...values) => {
    const wide = values.length > kinds.length;
    const converted = [];
    let at = 0;
    for (const kind of kinds) {
      if (kind !== "s") converted.push(values[at++]);
      else if (wide) { converted.push(memoryBytes(values[at], values[at + 1])); at += 2; }
      else {
        const packed = BigInt.asUintN(64, values[at++]);
        converted.push(memoryBytes(Number(packed & 0xffffffffn), Number(packed >> 32n)));
      }
    }
    return action(...converted);
  };
  // Appends to the growable byte array whose control is at `control`: the
  // module's exported goose.reserve makes the room, as a push in the program
  // would, and says where the bytes go (docs/TARGET.md).
  const appendBytes = (control, data) => {
    const reserve = instance.exports["goose.reserve"];
    if (typeof reserve !== "function") throw new Error("module does not export goose.reserve");
    const wide = typeof control === "bigint";
    const destination = reserve(control, wide ? BigInt(data.length) : data.length);
    memoryView(destination, data.length).set(data);
  };
  const tried = (action) => { try { return action() ? 1 : 0; } catch { return 0; } };
  const byteSet = (pointer) => memoryView(pointer, 256);
  const imports = {
    goose: {
      write: (pointer, length) => writeStdout(memoryBytes(pointer, length)),
      print_i64: (value) => append(BigInt.asIntN(64, value).toString()),
      print_u64: (value) => append(BigInt.asUintN(64, value).toString()),
      print_f64: (value) => append(gooseFloat(value, 64)),
      print_f32: (value) => append(gooseFloat(value, 32)),
      format_f64: (pointer, value) => formatFloat(pointer, value, 64),
      format_f32: (pointer, value) => formatFloat(pointer, value, 32),
      print_bool: (value) => append(value ? "true" : "false"),
      newline: () => append("\n"),
      abort: (pointer, length, line) => {
        const message = memoryBytes(pointer, length).toString("utf8");
        if (contained) throw new Error(`${message} (line ${line})`);
        throw new Error(`goose runtime error: ${message} (line ${line})`);
      },
      exit: (code) => { throw new ProgramExit(code); },
    },
    env: {
      bench_input: () => {
        const text = token();
        if (!/^[+-]?\d+$/.test(text)) throw new Error("host input is not an i64");
        const value = BigInt(text);
        if (value < -(1n << 63n) || value >= (1n << 63n)) throw new Error("host input exceeds i64");
        return value;
      },
      bench_input_f64: () => {
        const text = token().toLowerCase();
        if (text === "nan") return NaN;
        if (text === "inf" || text === "+inf") return Infinity;
        if (text === "-inf") return -Infinity;
        const value = Number(text);
        if (Number.isNaN(value)) throw new Error("host input is not an f64");
        return value;
      },
      bench_clock: () => process.hrtime.bigint(),
      bench_barrier: (value) => { sink = value; return sink; },
      bench_sink: (value) => { sink = value; },
      emscripten_notify_memory_growth: () => {},
      // The stdlib's `os` externs, for a program that reads and writes files
      // (the compiler itself among them). Text goes out through the same
      // buffers as print.
      gs_os_read_file_range: sliced("siir", (path, offset, limit, control) => {
        if (offset < 0n || limit < 0n) return -1n;
        let fd, data;
        try {
          fd = openSync(path, "r");
          const chunks = [];
          for (let count = 0n; count < limit;) {
            const left = limit - count;
            const chunk = Buffer.allocUnsafe(Number(left < 65536n ? left : 65536n));
            const n = readSync(fd, chunk, 0, chunk.length, offset + count);
            if (n === 0) break;
            chunks.push(chunk.subarray(0, n));
            count += BigInt(n);
          }
          data = Buffer.concat(chunks);
        } catch { return -1n; }
        finally { if (fd !== undefined) closeSync(fd); }
        appendBytes(control, data);
        return BigInt(data.length);
      }),
      gs_os_read_file: sliced("sr", (path, control) => tried(() => { appendBytes(control, readFileSync(path.toString("utf8"))); return true; })),
      gs_os_write_file: sliced("ss", (path, data) => tried(() => { writeFileSync(path.toString("utf8"), data); return true; })),
      gs_os_write_file_atomic: sliced("ss", (path, data) => tried(() => {
        const target = path.toString("utf8");
        const tmp = `${target}.tmp-${process.pid}-${randomBytes(6).toString("hex")}`;
        try {
          writeFileSync(tmp, data);
          renameSync(tmp, target);
        } catch (err) {
          try { unlinkSync(tmp); } catch {}
          throw err;
        }
        return true;
      })),
      gs_os_append_file: sliced("ss", (path, data) => tried(() => { appendFileSync(path.toString("utf8"), data); return true; })),
      gs_os_file_exists: sliced("s", (path) => tried(() => statSync(path.toString("utf8")).isFile())),
      gs_os_remove_file: sliced("s", (path) => tried(() => { unlinkSync(path.toString("utf8")); return true; })),
      gs_os_rename_file: sliced("ss", (from, to) => tried(() => { renameSync(from.toString("utf8"), to.toString("utf8")); return true; })),
      gs_os_realpath: (...rest) => {
        const wide = rest.length > 2;
        let pPtr, pLen, oPtr, oLen;
        if (wide) {
          pPtr = rest[0]; pLen = address(rest[1]); oPtr = rest[2]; oLen = address(rest[3]);
        } else {
          const p0 = BigInt.asUintN(64, rest[0]);
          const p1 = BigInt.asUintN(64, rest[1]);
          pPtr = Number(p0 & 0xffffffffn); pLen = Number(p0 >> 32n);
          oPtr = Number(p1 & 0xffffffffn); oLen = Number(p1 >> 32n);
        }
        if (oLen <= 0) return -1n;
        const path = memoryBytes(pPtr, pLen);
        if (path.includes(0)) return -1n;
        try {
          const resolved = Buffer.from(realpathSync(path.toString("utf8")));
          if (resolved.length >= oLen) return -1n;
          memoryView(oPtr, resolved.length).set(resolved);
          return BigInt(resolved.length);
        } catch {
          return -1n;
        }
      },
      gs_os_make_dir: sliced("s", (path) => tried(() => {
        const target = path.toString("utf8");
        try { mkdirSync(target); return true; }
        catch (err) { return err && err.code === "EEXIST" && statSync(target).isDirectory(); }
      })),
      gs_os_is_dir: sliced("s", (path) => tried(() => statSync(path.toString("utf8")).isDirectory())),
      gs_os_remove_dir: sliced("s", (path) => tried(() => { rmdirSync(path.toString("utf8")); return true; })),
      gs_os_list_dir: sliced("sr", (path, control) => tried(() => {
        const names = readdirSync(path.toString("utf8")).filter((name) => !name.includes("\n")).sort();
        appendBytes(control, Buffer.from(names.map((name) => `${name}\n`).join("")));
        return true;
      })),
      gs_os_read_line: (control) => {
        const stdin = readInput();
        if (stdinPosition >= stdin.length) return 0;
        const nl = stdin.indexOf(10, stdinPosition);
        let line;
        if (nl < 0) {
          line = stdin.subarray(stdinPosition);
          stdinPosition = stdin.length;
        } else {
          line = stdin.subarray(stdinPosition, nl);
          stdinPosition = nl + 1;
        }
        if (nl >= 0 && line.length > 0 && line[line.length - 1] === 13) line = line.subarray(0, line.length - 1);
        appendBytes(control, line);
        return 1;
      },
      gs_os_read_stdin: (control) => {
        const stdin = readInput();
        if (stdinPosition < stdin.length) {
          appendBytes(control, stdin.subarray(stdinPosition));
          stdinPosition = stdin.length;
        }
      },
      gs_os_read_stdin_max: (control, max) => {
        const limit = Number(BigInt.asIntN(64, max));
        if (limit <= 0) return 0;
        const stdin = readInput();
        if (stdinPosition >= stdin.length) return 0;
        const end = Math.min(stdin.length, stdinPosition + limit);
        appendBytes(control, stdin.subarray(stdinPosition, end));
        stdinPosition = end;
        return 1;
      },
      gs_os_write_stdout: sliced("s", (text) => { chunks.push(text); }),
      gs_os_write_stderr: sliced("s", (text) => { errors.push(text); }),
      gs_os_flush_stdout: () => {},
      gs_os_arg_count: () => BigInt(programArguments.length),
      gs_os_arg: (index, control) => {
        const at = Number(BigInt.asIntN(64, index));
        if (at >= 0 && at < programArguments.length) appendBytes(control, Buffer.from(programArguments[at]));
      },
      gs_os_getenv: sliced("sr", (name, control) => {
        const value = process.env[name.toString("utf8")];
        if (value === undefined) return 0;
        appendBytes(control, Buffer.from(value));
        return 1;
      }),
      gs_os_resource_dir: (control) => {
        if (!resourceDir) return 0;
        const text = resourceDir.endsWith(pathSep) ? resourceDir : resourceDir + pathSep;
        appendBytes(control, Buffer.from(text));
        return 1;
      },
      gs_os_clock_ns: () => process.hrtime.bigint(),
      gs_os_time_ns: () => BigInt(Date.now()) * 1000000n,
      gs_os_sleep_ms: (ms) => {
        const delay = Number(BigInt.asIntN(64, ms));
        if (delay > 0) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, delay);
      },
      gs_os_random_u64: () => randomBytes(8).readBigInt64LE(0),
      gs_os_random_bytes: (...rest) => {
        const wide = rest.length > 1;
        let ptr, len;
        if (wide) { ptr = rest[0]; len = address(rest[1]); }
        else { const packed = BigInt.asUintN(64, rest[0]); ptr = Number(packed & 0xffffffffn); len = Number(packed >> 32n); }
        if (len > 0) {
          const view = memoryView(ptr, len);
          try {
            view.set(randomBytes(len));
          } catch {
            return 0;
          }
        }
        return 1;
      },
      gs_f64_digits: (x, ...rest) => {
        const wide = rest.length > 2;
        let ptr, len, pointPtr;
        if (wide) { ptr = rest[0]; len = address(rest[1]); pointPtr = rest[2]; }
        else {
          const packed = BigInt.asUintN(64, rest[0]);
          ptr = Number(packed & 0xffffffffn); len = Number(packed >> 32n); pointPtr = rest[1];
        }
        if (!Number.isFinite(x) || x === 0) return 0n;
        const [mantissa, expText = "0"] = Math.abs(x).toString().toLowerCase().split("e");
        const dot = mantissa.includes(".") ? mantissa.indexOf(".") : mantissa.length;
        let digits = mantissa.replace(".", "");
        let leading = 0;
        while (digits[leading] === "0") leading++;
        const point = Number(expText) + dot - leading;
        digits = digits.slice(leading).replace(/0+$/, "");
        const bytes = Buffer.from(digits);
        const n = Math.min(bytes.length, len);
        if (n > 0) memoryView(ptr, n).set(bytes.subarray(0, n));
        write64(pointPtr, BigInt.asUintN(64, BigInt(point)));
        return BigInt(n);
      },
      // std's byte-set searches: a set's members are its first 256 bytes.
      gs_find_any: sliced("sr", (data, set) => {
        const members = byteSet(set);
        for (let i = 0; i < data.length; i++) if (members[data[i]]) return BigInt(i);
        return -1n;
      }),
      gs_find_pair: sliced("srrr", (data, first, distance, second) => {
        const a = byteSet(first), b = byteSet(second), d = Number(distance);
        if (d < 0 || d >= data.length) return -1n;
        for (let i = 0; i + d < data.length; i++) if (a[data[i]] && b[data[i + d]]) return BigInt(i);
        return -1n;
      }),
      gs_trim_memory: () => 0,
      // stdlib/math.goose and stdlib/json.goose libm externs.
      frexp: (x, ptr) => {
        const [mant, exp] = pureFrexp(x);
        const bytes = memoryView(ptr, 4);
        new DataView(bytes.buffer, bytes.byteOffset, 4).setInt32(0, exp, true);
        return mant;
      },
      ldexp: (x, exp) => pureLdexp(x, exp),
      sin: (x) => Math.sin(x),
      gs_sin: (x) => Math.sin(x),
      gs_sinf: (x) => Math.fround(Math.sin(Math.fround(x))),
      cos: (x) => Math.cos(x),
      gs_cos: (x) => Math.cos(x),
      gs_cosf: (x) => Math.fround(Math.cos(Math.fround(x))),
      tan: (x) => Math.tan(x),
      gs_tan: (x) => Math.tan(x),
      gs_tanf: (x) => Math.fround(Math.tan(Math.fround(x))),
      asin: (x) => Math.asin(x),
      gs_asin: (x) => Math.asin(x),
      gs_asinf: (x) => Math.fround(Math.asin(Math.fround(x))),
      acos: (x) => Math.acos(x),
      gs_acos: (x) => Math.acos(x),
      gs_acosf: (x) => Math.fround(Math.acos(Math.fround(x))),
      atan: (x) => Math.atan(x),
      gs_atan: (x) => Math.atan(x),
      gs_atanf: (x) => Math.fround(Math.atan(Math.fround(x))),
      atan2: (y, x) => Math.atan2(y, x),
      gs_atan2: (y, x) => Math.atan2(y, x),
      gs_atan2f: (y, x) => Math.fround(Math.atan2(Math.fround(y), Math.fround(x))),
      exp: (x) => Math.exp(x),
      gs_exp: (x) => Math.exp(x),
      gs_expf: (x) => Math.fround(Math.exp(Math.fround(x))),
      exp2: (x) => Math.pow(2, x),
      gs_exp2: (x) => Math.pow(2, x),
      gs_exp2f: (x) => Math.fround(Math.pow(2, Math.fround(x))),
      log: (x) => Math.log(x),
      gs_log: (x) => Math.log(x),
      gs_logf: (x) => Math.fround(Math.log(Math.fround(x))),
      log2: (x) => Math.log2(x),
      gs_log2: (x) => Math.log2(x),
      gs_log2f: (x) => Math.fround(Math.log2(Math.fround(x))),
      log10: (x) => Math.log10(x),
      gs_log10: (x) => Math.log10(x),
      gs_log10f: (x) => Math.fround(Math.log10(Math.fround(x))),
      pow: (x, y) => Math.pow(x, y),
      gs_pow: (x, y) => Math.pow(x, y),
      gs_powf: (x, y) => Math.fround(Math.pow(Math.fround(x), Math.fround(y))),
      gs_mul_add: (x, y, z) => x * y + z,
      gs_mul_addf: (x, y, z) => Math.fround(Math.fround(Math.fround(x) * Math.fround(y)) + Math.fround(z)),
      round: (x) => cRound(x),
      gs_round: (x) => cRound(x),
      roundf: (x) => Math.fround(cRound(Math.fround(x))),
      gs_roundf: (x) => Math.fround(cRound(Math.fround(x))),
      fmod: (x, y) => x % y,
      gs_fmod: (x, y) => x % y,
      fmodf: (x, y) => Math.fround(Math.fround(x) % Math.fround(y)),
      gs_fmodf: (x, y) => Math.fround(Math.fround(x) % Math.fround(y)),
      sinh: (x) => Math.sinh(x),
      gs_sinh: (x) => Math.sinh(x),
      gs_sinhf: (x) => Math.fround(Math.sinh(Math.fround(x))),
      cosh: (x) => Math.cosh(x),
      gs_cosh: (x) => Math.cosh(x),
      gs_coshf: (x) => Math.fround(Math.cosh(Math.fround(x))),
      tanh: (x) => Math.tanh(x),
      gs_tanh: (x) => Math.tanh(x),
      gs_tanhf: (x) => Math.fround(Math.tanh(Math.fround(x))),
      asinh: (x) => Math.asinh(x),
      gs_asinh: (x) => Math.asinh(x),
      acosh: (x) => Math.acosh(x),
      gs_acosh: (x) => Math.acosh(x),
      atanh: (x) => Math.atanh(x),
      gs_atanh: (x) => Math.atanh(x),
      hypot: (x, y) => Math.hypot(x, y),
      gs_hypot: (x, y) => Math.hypot(x, y),
      gs_hypotf: (x, y) => Math.fround(Math.hypot(Math.fround(x), Math.fround(y))),
      cbrt: (x) => Math.cbrt(x),
      gs_cbrt: (x) => Math.cbrt(x),
      gs_cbrtf: (x) => Math.fround(Math.cbrt(Math.fround(x))),
      expm1: (x) => Math.expm1(x),
      gs_expm1: (x) => Math.expm1(x),
      gs_expm1f: (x) => Math.fround(Math.expm1(Math.fround(x))),
      log1p: (x) => Math.log1p(x),
      gs_log1p: (x) => Math.log1p(x),
      gs_log1pf: (x) => Math.fround(Math.log1p(Math.fround(x))),
      // No process can be started from here: libc's system fails.
      system: () => -1,
    },
    // Emscripten's standalone LP64 C profile has WASI64 pointers and size_t,
    // including 16-byte iovecs. This is deliberately not Node's WASI32 ABI.
    wasi_snapshot_preview1: {
      args_sizes_get: (argc, size) => { write64(argc, 1); write64(size, 8); return 0; },
      args_get: (argv, buffer) => {
        write64(argv, address(buffer));
        memoryView(buffer, 8).set(Buffer.from("program\0"));
        return 0;
      },
      environ_sizes_get: (count, size) => { write64(count, 0); write64(size, 0); return 0; },
      environ_get: () => 0,
      proc_exit: (code) => { throw new ProgramExit(code); },
      clock_time_get: (clock, _precision, out) => {
        if (clock === 0) write64(out, BigInt(Date.now()) * 1000000n);
        else if (clock === 1) write64(out, process.hrtime.bigint());
        else return 28;
        return 0;
      },
      fd_write: (fd, pointer, count, written) => {
        if (fd !== 1 && fd !== 2) return 8;
        let total = 0;
        for (const [start, length] of iovecs(pointer, count)) {
          const bytes = memoryBytes(start, length);
          (fd === 1 ? chunks : errors).push(bytes);
          total += bytes.length;
        }
        write64(written, total);
        return 0;
      },
      fd_read: (fd, pointer, count, read) => {
        if (fd !== 0) return 8;
        const stdin = readInput();
        let total = 0;
        for (const [start, length] of iovecs(pointer, count)) {
          const size = Math.min(address(length), stdin.length - stdinPosition);
          memoryView(start, size).set(stdin.subarray(stdinPosition, stdinPosition + size));
          stdinPosition += size;
          total += size;
          if (size < address(length)) break;
        }
        write64(read, total);
        return 0;
      },
      fd_close: (fd) => fd >= 0 && fd <= 2 ? 0 : 8,
      fd_seek: (fd) => fd >= 0 && fd <= 2 ? 70 : 8,
    },
  };
  const started = process.hrtime.bigint();
  let instantiated = started;
  let exitCode = 0;
  let error = "";
  let coordinator = null;
  try {
    const compiledModule = bytes instanceof WebAssembly.Module ? bytes : await WebAssembly.compile(bytes);
    const hasThreads = WebAssembly.Module.exports(compiledModule).some((e) => e.name === "goose.worker");
    if (hasThreads) {
      let threadClient = options.rpcClient ?? null;
      if (!threadClient) {
        const defaultThreads = typeof availableParallelism === "function" ? availableParallelism() : 1;
        const requested = options.threads ?? (process.env.GOOSE_THREADS ? Number.parseInt(process.env.GOOSE_THREADS, 10) : defaultThreads);
        const sharedQueueOpt = options.sharedQueue ?? (
          process.env.GOOSE_SHARED_QUEUE === "0" || process.env.GOOSE_SHARED_QUEUE === "false" ? false : undefined
        );
        const sharedQueueSlotsOpt = options.sharedQueueSlots ?? (
          process.env.GOOSE_SHARED_QUEUE_SLOTS ? Number.parseInt(process.env.GOOSE_SHARED_QUEUE_SLOTS, 10) : undefined
        );
        coordinator = new GooseThreadCoordinator({
          threads: requested,
          sharedQueue: sharedQueueOpt,
          sharedQueueSlots: sharedQueueSlotsOpt,
          onStdout: (chunk) => chunks.push(Buffer.from(chunk)),
          onStderr: (chunk) => errors.push(Buffer.from(chunk)),
          createWorker: (onMessage, onError) => {
            const worker = new Worker(new URL(import.meta.url), {
              workerData: {
                gooseThreadWorker: true,
                module: compiledModule,
                sabBuffer: coordinator.sabBuffer,
                programArguments,
                resourceDir,
                hardwareThreads: coordinator.hardwareThreads,
              },
            });
            worker.on("message", onMessage);
            worker.on("error", onError);
            return {
              currentRunId: null,
              currentContained: false,
              run(runId, workerId, payload, workerContained, arrays) {
                const owned = ensureOwnedBytes(payload);
                const xfer = transferListFor(owned, arrays);
                const msg = { type: "run_worker", runId, workerId, packet: owned, contained: workerContained, arrays };
                if (xfer.length > 0) worker.postMessage(msg, xfer);
                else worker.postMessage(msg);
              },
              reply(msg, transfers) {
                if (transfers && transfers.length > 0) worker.postMessage(msg, transfers);
                else worker.postMessage(msg);
              },
              terminate() {
                worker.terminate();
              },
            };
          },
        });
        threadClient = coordinator;
      }
      const threadImports = createThreadImports(threadClient, {
        getMemory: () => instance.exports.memory,
        getPacketAlloc: () => instance.exports["goose.packet_alloc"],
        selfRunId: options.workerCall ? options.workerCall.runId : null,
        arrays: options.workerCall?.arrays,
        onFatal: (fatal) => {
          if (fatal.kind === "exit") throw new ProgramExit(fatal.code);
          throw new Error(fatal.message);
        },
      });
      Object.assign(imports.goose, threadImports);
      imports.env.gs_os_sleep_ms = new WebAssembly.Suspending(async (ms) => {
        const delay = Number(BigInt.asIntN(64, BigInt(ms)));
        if (delay > 0) await new Promise((r) => setTimeout(r, delay));
      });
    }
    instance = await WebAssembly.instantiate(compiledModule, imports);
    if (typeof instance.exports.__set_stack_limits === "function") {
      instance.exports.emscripten_stack_init();
      instance.exports.__set_stack_limits(
        instance.exports.emscripten_stack_get_base(), instance.exports.emscripten_stack_get_end(),
      );
    }
    instantiated = process.hrtime.bigint();
    if (options.workerCall) {
      const { workerId, packet } = options.workerCall;
      const workerFn = instance.exports["goose.worker"];
      if (typeof workerFn !== "function") throw new Error("module does not export goose.worker");
      const is64 = typeof instance.exports["goose.packet_alloc"](0) === "bigint";
      let ptrVal = is64 ? 0n : 0;
      if (packet.length > 0) {
        ptrVal = instance.exports["goose.packet_alloc"](packet.length);
        memoryView(ptrVal, packet.length).set(packet);
      }
      const invoke = WebAssembly.promising(workerFn);
      await invoke(workerId, ptrVal, packet.length);
    } else {
      if (typeof instance.exports._start !== "function") throw new Error("module does not export _start");
      if (hasThreads) {
        const invoke = WebAssembly.promising(instance.exports._start);
        await invoke();
        if (coordinator) {
          const fatal = await coordinator.joinAll();
          if (fatal) {
            if (fatal.kind === "exit") throw new ProgramExit(fatal.code);
            if (fatal.kind === "abort") throw new Error(fatal.message);
          }
        }
      } else {
        instance.exports._start();
      }
    }
  } catch (failure) {
    if (coordinator) {
      coordinator.shutdownFatal(
        failure instanceof ProgramExit
          ? { kind: "exit", code: failure.code }
          : { kind: "abort", message: failure instanceof Error ? failure.message : String(failure) },
      );
      await coordinator.joinAll();
    }
    if (failure instanceof ProgramExit) exitCode = failure.code;
    else {
      exitCode = 1;
      error = failure instanceof Error ? failure.message : String(failure);
    }
  } finally {
    coordinator?.dispose();
  }
  const ended = process.hrtime.bigint();
  // A module built with --wasm-region-stats exports its region table and
  // keeps each region's high-water mark. GOOSE_REGION_STATS=1 prints the
  // largest; GOOSE_REGION_PROFILE=path writes them all as "index bytes"
  // lines, what --wasm-region-profile reads.
  if ((process.env.GOOSE_REGION_STATS || process.env.GOOSE_REGION_PROFILE) && instance && (instance.exports["goose.region_meta"] instanceof WebAssembly.Global || instance.exports["goose.region_table"] instanceof WebAssembly.Global)) {
    const view = new DataView(instance.exports.memory.buffer);
    const count = instance.exports["goose.region_count"].value;
    const used = [];
    if (instance.exports["goose.region_meta"] instanceof WebAssembly.Global) {
      const meta = address(instance.exports["goose.region_meta"].value);
      const read64 = (at) => at + 8 > view.byteLength ? 0 : Number(view.getBigUint64(at, true));
      for (let region = 0; region < count; region++) {
        const slot = meta + region * 32;
        const limit = read64(slot + 8), base = read64(slot + 16), peak = read64(slot + 24);
        if (peak > base) used.push([peak - base, region, Math.max(0, limit - base)]);
      }
    } else {
      const table = instance.exports["goose.region_table"].value, wide = typeof table === "bigint", word = wide ? 8 : 4;
      const read = (at) => at + word > view.byteLength ? 0 : wide ? Number(view.getBigUint64(at, true)) : view.getUint32(at, true);
      const start = address(table);
      for (let region = 0; region < count; region++) {
        // A region ends in its cursor, its start and its high-water mark.
        const end = read(start + (region + 1) * word), base = read(end - 2 * word), peak = read(end - word);
        if (peak > base) used.push([peak - base, region, end - read(start + region * word)]);
      }
    }
    if (process.env.GOOSE_REGION_PROFILE) writeFileSync(process.env.GOOSE_REGION_PROFILE, used.map(([bytes, region]) => `${region} ${bytes}\n`).join(""));
    used.sort((a, b) => b[0] - a[0]);
    if (process.env.GOOSE_REGION_STATS) errors.push(Buffer.from(`regions: ${count}, memory ${view.byteLength}; most used ` +
      used.slice(0, 12).map(([bytes, region, size]) => `#${region}:${bytes}/${size}`).join(" ") + "\n"));
  }
  return {
    stdout: Buffer.concat(chunks), stderr: Buffer.concat(errors).toString("utf8") + error, exitCode,
    timing: {
      engine: "V8", node: process.version, v8: process.versions.v8,
      compile_instantiate_ns: Number(instantiated - started),
      start_function_ns: Number(ended - instantiated),
      engine_total_ns: Number(ended - started),
    },
  };
}

function printResult(result) {
  process.stdout.write(result.stdout);
  if (result.stderr) process.stderr.write(result.stderr.endsWith("\n") ? result.stderr : result.stderr + "\n");
}

async function runBatch(module, resourceDir, threads) {
  const jobs = JSON.parse(readFileSync(0, "utf8"));
  if (!Array.isArray(jobs) || !jobs.every(args => Array.isArray(args) && args.every(a => typeof a === "string"))) {
    throw new Error("--batch expects a JSON array of argument arrays on stdin");
  }
  const worker = new Worker(new URL(import.meta.url), {
    workerData: { module, resourceDir, threads, jobs },
    resourceLimits: { stackSizeMb: STACK_MB },
  });
  worker.on("message", printResult);
  process.exitCode = await new Promise((resolve, reject) => {
    worker.once("error", reject);
    worker.once("exit", resolve);
  });
}

async function main() {
  const args = process.argv.slice(2);
  if (!args.length || args[0] === "--help") {
    process.stdout.write("usage: node scripts/run_wasm.mjs module.wasm [--threads N] [--timing-json path] [-- program arguments]\nUse --batch instead of -- to read a JSON array of argument arrays from stdin.\nInput scalars are read from stdin.\n");
    return;
  }
  let module;
  let timingPath;
  let batch = false;
  let threadsOpt;
  const separator = args.indexOf("--");
  const hosted = separator >= 0;
  const extraProgramArgs = hosted ? args.splice(separator).slice(1) : [];
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--batch") {
      batch = true;
    } else if (args[i] === "--timing-json" && i + 1 < args.length) {
      timingPath = args[++i];
    } else if (args[i] === "--threads" && i + 1 < args.length) {
      threadsOpt = Number.parseInt(args[++i], 10);
      if (!(threadsOpt >= 1)) throw new Error("invalid --threads value");
    } else if (!args[i].startsWith("-") && !module) {
      module = args[i];
    } else {
      throw new Error("unknown runner arguments");
    }
  }
  if (!module) throw new Error("missing module path");
  const programArguments = [module, ...extraProgramArgs];
  const resourceDir = dirname(resolvePath(module));
  if (batch) {
    if (hosted || timingPath) throw new Error("--batch cannot be combined with -- or --timing-json");
    return runBatch(module, resourceDir, threadsOpt);
  }
  const result = !hosted ? await runModule(readFileSync(module), null, programArguments, resourceDir, { threads: threadsOpt }) : await new Promise((resolve, reject) => {
    const worker = new Worker(new URL(import.meta.url), {
      workerData: { module, programArguments, resourceDir, threads: threadsOpt },
      resourceLimits: { stackSizeMb: STACK_MB },
    });
    worker.once("message", resolve);
    worker.once("error", reject);
  });
  printResult(result);
  if (timingPath) writeFileSync(timingPath, JSON.stringify(result.timing, null, 2) + "\n");
  process.exitCode = result.exitCode;
}

if (!isMainThread && workerData && workerData.gooseThreadWorker) {
  const listeners = new Set();
  const rpcClient = createWorkerRpcClient(
    (msg, transfers) => (transfers && transfers.length > 0 ? parentPort.postMessage(msg, transfers) : parentPort.postMessage(msg)),
    (fn) => listeners.add(fn),
    workerData.hardwareThreads,
    { sabBuffer: workerData.sabBuffer },
  );
  parentPort.on("message", (msg) => {
    for (const fn of listeners) fn(msg);
    if (msg && msg.type === "run_worker") {
      const packet = msg.packet instanceof Uint8Array ? msg.packet : new Uint8Array(msg.packet);
      runModule(workerData.module, Buffer.alloc(0), workerData.programArguments, workerData.resourceDir, {
        rpcClient,
        contained: msg.contained,
        workerCall: { runId: msg.runId, workerId: msg.workerId, packet, arrays: msg.arrays },
        onStdout: (chunk) => {
          const owned = ensureOwnedBytes(chunk);
          const xfer = transferListFor(owned);
          if (xfer.length > 0) parentPort.postMessage({ type: "stdout", chunk: owned }, xfer);
          else parentPort.postMessage({ type: "stdout", chunk: owned });
        },
      }).then((res) => {
        if (res.exitCode === 0) {
          parentPort.postMessage({ type: "done", runId: msg.runId, contained: msg.contained, ok: true });
        } else if (res.stderr) {
          parentPort.postMessage({
            type: "done",
            runId: msg.runId,
            contained: msg.contained,
            ok: false,
            error: normalizeWorkerTrap(new Error(res.stderr.trimEnd())),
          });
        } else {
          parentPort.postMessage({ type: "done", runId: msg.runId, contained: msg.contained, ok: true, exitCode: res.exitCode });
        }
      }).catch((err) => {
        parentPort.postMessage({ type: "done", runId: msg.runId, contained: msg.contained, ok: false, error: normalizeWorkerTrap(err) });
      });
    }
  });
} else if (!isMainThread && workerData?.jobs) {
  // Share only the compiled code. Each job gets its own linear memory,
  // imports, argument list and exit status.
  const { module, resourceDir, threads, jobs } = workerData;
  const compiled = await WebAssembly.compile(readFileSync(module));
  for (const args of jobs) {
    const result = await runModule(compiled, "", [module, ...args], resourceDir, { threads });
    parentPort.postMessage(result);
    if (result.exitCode !== 0) {
      process.exitCode = result.exitCode;
      break;
    }
  }
} else if (!isMainThread && workerData && workerData.module) {
  runModule(readFileSync(workerData.module), null, workerData.programArguments, workerData.resourceDir, { threads: workerData.threads })
    .then((result) => parentPort.postMessage(result));
} else if (isMainThread && process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error) => { process.stderr.write(`direct Wasm host: ${error.message}\n`); process.exitCode = 1; });
}
