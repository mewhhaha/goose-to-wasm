#!/usr/bin/env python3
"""Direct Wasm multi-instance threading contracts across Rust and JS hosts."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew"))
STDLIB = ROOT / "stdlib"
WASMTIME = ROOT / "host/rust/target/release/goose-wasmtime"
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
    if shutil.which("node"):
        hosts.append(("node", ["node", str(RUN_WASM_JS)]))
    return hosts


def run_web_host(
    wasm: Path,
    threads: int = 2,
    use_worker_shim: bool = False,
    shared_queue: bool | None = None,
    shared_queue_slots: int | None = None,
) -> subprocess.CompletedProcess[str]:
    script = r"""
import fs from "node:fs";
import { Worker as NodeWorker } from "node:worker_threads";
import { runGoose } from "./host/web/index.js";

const [wasmPath, threadsRaw, shimFlag, sharedQueueRaw, slotsRaw] = process.argv.slice(1);
const threads = Number.parseInt(threadsRaw, 10);
const useShim = shimFlag === "1";
const sharedQueue = sharedQueueRaw === "auto" ? undefined : sharedQueueRaw === "1";
const sharedQueueSlots = slotsRaw === "auto" ? undefined : Number.parseInt(slotsRaw, 10);

if (useShim) {
  globalThis.Worker = class BrowserWorkerShim {
    constructor(url) {
      const boot = `
        import { parentPort } from "node:worker_threads";
        const ls = new Set();
        globalThis.self = {
          addEventListener(type, fn) { if (type === "message") ls.add(fn); },
          postMessage(msg, transfer) {
            if (transfer && transfer.length > 0) parentPort.postMessage(msg, transfer);
            else parentPort.postMessage(msg);
          },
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
    postMessage(msg, transfer) {
      if (transfer && transfer.length > 0) this._w.postMessage(msg, transfer);
      else this._w.postMessage(msg);
    }
    terminate() { return this._w.terminate(); }
  };
}

const bytes = fs.readFileSync(wasmPath);
const res = await runGoose(bytes, { threads, workers: useShim, sharedQueue, sharedQueueSlots });
if (res.stdout) process.stdout.write(res.stdout);
if (res.stderr) process.stderr.write(res.stderr);
// Not process.exit: Node 24 can wait there forever for a thread that compiles
// JavaScript in the background and itself waits for the main thread to collect.
process.exitCode = res.exitCode;
"""
    sq_arg = "auto" if shared_queue is None else ("1" if shared_queue else "0")
    slots_arg = "auto" if shared_queue_slots is None else str(shared_queue_slots)
    return run_host([
        "node", "--input-type=module", "-e", script,
        str(wasm), str(threads), "1" if use_worker_shim else "0", sq_arg, slots_arg,
    ])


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

    def test_private_flat_worker_arrays(self):
        # Reuse a worker, pass both ordinary and separate arguments, and
        # launch again from a worker. Each side can immediately edit its copy.
        program = """
struct Point { x: i64, y: i64 }

thread_fn leaf(rows: Point[>..], expected: i64, empty: u8[>..], weights: i64[>..]) {
    let points = if expected == 2 { 4096 } else { 2 };
    let count = if expected == 0 { 8191 } else { 8192 };
    assert(rows.len == points && rows[0].x == expected && rows[1].y == 25);
    assert(empty.len == 0 && weights.len == count && weights[1] == 17);
    assert(weights[count - 1] == 99);
    if expected == 2 { assert(rows[4095].x == 57); }
    rows[0].x += weights[1];
    rows.push(Point { x: 1, y: 1 });
    assert(rows.len == points + 1);
    qput(rows[0].x + 3);
}

thread_fn relay(rows: Point[>..], id: i64, label: u8[], weights: i64[>..]) {
    assert(label.len == 3 && label[0] == 'o');
    assert(rows[0].x == id && weights[1] == 17);
    var empty: u8[>..] = [];
    let before = rows.len;
    let t = thread_spawn(leaf, rows, id, empty, weights);
    rows[0].x = -2; weights[1] = -1;
    thread_wait(t);
    assert(rows.len == before && rows[0].x == -2);
}

fn main() {
    var rows: Point[>..] = [];
    rows.push(Point { x: 1, y: 5 }); rows.push(Point { x: 9, y: 25 });
    var weights: i64[>..] = [11,17,29];
    for i in 3 {
        // Below the cutoff, mixed, then two separate arrays.
        if i == 2 { rows.resize(4096, Point { x: 57, y: 1 }); }
        weights.resize(if i == 0 { 8191 } else { 8192 }, 99);
        let before = rows.len;
        rows[0].x = i; weights[1] = 17;
        let t = thread_spawn_contained(relay, rows, i, "one", weights);
        rows[0].x = -1; weights[1] = 0;
        var error: u8[>..] = [];
        assert(thread_wait(t, error));
        assert(rows.len == before && rows[0].x == -1 && weights[1] == 0);
        print(qget<i64>());
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "snapshots.goose"
            src.write_text(program, encoding="utf-8")
            wasm = src.with_suffix(".wasm")
            flags = ["-O2", "--wasm-memory64", "--wasm-max-pages", "4096"]
            compile_wasm(src, wasm, flags)
            self.assertNotIn(b"thread_spawnv", wasm.read_bytes())
            compile_wasm(src, wasm, [*flags, "--wasm-worker-arrays"])
            self.assertIn(b"thread_spawnv", wasm.read_bytes())
            expected = "20\n21\n22\n"
            for name, cmd in available_hosts():
                with self.subTest(host=name):
                    r = run_host([*cmd, "--threads", "4", str(wasm)])
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, expected)
            if shutil.which("node"):
                for shim in (False, True):
                    with self.subTest(web_workers=shim):
                        r = run_web_host(wasm, threads=4, use_worker_shim=shim)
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

    def test_large_queue_packet_with_many_regions(self):
        # With 60 live regions in a 16 MiB (256-page) Wasm32 module, an equal
        # share leaves ~262 KiB for the activation/scratch stack; the threaded
        # 1/16 scratch share (1 MiB) lets a 250 KiB fixed-array qput (frame +
        # packet staging ~750 KiB) succeed cleanly.
        decl = "\n".join(f"    var r{i}: i64[>..] = []; r{i}.push({i});" for i in range(60))
        acc = " + ".join(f"r{i}[0]" for i in range(60))
        program = f"""
struct BigPacket {{
    data: u8[250000],
}}

thread_fn send_big() {{
    var pkt = default<BigPacket>();
    pkt.data[0] = 5;
    pkt.data[249999] = 9;
    qput(pkt);
}}

fn main() {{
{decl}
    let h = thread_spawn(send_big);
    let got = qget<BigPacket>();
    thread_wait(h);
    print(got.data[0] + got.data[249999], " ", {acc});
}}
"""
        hosts = available_hosts()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "many_regions.goose"
            src.write_text(program, encoding="utf-8")
            wasm = tmp_dir / "many_regions.wasm"
            compile_wasm(src, wasm, ["-O2", "--wasm-max-pages", "256"])
            for host_name, cmd in hosts:
                with self.subTest(host=host_name):
                    r = run_host([*cmd, "--threads", "2", str(wasm)])
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, "14 1770\n")

    @unittest.skipUnless((ROOT / "host/rust/target/release/goose-wasmtime").is_file(), "needs goose-wasmtime")
    def test_worker_region_profile_merges_worker_peaks(self):
        # A worker-only region grows to 2 MiB while 20 other regions stay tiny.
        # Profiling with GOOSE_REGION_PROFILE must merge the worker's high-water
        # mark so the profiled 96-page (6 MiB) Wasm32 build succeeds cleanly.
        decl = "\n".join(f"    var r{i}: i64[>..] = []; r{i}.push({i});" for i in range(20))
        acc = " + ".join(f"r{i}[0]" for i in range(20))
        program = f"""
thread_fn heavy(count: i64) {{
    var big: i64[>..] = [];
    var i: i64 = 0;
    while i < count {{
        big.push(i);
        i += 1;
    }}
    qput(big[0] + big[big.len - 1]);
}}

fn main() {{
{decl}
    let h = thread_spawn(heavy, 250000);
    let res = qget<i64>();
    thread_wait(h);
    print(res, " ", {acc});
}}
"""
        rust_host = ROOT / "host/rust/target/release/goose-wasmtime"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "worker_prof.goose"
            src.write_text(program, encoding="utf-8")
            stats_wasm = tmp_dir / "stats.wasm"
            profile = tmp_dir / "regions.prof"
            compile_wasm(src, stats_wasm, ["-O2", "--wasm-max-pages", "1024", "--wasm-region-stats"])
            env = dict(os.environ, GOOSE_REGION_PROFILE=str(profile))
            measured = subprocess.run([str(rust_host), str(stats_wasm)], cwd=ROOT, stdin=subprocess.DEVNULL,
                                      capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(measured.returncode, 0, measured.stderr)
            self.assertEqual(measured.stdout, "249999 190\n")
            peaks = [int(line.split()[1]) for line in profile.read_text().splitlines() if line.strip()]
            self.assertGreaterEqual(max(peaks), 2_000_000)

            small_wasm = tmp_dir / "small.wasm"
            compile_wasm(src, small_wasm, ["-O2", "--wasm-max-pages", "96", "--wasm-region-profile", str(profile)])
            ran = run_host([str(rust_host), str(small_wasm)])
            self.assertEqual(ran.returncode, 0, ran.stderr)
            self.assertEqual(ran.stdout, "249999 190\n")

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_js_queue_transport_modes_and_spill_fifo(self):
        # Exercises main-thread timed qget with no workers yet, qlimit bounds,
        # multi-chunk (>2 KiB) payloads, worker timed qget, qpoll, and strict
        # FIFO order across SAB fast path, non-SAB transferable fallback, and
        # tiny-SAB spill-to-RPC mid-flight.
        program = """
struct Chunk {
    seq: i64,
    data: u8[>..],
}
struct Ack {
    seq: i64,
    checksum: i64,
}
struct Unsent { x: i64 }

thread_fn consumer(total: i64) {
    let _, missed_to = qget<Unsent>(12);
    if missed_to {
        qput(Ack { seq: -999, checksum: -1 });
        return;
    }
    var i: i64 = 0;
    while i < total {
        let c = qget<Chunk>();
        var sum: i64 = 0;
        for b in c.data { sum += b as i64; }
        qput(Ack { seq: c.seq, checksum: sum });
        i += 1;
    }
}

fn main() {
    // Main-thread timed qget before any worker exists (Atomics.waitAsync keepalive).
    let _, pre_ok = qget<Unsent>(12);

    // Bounded queue enforcement before spilling.
    qlimit<i64>(2);
    let p1 = qput(10);
    let p2 = qput(20);
    let p3 = qput(30);
    let g1 = qget<i64>();
    let g2 = qget<i64>();
    let _, pempty = qpoll<i64>();

    let h = thread_spawn(consumer, 12);

    // Send 12 FIFO messages including multi-chunk (>2048 B) payloads so tiny SAB
    // pools spill mid-flight while preserving strict FIFO order.
    var i: i64 = 0;
    while i < 12 {
        var bytes: u8[>..] = [];
        let sz: i64 = if i == 3 || i == 9 { 5000 } else { (i + 1) * 16 };
        var j: i64 = 0;
        while j < sz {
            bytes.push(((i + j) & 255) as u8);
            j += 1;
        }
        qput(Chunk { seq: i, data: copy(bytes) });
        i += 1;
    }

    var fifo_ok = true;
    var grand: i64 = 0;
    var k: i64 = 0;
    while k < 12 {
        let a = qget<Ack>();
        if a.seq != k { fifo_ok = false; }
        grand += a.checksum;
        k += 1;
    }
    thread_wait(h);
    print(pre_ok, " ", p1, " ", p2, " ", p3, " ", g1 + g2, " ", pempty, " ", fifo_ok, " ", grand);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            src = tmp_dir / "transport_modes.goose"
            src.write_text(program, encoding="utf-8")
            wasm = tmp_dir / "transport_modes.wasm"
            compile_wasm(src, wasm, ["-O2"])

            # Reference output from SAB default first, cross-checked across all modes.
            node_cases = [
                ("node-sab", {"GOOSE_SHARED_QUEUE": "1"}),
                ("node-xfer", {"GOOSE_SHARED_QUEUE": "0"}),
                ("node-spill-2", {"GOOSE_SHARED_QUEUE": "1", "GOOSE_SHARED_QUEUE_SLOTS": "2"}),
            ]
            expected: str | None = None
            for label, extra_env in node_cases:
                with self.subTest(mode=label):
                    r = run_host(["node", str(RUN_WASM_JS), "--threads", "2", str(wasm)], env=extra_env)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertTrue(r.stdout.startswith("false true true false 30 false true "), r.stdout)
                    if expected is None:
                        expected = r.stdout
                    else:
                        self.assertEqual(r.stdout, expected)

            web_cases = [
                ("web-worker-sab", True, True, None),
                ("web-worker-xfer", True, False, None),
                ("web-worker-spill-2", True, True, 2),
                ("web-local", False, None, None),
            ]
            for label, shim, sq, slots in web_cases:
                with self.subTest(mode=label):
                    r = run_web_host(wasm, threads=2, use_worker_shim=shim, shared_queue=sq, shared_queue_slots=slots)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual(r.stdout, expected)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_js_fatal_exit_and_abort_wake_blocked_worker(self):
        exit_prog = """
struct Ready { ok: i64 }
struct Never { ok: i64 }

thread_fn sleeper() {
    qput(Ready { ok: 1 });
    let _ = qget<Never>();
}

fn main() {
    let _ = thread_spawn(sleeper);
    let _ = qget<Ready>();
    exit(7);
}
"""
        abort_prog = """
struct Ready { ok: i64 }
struct Never { ok: i64 }

thread_fn sleeper() {
    qput(Ready { ok: 1 });
    let _ = qget<Never>();
}

thread_fn crasher() {
    let _ = qget<Ready>();
    abort("boom-fatal");
}

fn main() {
    let h1 = thread_spawn(sleeper);
    let h2 = thread_spawn(crasher);
    thread_wait(h1);
    thread_wait(h2);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            exit_src = tmp_dir / "fatal_exit.goose"
            exit_src.write_text(exit_prog, encoding="utf-8")
            exit_wasm = tmp_dir / "fatal_exit.wasm"
            compile_wasm(exit_src, exit_wasm, ["-O2"])

            abort_src = tmp_dir / "fatal_abort.goose"
            abort_src.write_text(abort_prog, encoding="utf-8")
            abort_wasm = tmp_dir / "fatal_abort.wasm"
            compile_wasm(abort_src, abort_wasm, ["-O2"])

            for label, extra_env, web_sq in (
                ("sab", {"GOOSE_SHARED_QUEUE": "1"}, True),
                ("xfer", {"GOOSE_SHARED_QUEUE": "0"}, False),
            ):
                with self.subTest(kind="exit", host="node", mode=label):
                    r = run_host(["node", str(RUN_WASM_JS), "--threads", "2", str(exit_wasm)], env=extra_env, timeout=10)
                    self.assertEqual(r.returncode, 7, r.stderr)
                with self.subTest(kind="exit", host="web", mode=label):
                    r = run_web_host(exit_wasm, threads=2, use_worker_shim=True, shared_queue=web_sq)
                    self.assertEqual(r.returncode, 7, r.stderr)
                with self.subTest(kind="abort", host="node", mode=label):
                    r = run_host(["node", str(RUN_WASM_JS), "--threads", "2", str(abort_wasm)], env=extra_env, timeout=10)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("boom-fatal", r.stderr)
                with self.subTest(kind="abort", host="web", mode=label):
                    r = run_web_host(abort_wasm, threads=2, use_worker_shim=True, shared_queue=web_sq)
                    self.assertNotEqual(r.returncode, 0)
                    self.assertIn("boom-fatal", r.stderr)

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_js_transferables_and_non_coi_fallback_contract(self):
        script = r"""
import assert from "node:assert/strict";
import {
  GooseThreadCoordinator,
  canUseSharedQueues,
  ensureOwnedBytes,
  isTransferableBytes,
  transferListFor,
} from "./host/web/threads.js";

// 1. Pooled Node Buffers must copy rather than transfer the 8 KiB slab pool.
const pooled = Buffer.from("hello");
assert.equal(isTransferableBytes(pooled), false);
const ownedFromPooled = ensureOwnedBytes(pooled);
assert.equal(isTransferableBytes(ownedFromPooled), true);
assert.equal(transferListFor(ownedFromPooled).length, 1);
assert.notEqual(ownedFromPooled.buffer, pooled.buffer);

// 2. Standalone Uint8Array is transferred zero-copy without reallocation.
const standalone = new Uint8Array([1, 2, 3, 4]);
assert.equal(ensureOwnedBytes(standalone), standalone);
assert.deepEqual(transferListFor(standalone), [standalone.buffer]);

// 3. SharedArrayBuffer views are never placed in transfer lists.
const sabView = new Uint8Array(new SharedArrayBuffer(16));
assert.equal(isTransferableBytes(sabView), false);
assert.deepEqual(transferListFor(sabView), []);

// 4. Replies from GooseThreadCoordinator pass ArrayBuffer transfers on fallback path.
const replyTransfers = [];
const fakeWorker = {
  currentRunId: null,
  currentContained: false,
  run() {},
  reply(msg, transfers) { replyTransfers.push({ msg, transfers }); },
  terminate() {},
};
const coord = new GooseThreadCoordinator({
  threads: 2,
  sharedQueue: false,
  createWorker: () => fakeWorker,
});
assert.equal(coord.sab, null);
const pkt = new Uint8Array([9, 8, 7, 6]);
assert.equal(coord.qput(1, pkt), true);
await coord._handleRpc(fakeWorker, { type: "rpc", reqId: 1, op: "qget", qkey: 1, hasTimeout: false, timeoutMs: 0 });
assert.equal(replyTransfers.length, 1);
assert.equal(replyTransfers[0].msg.ok, true);
assert.equal(replyTransfers[0].transfers.length, 1);
assert.equal(replyTransfers[0].transfers[0], pkt.buffer);

const pkt2 = new Uint8Array([4, 5, 6]);
assert.equal(coord.qput(1, pkt2), true);
await coord._handleRpc(fakeWorker, { type: "rpc", reqId: 2, op: "qpoll", qkey: 1 });
assert.equal(replyTransfers.length, 2);
assert.equal(replyTransfers[1].transfers.length, 1);
assert.equal(replyTransfers[1].transfers[0], pkt2.buffer);
coord.dispose();

// 5. Non-COOP/COEP browser environment (crossOriginIsolated === false) falls back cleanly.
const prevCoi = Object.getOwnPropertyDescriptor(globalThis, "crossOriginIsolated");
Object.defineProperty(globalThis, "crossOriginIsolated", { value: false, configurable: true, writable: true });
try {
  assert.equal(canUseSharedQueues(), false);
  const nonCoiCoord = new GooseThreadCoordinator({
    threads: 2,
    createWorker: () => fakeWorker,
  });
  assert.equal(nonCoiCoord.sab, null);
  assert.equal(nonCoiCoord.sabBuffer, null);
  nonCoiCoord.dispose();
} finally {
  if (prevCoi) Object.defineProperty(globalThis, "crossOriginIsolated", prevCoi);
  else delete globalThis.crossOriginIsolated;
}
console.log("ok");
"""
        r = run_host(["node", "--input-type=module", "-e", script])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "ok")


if __name__ == "__main__":
    unittest.main()
