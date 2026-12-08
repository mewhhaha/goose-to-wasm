#!/usr/bin/env python3
"""Direct Wasm multi-instance threading contracts across Rust and JS hosts."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew"))
STDLIB = ROOT / "stdlib"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
WTIME_AOT = ROOT / "host/wtime-aot/target/release/goose-wtime-aot"
WTIME = ROOT / "host/wtime/target/release/goose-wtime"
RUN_WASM_JS = ROOT / "scripts/run_wasm.mjs"


def compile_wasm(src: Path, out: Path, extra_flags: list[str] | None = None) -> None:
    cmd = [
        str(COMPILER),
        "--target",
        "wasm-direct",
        *(extra_flags or []),
        "--stdlib",
        str(STDLIB),
        str(src),
        "-o",
        str(out),
    ]
    res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise AssertionError(f"compile failed ({res.returncode}): {res.stderr}")


def run_host(cmd: list[str], env: dict[str, str] | None = None, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    return subprocess.run(
        cmd,
        cwd=ROOT,
        env=merged,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def available_hosts() -> list[tuple[str, list[str]]]:
    hosts: list[tuple[str, list[str]]] = []
    if WASMTIME.is_file():
        hosts.append(("wasmtime", [str(WASMTIME)]))
    if WTIME_AOT.is_file():
        hosts.append(("wtime-aot", [str(WTIME_AOT)]))
    if WTIME.is_file():
        hosts.append(("wtime", [str(WTIME)]))
    if shutil.which("node"):
        hosts.append(("node", ["node", str(RUN_WASM_JS)]))
    return hosts


def run_web_host(wasm: Path, threads: int = 2, use_worker_shim: bool = False) -> subprocess.CompletedProcess[str]:
    script = r"""
import fs from "node:fs";
import { Worker as NodeWorker } from "node:worker_threads";
import { runGoose } from "./host/web/index.js";

const [wasmPath, threadsRaw, shimFlag] = process.argv.slice(1);
const threads = Number.parseInt(threadsRaw, 10);
const useShim = shimFlag === "1";

if (useShim) {
  globalThis.Worker = class BrowserWorkerShim {
    constructor(url) {
      const boot = `
        import { parentPort } from "node:worker_threads";
        const ls = new Set();
        globalThis.self = {
          addEventListener(type, fn) { if (type === "message") ls.add(fn); },
          postMessage(msg, transfer) { parentPort.postMessage(msg, transfer); },
        };
        parentPort.on("message", (data) => { for (const fn of ls) fn({ data }); });
        await import(${JSON.stringify(String(url))});
      `;
      this._w = new NodeWorker(boot, { eval: true });
      this._listeners = { message: new Set(), error: new Set() };
      this._w.on("message", (data) => { for (const fn of this._listeners.message) fn({ data }); });
      this._w.on("error", (err) => { for (const fn of this._listeners.error) fn({ error: err, message: err.message }); });
    }
    addEventListener(type, fn) { this._listeners[type]?.add(fn); }
    postMessage(msg, transfer) { this._w.postMessage(msg, transfer); }
    terminate() { return this._w.terminate(); }
  };
}

const bytes = fs.readFileSync(wasmPath);
const res = await runGoose(bytes, { threads, workers: useShim });
if (res.stdout) process.stdout.write(res.stdout);
if (res.stderr) process.stderr.write(res.stderr);
process.exit(res.exitCode);
"""
    return run_host(["node", "--input-type=module", "-e", script, str(wasm), str(threads), "1" if use_worker_shim else "0"])


@unittest.skipUnless(COMPILER.is_file(), f"compiler not found: {COMPILER}")
class DirectWasmThreadsTests(unittest.TestCase):
    def test_non_threaded_module_has_no_thread_abi(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "plain.goose"
            src.write_text('fn main() { print(hardware_threads()); }\n', encoding="utf-8")
            out = tmp_dir / "plain.wasm"
            compile_wasm(src, out, ["-O2"])
            raw = out.read_bytes()
            for symbol in (b"goose.worker", b"goose.packet_alloc", b"thread_spawn", b"qput", b"qget"):
                self.assertNotIn(symbol, raw, f"unexpected threading symbol {symbol!r} in non-threaded module")

    def test_host_controlled_threads_and_rich_queues(self):
        program = """
struct Job { id: i64, label: u8[], values: i64[>..] }
struct Reply { id: i64, total: i64, text: u8[] }

const TAG = "ok";

thread_fn worker(scale: i64, words: u8[][>..]) {
    while true {
        let job = qget<Job>();
        if job.id < 0 { return; }
        var sum: i64 = 0;
        for v in job.values { sum += v * scale; }
        qput(Reply { id: job.id, total: sum + words.len, text: copy(job.label) });
    }
}

fn main() {
    let n = hardware_threads();
    qlimit<Job>(32);
    var words: u8[][>..] = ["alpha", "beta"];
    var hs: i64[>..] = [];
    for _ in 0..n {
        hs.push(thread_spawn(worker, 3, words));
    }
    for i in 0..8 {
        var nums: i64[>..] = [i, i + 1, i + 2];
        qput(Job { id: i, label: TAG, values: copy(nums) });
    }
    for _ in 0..n {
        qput(Job { id: -1, label: "", values: [] });
    }
    var grand: i64 = 0;
    for _ in 0..8 {
        let r = qget<Reply>();
        grand += r.total + r.text.len;
    }
    for h in hs { thread_wait(h); }
    let missed, ok = qpoll<Reply>();
    print(n, " ", grand, " ", ok, " ", missed.id);
}
"""
        hosts = available_hosts()
        self.assertTrue(hosts, "expected at least one Wasm host")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "queues.goose"
            src.write_text(program, encoding="utf-8")
            for mode_name, flags in (("wasm32-O2", ["-O2"]), ("wasm64-O2", ["-O2", "--wasm-memory64"])):
                wasm = tmp_dir / f"queues_{mode_name}.wasm"
                compile_wasm(src, wasm, flags)
                for nthreads in (1, 4):
                    expected = f"{nthreads} 356 false 0\n"
                    for host_name, cmd in hosts:
                        with self.subTest(mode=mode_name, host=host_name, threads=nthreads):
                            r = run_host([*cmd, "--threads", str(nthreads), str(wasm)])
                            self.assertEqual(r.returncode, 0, r.stderr)
                            self.assertEqual(r.stdout, expected)
                    if shutil.which("node"):
                        for shim in (False, True):
                            with self.subTest(mode=mode_name, host="host/web", worker_shim=shim, threads=nthreads):
                                r = run_web_host(wasm, threads=nthreads, use_worker_shim=shim)
                                self.assertEqual(r.returncode, 0, r.stderr)
                                self.assertEqual(r.stdout, expected)

    def test_contained_abort_and_self_wait(self):
        program = """
thread_fn boom(kind: i64) {
    if kind == 1 {
        let x: i64 = 1;
        let y: i64 = 0;
        print(x / y);
    } else {
        let self_id = qget<i64>();
        thread_wait(self_id);
    }
}

fn main() {
    var err_a: u8[>..] = [];
    let a = thread_spawn_contained(boom, 1);
    let ok_a = thread_wait(a, err_a);
    var err_b: u8[>..] = [];
    let b = thread_spawn_contained(boom, 2);
    qput(b);
    let ok_b = thread_wait(b, err_b);
    print(ok_a, " ", err_a.len > 0, " ", ok_b, " ", err_b.len > 0);
}
"""
        hosts = available_hosts()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "contained.goose"
            src.write_text(program, encoding="utf-8")
            wasm = tmp_dir / "contained.wasm"
            compile_wasm(src, wasm, ["-O2"])
            for host_name, cmd in hosts:
                with self.subTest(host=host_name):
                    r = run_host([*cmd, "--threads", "2", str(wasm)])
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, "false true false true\n")
                    self.assertEqual(r.stderr, "")
            if shutil.which("node"):
                for shim in (False, True):
                    with self.subTest(host="host/web", worker_shim=shim):
                        r = run_web_host(wasm, threads=2, use_worker_shim=shim)
                        self.assertEqual(r.returncode, 0, r.stderr)
                        self.assertEqual(r.stdout, "false true false true\n")
                        self.assertEqual(r.stderr, "")

    def test_independent_worker_memories_exceed_single_module_cap(self):
        # Default Wasm32 max memory is 16 MiB (256 pages). Six concurrent workers
        # each grow and hold a 2 MiB array (~4 MiB region peak = ~24 MiB live
        # aggregate) behind a queue barrier, proving per-worker memory isolation.
        program = """
struct Ready { val: i64 }
struct Release { ok: i64 }

thread_fn hold(id: i64, words: i64) {
    var big: i64[>..] = [];
    var i: i64 = 0;
    while i < words {
        big.push(id * 1000003 + i);
        i += 1;
    }
    qput(Ready { val: big[0] + big[words - 1] });
    let _ = qget<Release>();
}

fn main() {
    let n = hardware_threads();
    let words: i64 = 262144;
    var hs: i64[>..] = [];
    for i in 0..n {
        hs.push(thread_spawn(hold, i + 1, words));
    }
    var sum: i64 = 0;
    for _ in 0..n { sum += qget<Ready>().val; }
    for _ in 0..n { qput(Release { ok: 1 }); }
    for h in hs { thread_wait(h); }
    print(n, " ", sum);
}
"""
        hosts = available_hosts()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "isolation.goose"
            src.write_text(program, encoding="utf-8")
            wasm = tmp_dir / "isolation.wasm"
            compile_wasm(src, wasm, ["-O2"])
            # sum for n=6, words=262144: sum_{id=1..6} (2*id*1000003 + 262143) = 42000126 + 1572858 = 43572984
            expected = "6 43572984\n"
            for host_name, cmd in hosts:
                with self.subTest(host=host_name):
                    r = run_host([*cmd, "--threads", "6", str(wasm)])
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, expected)


if __name__ == "__main__":
    unittest.main()
