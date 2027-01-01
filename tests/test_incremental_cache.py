#!/usr/bin/env python3
"""Tests for goosew --cache-dir content-addressed incremental build caching."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import time
import threading
import unittest

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
STDLIB = ROOT / "stdlib"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class IncrementalCache(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="goosew_cache_test_")
        self.addCleanup(self._tmp.cleanup)
        self.work = Path(self._tmp.name)
        self.cache = self.work / "cache"
        (self.work / "main.goose").write_text(
            "import helper;\n"
            "fn main() { print(helper::val()); }\n"
        )
        (self.work / "helper.goose").write_text(
            "namespace helper;\n"
            "fn val() -> i64 { return 42; }\n"
        )

    def run_goose(self, *args, cwd=None):
        cmd = [str(COMPILER), "--stdlib", str(STDLIB), *args]
        return subprocess.run(
            cmd,
            cwd=str(cwd or self.work),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
        )

    def test_watch_recovers_and_reuses_unchanged_modules(self):
        entry = self.work / "main.goose"
        helper = self.work / "helper.goose"
        aliases = self.work / "aliases.goose"
        aliases.write_text("namespace aliases; type Num = i64;")
        functions = "import aliases; namespace helper;\n" + "\n".join(
            f"fn leaf{i}(n: i64) -> i64 {{ return n + {i}; }}" for i in range(96))
        helper.write_text(functions + "\nfn val(n: aliases::Num) -> aliases::Num { return -n; }")
        entry.write_text("import helper; fn main() { print(helper::val(2), helper::leaf1(2)); }")
        stats = self.work / "stats.json"
        output = self.work / "watch.wasm"
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "4", "-O0"]

        def publish(path, text):
            # A poll between truncate and write would observe an extra edit.
            temporary = path.with_name(path.name + ".tmp")
            temporary.write_text(text)
            temporary.replace(path)

        with subprocess.Popen([*command, "--watch", "-o", output, "--wasm-stats", stats],
                              cwd=self.work, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as watcher:
            messages = queue.Queue()

            def read_stderr():
                for line in watcher.stderr:
                    messages.put(line)
                messages.put(None)

            reader = threading.Thread(target=read_stderr, daemon=True)
            reader.start()
            try:
                for edit in (None, "change", "signature", "delete", "restore"):
                    if edit == "change":
                        publish(entry, entry.read_text() + "\n")
                    elif edit == "signature":
                        publish(aliases, "namespace aliases; type Num = f64;")
                    elif edit == "delete":
                        helper.unlink()
                    elif edit == "restore":
                        publish(helper, functions + "\nfn val(n: i64) -> i64 { return n + 77; }")
                    diagnostics = bytearray()
                    while True:
                        line = messages.get(timeout=30)
                        self.assertIsNotNone(line, diagnostics.decode())
                        if line == b"goosew: watching for changes\n":
                            break
                        diagnostics.extend(line)
                    plain = self.work / "plain.wasm"
                    one = subprocess.run([*command, "-o", plain], cwd=self.work, capture_output=True)
                    self.assertEqual(bytes(diagnostics), one.stderr)
                    self.assertEqual(one.returncode == 0, edit != "delete")
                    if one.returncode == 0:
                        self.assertEqual(output.read_bytes(), plain.read_bytes())
                        if edit:
                            data = json.loads(stats.read_bytes())
                            self.assertGreater(data["reused_parse_modules"], 0)
                            if edit in ("change", "signature"):
                                self.assertGreater(data["reused_typed_bodies"], 0)
            finally:
                watcher.terminate()
                watcher.wait(timeout=10)
                reader.join(timeout=5)
                watcher.stderr.close()

    def test_watch_o2_unsafe_ref_cast_matches_clean_across_edits(self):
        entry = self.work / "main.goose"
        base_src = (
            "struct Wide { prefix: i64, tail: i64 }\n"
            "fn eq(a: const u8[:], b: const u8[:]) -> bool { a == b }\n"
            "fn main() {\n"
            "    var small: u8[>..] = [1, 2];\n"
            "    let cast: const Wide& = (&small) as! const Wide&;\n"
            '    print(eq("hello", "world"));\n'
            "}\n"
        )
        edited_str = base_src.replace('"world"', '"hello"')
        removed_cast = (
            "struct Wide { prefix: i64, tail: i64 }\n"
            "fn eq(a: const u8[:], b: const u8[:]) -> bool { a == b }\n"
            "fn main() {\n"
            "    var small: u8[>..] = [1, 2];\n"
            '    print(eq("hello", "world"), small.len);\n'
            "}\n"
        )
        entry.write_text(base_src)
        output = self.work / "watch.wasm"
        command = [COMPILER, entry, "--stdlib", STDLIB, "--no-daemon", "--jobs", "1", "-O2", "--portable"]
        with subprocess.Popen([*command, "--watch", "-o", output],
                              cwd=self.work, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as watcher:
            messages = queue.Queue()

            def read_stderr():
                for line in watcher.stderr:
                    messages.put(line)
                messages.put(None)

            reader = threading.Thread(target=read_stderr, daemon=True)
            reader.start()
            try:
                for step, src in (("initial", None), ("edit_str", edited_str), ("remove_cast", removed_cast), ("revert", base_src)):
                    if src is not None:
                        entry.write_text(src)
                    while True:
                        line = messages.get(timeout=30)
                        self.assertIsNotNone(line, f"watcher exited on {step}")
                        if line == b"goosew: watching for changes\n":
                            break
                    plain = self.work / f"plain_{step}.wasm"
                    one = subprocess.run([*command, "-o", plain], cwd=self.work, stdin=subprocess.DEVNULL, capture_output=True)
                    self.assertEqual(one.returncode, 0, one.stderr.decode())
                    self.assertEqual(output.read_bytes(), plain.read_bytes(), f"watch/clean mismatch at step {step}")
            finally:
                watcher.terminate()
                watcher.wait(timeout=10)
                reader.join(timeout=5)
                watcher.stderr.close()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux filesystem notifications")
    def test_native_watch_subscribes_to_import(self):
        # An optimized compiler once inlined the portable polling fallback.
        # Check the actual subscription without making a wall-clock speed assertion.
        with COMPILER.open("rb") as binary:
            if binary.read(4) != b"\x7fELF":
                self.skipTest("requires a native Linux compiler")
        sub = self.work / "sub"
        sub.mkdir(exist_ok=True)
        source = sub / "helper.goose"
        source.write_text("namespace helper;\nfn val() -> i64 { return 42; }\n")
        (self.work / "main.goose").write_text(
            "import sub.helper;\n"
            "fn main() { print(helper::val()); }\n"
        )
        libc = ctypes.CDLL(None)
        probe = libc.inotify_init1(os.O_CLOEXEC)
        if probe < 0:
            self.skipTest("inotify is unavailable")
        try:
            if libc.inotify_add_watch(probe, os.fsencode(source), 0x8) < 0:  # IN_CLOSE_WRITE
                self.skipTest("inotify watches are unavailable on this filesystem")
        finally:
            os.close(probe)
        command = [COMPILER, "main.goose", "--stdlib", STDLIB, "--watch", "-o", "out.wasm"]
        with subprocess.Popen(command, cwd=self.work, stderr=subprocess.DEVNULL) as watcher:
            try:
                expected_file = f"ino:{source.stat().st_ino:x}"
                expected_dir = f"ino:{sub.stat().st_ino:x}"
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    self.assertIsNone(watcher.poll(), "watch process exited")
                    for f in Path(f"/proc/{watcher.pid}/fdinfo").glob("*"):
                        try:
                            lines = f.read_text().splitlines()
                        except FileNotFoundError:
                            continue
                        if any(
                            line.startswith("inotify wd:")
                            and (expected_file in line.split() or expected_dir in line.split())
                            for line in lines
                        ):
                            return
                    time.sleep(.02)
                self.fail("watch did not subscribe to the imported source")
            finally:
                watcher.terminate()
                watcher.wait(timeout=10)

    def test_wasm_hit_bit_identical_and_preserves_mtime(self):
        # Include several complete SHA-256 blocks plus a partial final block.
        (self.work / "main.goose").write_text('fn main() { print("' + "abcd" * 2049 + '"); }')
        out_plain = self.work / "plain.wasm"
        out_cached = self.work / "cached.wasm"
        stats_miss = self.work / "miss.json"
        stats_hit = self.work / "hit.json"

        r0 = self.run_goose("main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(r0.returncode, 0, r0.stderr)

        r1 = self.run_goose(
            "main.goose", "-O0", "-o", str(out_cached),
            "--cache-dir", str(self.cache),
            "--wasm-stats", str(stats_miss),
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())
        st1 = json.loads(stats_miss.read_text())
        self.assertTrue(st1.get("cache_complete"))
        self.assertFalse(st1.get("cache_hit"))

        # Verify manifest & blob SHA-256 match Python hashlib.sha256.
        expected_blob_hex = hashlib.sha256(out_cached.read_bytes()).hexdigest()
        blob_file = self.cache / f"b_{expected_blob_hex}.bin"
        self.assertTrue(blob_file.is_file(), f"missing blob {blob_file}")
        self.assertEqual(blob_file.read_bytes(), out_cached.read_bytes())

        # Backdate output mtime to verify unchanged hit does not touch it.
        old_time = time.time() - 60.0
        os.utime(out_cached, (old_time, old_time))
        mtime_before = out_cached.stat().st_mtime_ns

        r2 = self.run_goose(
            "main.goose", "-O0", "-o", str(out_cached),
            f"--cache-dir={self.cache}",
            "--wasm-stats", str(stats_hit),
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        st2 = json.loads(stats_hit.read_text())
        self.assertTrue(st2.get("cache_complete"))
        self.assertTrue(st2.get("cache_hit"))
        self.assertEqual(out_cached.stat().st_mtime_ns, mtime_before)
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())

        # Different output path still hits cache and writes bit-identical artifact.
        out_other = self.work / "other.wasm"
        r3 = self.run_goose(
            "main.goose", "-O0", "-o", str(out_other),
            "--cache-dir", str(self.cache),
            "--wasm-stats", str(stats_hit),
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertTrue(json.loads(stats_hit.read_text()).get("cache_hit"))
        self.assertEqual(out_other.read_bytes(), out_plain.read_bytes())

    def test_same_size_same_mtime_edit_invalidates(self):
        out = self.work / "app.wasm"
        stats = self.work / "st.json"
        r1 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        first_bytes = out.read_bytes()

        # Edit helper.goose keeping exact byte length AND restoring exact mtime!
        helper = self.work / "helper.goose"
        st_orig = helper.stat()
        old_text = helper.read_text()
        new_text = old_text.replace("42", "99")
        self.assertEqual(len(old_text), len(new_text))
        helper.write_text(new_text)
        os.utime(helper, ns=(st_orig.st_atime_ns, st_orig.st_mtime_ns))

        r2 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
        self.assertNotEqual(out.read_bytes(), first_bytes)

    def test_shadowing_module_invalidates_negative_probe(self):
        # Program imports stdlib `base64` (absent locally at first), tested under --jobs 1 and --jobs 8.
        (self.work / "shadow_main.goose").write_text(
            "import base64;\n"
            "import helper;\n"
            "fn main() { var out: u8[>..] = []; base64::encode(out, \"hi\"); print(out.len + helper::val()); }\n"
        )
        out = self.work / "shadow.wasm"
        stats = self.work / "st.json"
        for jobs in ("1", "8"):
            cache_dir = self.work / f"cache_j{jobs}"
            shadow_file = self.work / "base64.goose"
            if shadow_file.exists():
                shadow_file.unlink()
            r1 = self.run_goose(
                "shadow_main.goose", "-O0", "--jobs", jobs,
                "-o", str(out), "--cache-dir", str(cache_dir), "--wasm-stats", str(stats),
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
            before = out.read_bytes()

            # Unchanged rebuild hits.
            r2 = self.run_goose(
                "shadow_main.goose", "-O0", "--jobs", jobs,
                "-o", str(out), "--cache-dir", str(cache_dir), "--wasm-stats", str(stats),
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertTrue(json.loads(stats.read_text()).get("cache_hit"))

            # Adding a local base64.goose shadows stdlib/base64.goose and must invalidate!
            shadow_file.write_text("namespace base64;\nfn encode(out: u8[>..]&, src: const u8[:]) { out.append(\"SHADOW!\"); }\n")
            r3 = self.run_goose(
                "shadow_main.goose", "-O0", "--jobs", jobs,
                "-o", str(out), "--cache-dir", str(cache_dir), "--wasm-stats", str(stats),
            )
            self.assertEqual(r3.returncode, 0, r3.stderr)
            self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
            self.assertNotEqual(out.read_bytes(), before)
            shadow_file.unlink()

    def test_embed_file_and_flag_changes_invalidate(self):
        (self.work / "data.txt").write_text("hello-1")
        (self.work / "emb.goose").write_text(
            'let msg = embed_file("data.txt");\n'
            "fn main() { print(msg.len); }\n"
        )
        out = self.work / "emb.wasm"
        stats = self.work / "st.json"
        r1 = self.run_goose("emb.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        b1 = out.read_bytes()

        # Different optimization flag must miss and produce its own entry.
        r_o2 = self.run_goose("emb.goose", "-O2", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r_o2.returncode, 0, r_o2.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))

        # Editing embedded file (same size!) must invalidate -O0 entry.
        (self.work / "data.txt").write_text("hello-2")
        r2 = self.run_goose("emb.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
        self.assertNotEqual(out.read_bytes(), b1)

    def test_cached_check_never_dispatches_tools(self):
        compiler = shutil.copy2(COMPILER, self.work / COMPILER.name)
        (self.work / "run_wasm.mjs").write_text(
            'import {appendFileSync} from "node:fs"; appendFileSync("invoked", "run");')
        fake = self.work / "wtime-aot"
        fake.write_text("#!/bin/sh\necho aot >> invoked\nexit 1\n")
        fake.chmod(0o755)
        stats = self.work / "stats.json"
        output = self.work / "old.wasm"
        output.write_bytes(b"untouched")
        for target in ("wasm-direct", "aot-x64", "aot-aarch64", "native"):
            cmd = [compiler, "main.goose", "--stdlib", STDLIB, "--no-daemon", "--target", target,
                   "--cache-dir", self.cache / target, "--wasm-stats", stats, "-o", output,
                   "--run", "--runner", "node"]
            for warm in (False, True):
                result = subprocess.run([*cmd, "--check"], cwd=self.work, capture_output=True,
                                        env=dict(os.environ, WTIME_AOT_BIN=str(fake)))
                self.assertEqual((result.returncode, result.stdout), (0, b""), result.stderr)
                data = json.loads(stats.read_bytes())
                self.assertEqual(data["cache_hit"], warm)
                self.assertEqual(data["backend"], "native" if target == "native" else "direct")
                self.assertEqual(data["module_bytes"], 0)
                self.assertEqual(output.read_bytes(), b"untouched")
                self.assertFalse((self.work / "invoked").exists())
        for warm in (False, True):
            run = subprocess.run([compiler, "main.goose", "--stdlib", STDLIB, "--no-daemon", "--run",
                                  "--runner", "node", "--cache-dir", self.cache, "--wasm-stats", stats],
                                 cwd=self.work, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(stats.read_bytes())["cache_hit"], warm)
        self.assertEqual((self.work / "invoked").read_text(), "runrun")

    def test_check_dependency_outputs(self):
        entry = self.work / "main.goose"
        dep = self.work / "helper.goose"
        original = dep.read_bytes()
        for path in (dep, "stats.json", "absent/deps.json"):
            result = self.run_goose(entry, "--no-daemon", "--check", "--wasm-stats", "stats.json",
                                    "--wasm-deps", path)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("dependency manifest", result.stderr)
            self.assertEqual(dep.read_bytes(), original)

    def test_watch_check_publishes_current_sources(self):
        entry = self.work / "main.goose"
        helper = self.work / "helper.goose"
        command = [COMPILER, entry, "--no-daemon", "--stdlib", STDLIB, "--check", "--run",
                   "--error-format=json", "--color=never"]

        def update(path, text):
            def save():
                temp = path.with_suffix(".tmp")
                temp.write_text(text)
                temp.replace(path)
            return save

        def verify(one, data):
            self.assertEqual(one.returncode, 0, one.stderr)
            fresh = self.run_goose(entry, "--no-daemon", "--wasm-deps", "full.json")
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            self.assertEqual((self.work / "full.json").read_bytes(), (self.work / "watch.json").read_bytes())

        original = entry.read_text()
        changed = original.replace("val()", "val() + 1")
        warned = "deprecated fn old() {}\nfn main() { old(); }\n"
        self._run_watch_sequence(entry, command, [
            ("cold", None, verify),
            ("edit", update(entry, changed), verify),
            ("revert", update(entry, original), verify),
            ("import", update(helper, helper.read_text().replace("42", "99")), verify),
            ("warning", update(entry, warned), verify),
            ("newline", update(entry, "\n" + warned), verify),
        ], check_deps=True)

    def test_check_mode_and_native_c_and_failure_preservation(self):
        stats = self.work / "st.json"
        # --check caches pass result.
        rc1 = self.run_goose("main.goose", "--check", "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rc1.returncode, 0, rc1.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
        rc2 = self.run_goose("main.goose", "--check", "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rc2.returncode, 0, rc2.stderr)
        self.assertTrue(json.loads(stats.read_text()).get("cache_hit"))

        # Native C emission caches bit-identically.
        out_c = self.work / "app.c"
        rn1 = self.run_goose("main.goose", "--target", "c", "-O0", "-o", str(out_c), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rn1.returncode, 0, rn1.stderr)
        c_bytes = out_c.read_bytes()
        out_c.unlink()
        rn2 = self.run_goose("main.goose", "--target", "c", "-O0", "-o", str(out_c), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rn2.returncode, 0, rn2.stderr)
        self.assertTrue(json.loads(stats.read_text()).get("cache_hit"))
        self.assertEqual(out_c.read_bytes(), c_bytes)

        # Broken edit must fail without overwriting previous valid output or poisoning cache.
        (self.work / "helper.goose").write_text("namespace helper;\nfn val() -> i64 { return \"bad\"; }\n")
        rf = self.run_goose("main.goose", "--target", "c", "-O0", "-o", str(out_c), "--cache-dir", str(self.cache))
        self.assertNotEqual(rf.returncode, 0)
        self.assertEqual(out_c.read_bytes(), c_bytes)

    def test_corrupt_blob_or_manifest_recovers_cleanly(self):
        out = self.work / "rec.wasm"
        stats = self.work / "st.json"
        r1 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        good = out.read_bytes()

        # Corrupt the cached blob -> must miss, recompile, and repair cleanly.
        blobs = list(self.cache.glob("b_*.bin"))
        self.assertEqual(len(blobs), 1)
        blobs[0].write_bytes(b"corrupted!")
        out.unlink()
        r2 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
        self.assertEqual(out.read_bytes(), good)

        # Corrupt the manifest -> must miss, recompile, and repair cleanly.
        manifests = list(self.cache.glob("m_*.manifest"))
        self.assertEqual(len(manifests), 1)
        manifests[0].write_bytes(manifests[0].read_bytes()[:-10])
        r3 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertFalse(json.loads(stats.read_text()).get("cache_hit"))
        self.assertEqual(out.read_bytes(), good)

    def test_output_collision_rejected_on_hit(self):
        out = self.work / "ok.wasm"
        r1 = self.run_goose("main.goose", "-O0", "-o", str(out), "--cache-dir", str(self.cache))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        orig_helper = (self.work / "helper.goose").read_text()

        # On cache hit, refusing to overwrite a source file must still fire!
        for bad_out in ("helper.goose", "./helper.goose"):
            r2 = self.run_goose("main.goose", "-O0", "-o", bad_out, "--cache-dir", str(self.cache))
            self.assertEqual(r2.returncode, 1)
            self.assertIn("output would overwrite a source file", r2.stderr)
            self.assertEqual((self.work / "helper.goose").read_text(), orig_helper)

    def test_life_cert_comment_literal_scalar_and_inert_fn_edits(self):
        # Program with grow-shrink array, references, slices, an NF_FN_INERT helper,
        # and a non-inert mutator (bypasses pure fast path and exercises l_*.life).
        src = self.work / "life_main.goose"
        helper = self.work / "life_helper.goose"
        out = self.work / "life.wasm"
        out_plain = self.work / "life_plain.wasm"
        stats = self.work / "life_st.json"

        helper_v1 = (
            "namespace life_helper;\n"
            "fn score(s: const u8[:], k: i64) -> i64 {\n"
            "    var sum: i64 = k;\n"
            "    let n = s.len;\n"
            "    for i in 0..n { sum += s[i] as i64; }\n"
            "    return sum;\n"
            "}\n"
            "fn push_and_read(a: i64[>..<]&, tag: const u8[:]) -> i64 {\n"
            "    a.push(10);\n"
            "    a.push(20);\n"
            "    let r: i64& = a[0];\n"
            "    let first = r;\n"
            "    a.pop();\n"
            "    return first + score(tag, a.len);\n"
            "}\n"
        )
        main_v1 = (
            "import life_helper;\n"
            "fn main() {\n"
            "    var buf: i64[>..<] = [];\n"
            '    print(life_helper::push_and_read(buf, "ab"));\n'
            "}\n"
        )
        helper.write_text(helper_v1)
        src.write_text(main_v1)

        # Cold build writes exactly one .life certificate and matches uncached output.
        rp = self.run_goose("life_main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(rp.returncode, 0, rp.stderr)
        r1 = self.run_goose(
            "life_main.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        st1 = json.loads(stats.read_text())
        self.assertFalse(st1["cache_hit"])
        self.assertFalse(st1["life_cache_hit"])
        self.assertEqual(out.read_bytes(), out_plain.read_bytes())
        certs = list(self.cache.glob("l_*.life"))
        self.assertEqual(len(certs), 1)

        # Cross-mode --check and -O2 reuse the exact same .life cert!
        rc = self.run_goose(
            "life_main.goose", "--check",
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rc.returncode, 0, rc.stderr)
        stc = json.loads(stats.read_text())
        self.assertFalse(stc["cache_hit"])
        self.assertTrue(stc["life_cache_hit"])

        ro2 = self.run_goose(
            "life_main.goose", "-O2", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(ro2.returncode, 0, ro2.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(len(list(self.cache.glob("l_*.life"))), 1)

        # 1. EOF comment edit -> lifetime cache hit + bit-identical -O0 Wasm.
        helper.write_text(helper_v1 + "\n// trailing comment\n")
        r_cmt = self.run_goose(
            "life_main.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_cmt.returncode, 0, r_cmt.stderr)
        self.assertFalse(json.loads(stats.read_text())["cache_hit"])
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out.read_bytes(), out_plain.read_bytes())

        # 2. String literal + integer literal edit -> lifetime hit + fresh Wasm matching uncached.
        src.write_text(main_v1.replace('"ab"', '"xyz"'))
        helper.write_text(helper_v1.replace("10", "77"))
        rp2 = self.run_goose("life_main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(rp2.returncode, 0, rp2.stderr)
        r_lit = self.run_goose(
            "life_main.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_lit.returncode, 0, r_lit.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out.read_bytes(), out_plain.read_bytes())

        # 3. Adding scalar let/var + if { let ... } inside non-inert fn + rewriting NF_FN_INERT fn -> hit!
        helper_v3 = (
            "namespace life_helper;\n"
            "fn score(s: const u8[:], k: i64) -> i64 {\n"
            "    var acc: i64 = k * 3 + 7;\n"
            "    let n = s.len;\n"
            "    for i in 0..n { if s[i] > 0 { acc ^= (s[i] as i64) * 5; } }\n"
            "    return acc;\n"
            "}\n"
            "fn push_and_read(a: i64[>..<]&, tag: const u8[:]) -> i64 {\n"
            "    var dbg: i64 = 12 + 34;\n"
            "    if dbg > 10 { let extra = dbg * 2; dbg = extra - 1; }\n"
            "    a.push(77);\n"
            "    a.push(20);\n"
            "    let r: i64& = a[0];\n"
            "    let first = r;\n"
            "    a.pop();\n"
            "    return (first + dbg) + score(tag, a.len);\n"
            "}\n"
        )
        helper.write_text(helper_v3)
        rp3 = self.run_goose("life_main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(rp3.returncode, 0, rp3.stderr)
        r_sc = self.run_goose(
            "life_main.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_sc.returncode, 0, r_sc.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out.read_bytes(), out_plain.read_bytes())
        self.assertEqual(len(list(self.cache.glob("l_*.life"))), 1)

    def test_life_cert_soundness_rejects_all_lifetime_violations(self):
        src = self.work / "sound.goose"
        out = self.work / "sound.wasm"
        stats = self.work / "sound_st.json"

        # Seed cache with valid program using grow-shrink array, slice helper, and [r; 0] fill.
        good = (
            "struct Box { view: const u8[:] = \"\" }\n"
            "var GLOBAL_VIEW: const u8[:] = \"\";\n"
            "fn inspect(s: const u8[:]) -> i64 { return s.len; }\n"
            "fn check_fill(a: i64[>..<]&) -> i64 {\n"
            "    a.push(1);\n"
            "    let r: i64& = a[0];\n"
            "    let empty: i64&[0] = [r; 0];\n"
            "    let v = r;\n"
            "    a.pop();\n"
            "    return v + empty.len;\n"
            "}\n"
            "fn main() {\n"
            "    var xs: i64[>..<] = [];\n"
            "    var bs: u8[>..<] = [65, 66];\n"
            "    print(check_fill(xs) + inspect(bs[..]));\n"
            "}\n"
        )
        src.write_text(good)
        r0 = self.run_goose(
            "sound.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r0.returncode, 0, r0.stderr)
        self.assertEqual(len(list(self.cache.glob("l_*.life"))), 1)

        # Attack A: dereferencing `r` (`let bad = *r;`) AFTER `a.pop()` — NF_INERT read of ref!
        # Must MISS lifetime cache and REJECT!
        src.write_text(good.replace("    a.pop();\n", "    a.pop();\n    let bad = r;\n"))
        ra = self.run_goose("sound.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(ra.returncode, 0, "Attack A (deref after pop) must be rejected")

        # Attack B: editing an initially NF_FN_INERT helper `inspect` to escape its slice to a global!
        src.write_text(good.replace("fn inspect(s: const u8[:]) -> i64 { return s.len; }",
                                    "fn inspect(s: const u8[:]) -> i64 { GLOBAL_VIEW = s; return s.len; }"))
        rb = self.run_goose("sound.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rb.returncode, 0, "Attack B (inert fn edited to escape slice) must be rejected")

        # Attack C: changing zero-count N_FILL `[r; 0]` -> `[r; 1]` (stores grow-shrink element ref in array)!
        src.write_text(good.replace("let empty: i64&[0] = [r; 0];", "let empty: i64&[1] = [r; 1];"))
        rc = self.run_goose("sound.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rc.returncode, 0, "Attack C (zero-count fill changed to 1) must be rejected")

        # Attack D: passing `r` into a function after `a.pop()`!
        src.write_text(good.replace("    return v + empty.len;\n", "    return v + r + empty.len;\n"))
        rd = self.run_goose("sound.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rd.returncode, 0, "Attack D (use of r in return after pop) must be rejected")

        # Valid original still hits lifetime cache after all rejected builds!
        src.write_text(good)
        rok = self.run_goose(
            "sound.goose", "--check",
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rok.returncode, 0, rok.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])

    def test_life_cert_corrupt_recovers_cleanly_and_preserves_provenance(self):
        # Program with NRVO-eligible local + static global + owner-list provenance.
        src = self.work / "prov.goose"
        out_c1 = self.work / "prov1.c"
        out_c2 = self.work / "prov2.c"
        out_w1 = self.work / "prov1.wasm"
        out_w2 = self.work / "prov2.wasm"
        stats = self.work / "prov_st.json"

        code = (
            'let STATIC_TAG: const u8[:] = "ok";\n'
            "fn make_buf(n: i64) -> i64[>..] {\n"
            "    var out: i64[>..] = [];\n"
            "    for i in 0..n { out.push(i); }\n"
            "    return out;\n"
            "}\n"
            "fn pick(a: i64[>..]&, b: i64[>..]&, cond: bool) -> i64 {\n"
            "    var r: i64& = a[0];\n"
            "    if cond { r .= b[0]; }\n"
            "    return r;\n"
            "}\n"
            "fn main() {\n"
            "    var x = make_buf(3);\n"
            "    var y = make_buf(4);\n"
            "    print(pick(x, y, true) + STATIC_TAG.len);\n"
            "}\n"
        )
        src.write_text(code)
        r0 = self.run_goose("prov.goose", "--target", "c", "-O0", "-o", str(out_c1))
        self.assertEqual(r0.returncode, 0, r0.stderr)
        rw0 = self.run_goose("prov.goose", "-O0", "-o", str(out_w1))
        self.assertEqual(rw0.returncode, 0, rw0.stderr)

        # Populate 32-bit Wasm .life cert via --check, and 64-bit C .life cert via --check --target c.
        rc1 = self.run_goose("prov.goose", "--check", "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rc1.returncode, 0, rc1.stderr)
        rc_c = self.run_goose("prov.goose", "--check", "--target", "c", "--cache-dir", str(self.cache), "--wasm-stats", str(stats))
        self.assertEqual(rc_c.returncode, 0, rc_c.stderr)
        certs = sorted(self.cache.glob("l_*.life"))
        self.assertEqual(len(certs), 2)
        good_certs = {c: c.read_bytes() for c in certs}

        # Hit .life cert in native C and Wasm modes -> outputs must be bit-identical!
        r_c = self.run_goose(
            "prov.goose", "--target", "c", "-O0", "-o", str(out_c2),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_c.returncode, 0, r_c.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out_c2.read_bytes(), out_c1.read_bytes())

        r_w = self.run_goose(
            "prov.goose", "-O0", "-o", str(out_w2),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_w.returncode, 0, r_w.stderr)
        self.assertTrue(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out_w2.read_bytes(), out_w1.read_bytes())

        # Corrupt all .life certs -> must fall back cleanly, repair Wasm cert, and keep bit-identical output!
        for c, raw in good_certs.items():
            c.write_bytes(raw[:-8] + b"0000000\n")
        src.write_text(code + "\n// force manifest miss after cert corruption\n")
        r_rec = self.run_goose(
            "prov.goose", "-O0", "-o", str(out_w2),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r_rec.returncode, 0, r_rec.stderr)
        self.assertFalse(json.loads(stats.read_text())["life_cache_hit"])
        self.assertEqual(out_w2.read_bytes(), out_w1.read_bytes())
        repaired = [c for c, raw in good_certs.items() if c.read_bytes() == raw]
        self.assertEqual(len(repaired), 1)

    def test_life_cert_writes_and_hits_with_warnings(self):
        src = self.work / "warn_life.goose"
        out = self.work / "warn_life.wasm"
        stats = self.work / "warn_life_st.json"
        code = (
            "fn f(x: u8) -> bool {\n"
            "    let bad = x < 0;\n"
            "    return bad;\n"
            "}\n"
            "fn main() {\n"
            "    var xs: i64[>..<] = [1, 2];\n"
            "    let r: i64& = xs[0];\n"
            "    print(r, f(5));\n"
            "}\n"
        )
        src.write_text(code)
        r1 = self.run_goose(
            "warn_life.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertIn("warning:", r1.stderr)
        st1 = json.loads(stats.read_text())
        self.assertFalse(st1.get("cache_hit", False))
        self.assertFalse(st1["life_cache_hit"])
        self.assertTrue(st1["cache_complete"])
        for mode in (["--check"], ["-O0", "-o", str(out)]):
            for style in (["--color=always"], ["--error-format=json"], ["--color=never"]):
                args = ["warn_life.goose", *mode, *style]
                plain = self.run_goose(*args)
                cached = [*args, "--cache-dir", str(self.cache), "--wasm-stats", str(stats)]
                self.run_goose(*cached)
                hit = self.run_goose(*cached)
                self.assertEqual(hit.returncode, 0, hit.stderr)
                self.assertTrue(json.loads(stats.read_text())["cache_hit"])
                self.assertEqual(hit.stderr, plain.stderr)
        self.assertEqual(len(list(self.cache.glob("l_*.life"))), 1)

        # Second run (and edited-comment run) must still emit warning AND hit .life cert!
        src.write_text(code + "\n// edit\n")
        r2 = self.run_goose(
            "warn_life.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("warning:", r2.stderr)
        st2 = json.loads(stats.read_text())
        self.assertFalse(st2.get("cache_hit", False))
        self.assertTrue(st2["life_cache_hit"])

        # --check with warnings must also hit .life cert and emit the warning.
        rc = self.run_goose(
            "warn_life.goose", "--check",
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rc.returncode, 0, rc.stderr)
        self.assertIn("warning:", rc.stderr)
        stc = json.loads(stats.read_text())
        self.assertFalse(stc.get("cache_hit", False))
        self.assertTrue(stc["life_cache_hit"])

    def _write_isl_program(self, root_dir: Path, *, top_extra: str = "", helper_body: str = "",
                           closure_body: str = "", call_alias: bool = False, glob_escape: bool = False):
        # >260 distinct ref-bearing helpers so class-keyed islands (> LIFE_CONCRETE_FRAMES=256) engage.
        helpers = [
            "namespace isl_h;\n",
            "var G_HOLD: const u8[:] = \"init\";\n",
            "var G_BUF: i64[>..] = [1, 2];\n",
        ]
        for i in range(280):
            helpers.append(
                f"fn h_{i}(a: i64[>..<]&, b: const i64[>..<]&) -> i64 {{\n"
                f"    a.push({i});\n"
                f"    let r: i64& = a[0];\n"
                f"    let v = r + b[0];\n"
                f"    a.pop();\n"
                f"    return v;\n"
                f"}}\n"
            )
        if not helper_body:
            helper_body = (
                "fn pair_shrink(a: i64[>..<]&, b: i64[>..<]&) -> i64 {\n"
                "    let r: i64& = a[0];\n"
                "    b.pop();\n"
                "    return r;\n"
                "}\n"
            )
        helpers.append(helper_body)
        if not closure_body:
            closure_body = (
                "fn with_nested(a: i64[>..<]&) -> i64 {\n"
                "    a.push(7);\n"
                "    fn inner(x: i64) -> i64 { return a[0] + x; }\n"
                "    let res = inner(3);\n"
                "    a.pop();\n"
                "    return res;\n"
                "}\n"
            )
        helpers.append(closure_body)
        helpers.append(
            "fn read_glob(tag: const u8[:]) -> i64 {\n"
            "    return G_HOLD.len + G_BUF[0] + tag.len;\n"
            "}\n"
        )
        (root_dir / "isl_h.goose").write_text("".join(helpers))

        calls = []
        for i in range(280):
            calls.append(f"    acc += isl_h::h_{i}(a, b);\n")
        if call_alias:
            calls.append("    acc += isl_h::pair_shrink(a, a);\n")
        else:
            calls.append("    acc += isl_h::pair_shrink(a, b);\n")
        calls.append("    acc += isl_h::with_nested(a);\n")
        if glob_escape:
            calls.append("    var tmp_s: u8[>..<] = [65, 66];\n    isl_h::G_HOLD = tmp_s[..];\n")
        calls.append('    acc += isl_h::read_glob("ok");\n')
        main_src = (
            "import isl_h;\n"
            "fn run_top(a: i64[>..<]&, b: i64[>..<]&) -> i64 {\n"
            "    var acc: i64 = 0;\n"
            + top_extra
            + "".join(calls)
            + "    return acc;\n"
            "}\n"
            "fn main() {\n"
            "    var x: i64[>..<] = [1, 2, 3];\n"
            "    var y: i64[>..<] = [4, 5, 6];\n"
            "    print(run_top(x, y));\n"
            "}\n"
        )
        (root_dir / "isl_main.goose").write_text(main_src)

    def test_life_isl_partial_hit_bit_identical_and_corrupt_recovery(self):
        out_plain = self.work / "isl_plain.wasm"
        out_cached = self.work / "isl_cached.wasm"
        out_c_plain = self.work / "isl_plain.c"
        out_c_cached = self.work / "isl_cached.c"
        stats = self.work / "isl_st.json"

        self._write_isl_program(self.work)
        r0 = self.run_goose("isl_main.goose", "-O0", "--jobs", "4", "-o", str(out_plain))
        self.assertEqual(r0.returncode, 0, r0.stderr)

        # Cold build writes an is_*.isl per-island summary cache.
        r1 = self.run_goose(
            "isl_main.goose", "-O0", "--jobs", "4", "-o", str(out_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())
        st1 = json.loads(stats.read_text())
        self.assertFalse(st1["life_cache_hit"])
        isl_files = list(self.cache.glob("is_*.isl"))
        self.assertEqual(len(isl_files), 1, "cold build must write is_*.isl")

        # Real structural ref-bearing edit to run_top() -> misses .life, hits .isl, bit-exact!
        probe = (
            "    var __p: i64[>..<] = [10, 20];\n"
            "    let __r: i64& = __p[0];\n"
            "    acc += __r;\n"
            "    __p.pop();\n"
        )
        self._write_isl_program(self.work, top_extra=probe)
        rp = self.run_goose("isl_main.goose", "-O0", "--jobs", "1", "-o", str(out_plain))
        self.assertEqual(rp.returncode, 0, rp.stderr)
        r2 = self.run_goose(
            "isl_main.goose", "-O0", "--jobs", "4", "-o", str(out_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        st2 = json.loads(stats.read_text())
        self.assertFalse(st2["cache_hit"])
        self.assertFalse(st2["life_cache_hit"])
        self.assertGreater(st2.get("life_isl_hits", 0), 0, f"expected .isl hits: {st2}")
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())

        # Native C target with structural edit also populates and hits .isl bit-identically.
        rc0 = self.run_goose("isl_main.goose", "--target", "c", "-O0", "-o", str(out_c_plain))
        self.assertEqual(rc0.returncode, 0, rc0.stderr)
        rc1 = self.run_goose(
            "isl_main.goose", "--target", "c", "-O0", "-o", str(out_c_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rc1.returncode, 0, rc1.stderr)
        self.assertEqual(out_c_cached.read_bytes(), out_c_plain.read_bytes())
        probe2 = probe + "    var __q: i64[>..<] = [30]; acc += __q[0]; __q.pop();\n"
        self._write_isl_program(self.work, top_extra=probe2)
        rcp2 = self.run_goose("isl_main.goose", "--target", "c", "-O0", "-o", str(out_c_plain))
        self.assertEqual(rcp2.returncode, 0, rcp2.stderr)
        rc2 = self.run_goose(
            "isl_main.goose", "--target", "c", "-O0", "-o", str(out_c_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rc2.returncode, 0, rc2.stderr)
        stc2 = json.loads(stats.read_text())
        self.assertFalse(stc2["life_cache_hit"])
        self.assertGreater(stc2.get("life_isl_hits", 0), 0, f"expected C .isl hits: {stc2}")
        self.assertEqual(out_c_cached.read_bytes(), out_c_plain.read_bytes())

        # Corrupt all is_*.isl files -> must recover cleanly and produce bit-exact output!
        for p in self.cache.glob("is_*.isl"):
            raw = p.read_bytes()
            p.write_bytes(raw[:len(raw) // 2] + b"\xff\x00corrupt")
        probe3 = probe2 + "    var __z: i64[>..<] = [40]; acc += __z[0]; __z.pop();\n"
        self._write_isl_program(self.work, top_extra=probe3)
        rp3 = self.run_goose("isl_main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(rp3.returncode, 0, rp3.stderr)
        r3 = self.run_goose(
            "isl_main.goose", "-O0", "-o", str(out_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertEqual(json.loads(stats.read_text()).get("life_isl_hits", 0), 0)
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())

    def test_life_isl_soundness_rejects_hostile_edits(self):
        stats = self.work / "isl_sound_st.json"
        out = self.work / "isl_sound.wasm"
        self._write_isl_program(self.work)
        r0 = self.run_goose(
            "isl_main.goose", "-O0", "-o", str(out),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r0.returncode, 0, r0.stderr)
        self.assertEqual(len(list(self.cache.glob("is_*.isl"))), 1)

        # Attack 1: dangling ref after pop in edited caller while callees are cached in .isl.
        bad_top = (
            "    var __bad: i64[>..<] = [1, 2];\n"
            "    let __dr: i64& = __bad[0];\n"
            "    __bad.pop();\n"
            "    acc += __dr;\n"
        )
        self._write_isl_program(self.work, top_extra=bad_top)
        ra = self.run_goose("isl_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(ra.returncode, 0, "Attack 1 (dangling ref in caller) must be rejected")

        # Attack 2: aliasing assumption flip — pair_shrink(a, a) violates disjointness assumed in .isl!
        self._write_isl_program(self.work, call_alias=True)
        rb = self.run_goose("isl_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rb.returncode, 0, "Attack 2 (aliasing assumption flip) must be rejected")

        # Attack 3: nested capturing closure edited to dangle after pop!
        bad_nested = (
            "fn with_nested(a: i64[>..<]&) -> i64 {\n"
            "    a.push(7);\n"
            "    let r: i64& = a[0];\n"
            "    fn inner(x: i64) -> i64 { a.pop(); return x; }\n"
            "    let res = inner(3);\n"
            "    return res + r;\n"
            "}\n"
        )
        self._write_isl_program(self.work, closure_body=bad_nested)
        rc = self.run_goose("isl_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rc.returncode, 0, "Attack 3 (nested closure shrink invalidation) must be rejected")

        # Attack 4: local slice escaping to global variable!
        self._write_isl_program(self.work, glob_escape=True)
        rd = self.run_goose("isl_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(rd.returncode, 0, "Attack 4 (local slice escape into global) must be rejected")

        # Attack 5: cached helper edited to shrink before dereferencing its own ref!
        bad_helper = (
            "fn pair_shrink(a: i64[>..<]&, b: i64[>..<]&) -> i64 {\n"
            "    let r: i64& = a[0];\n"
            "    a.pop();\n"
            "    return r + b[0];\n"
            "}\n"
        )
        self._write_isl_program(self.work, helper_body=bad_helper)
        re_ = self.run_goose("isl_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(re_.returncode, 0, "Attack 5 (edited cached callee dangling ref) must be rejected")

        # Valid structural edit after hostile attacks still succeeds cleanly and hits .isl!
        good_edit = "    var __ok: i64[>..<] = [9]; acc += __ok[0]; __ok.pop();\n"
        self._write_isl_program(self.work, top_extra=good_edit)
        rok = self.run_goose(
            "isl_main.goose", "--check",
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rok.returncode, 0, rok.stderr)
        self.assertGreater(json.loads(stats.read_text()).get("life_isl_hits", 0), 0)

    def test_life_isl_deferred_global_shrink_soundness_and_delta_chunks(self):
        # 1. Prime .isl with an unchanged helper that shrinks a global array safely.
        # 2. Structural edit in main() must hydrate the helper (including its deferred
        #    global-shrink obligation), write a small .isld delta chunk, and match uncached Wasm.
        # 3. Hostile edit in main() that stores a ref to the global array in another global
        #    must reject with the exact same diagnostic as an uncached compile!
        src = self.work / "gshr_main.goose"
        out_plain = self.work / "gshr_plain.wasm"
        out_cached = self.work / "gshr_cached.wasm"
        stats = self.work / "gshr_stats.json"

        def write_prog(main_extra: str, wrap_extra: str = "") -> None:
            pad = "".join(
                f"fn pad_{i}(a: i64[>..<]&) -> i64 {{ let x: i64& = a[0]; return x + {i}; }}\n"
                for i in range(280)
            )
            pad_calls = "".join(f"    acc += pad_{i}(local_a);\n" for i in range(280))
            src.write_text(
                "var g_buf: i64[>..] = [1, 2, 3];\n"
                "var g_other: i64[>..] = [10, 20];\n"
                "var g_view: i64[:] = g_other[..];\n"
                + pad
                # No summary covers a function with another inside, so that it is
                # analyzed for each class of arguments, which is what .isl keeps.
                + "fn leaf_shrink(a: i64[>..<]&, tag: i64) -> i64 {\n"
                "    let r: i64& = a[0];\n"
                "    fn tagged(x: i64) -> i64 { return x + tag; }\n"
                "    g_buf.clear();\n"
                "    g_buf.push(tagged(r));\n"
                "    return g_buf.len;\n"
                "}\n"
                "fn wrap_shrink(a: i64[>..<]&, tag: i64) -> i64 {\n"
                "    var acc: i64 = 0;\n"
                + f"{wrap_extra}"
                + "    let x: i64& = a[0];\n"
                "    return acc + x + leaf_shrink(a, tag);\n"
                "}\n"
                "fn run_top(local_a: i64[>..<]&) -> i64 {\n"
                "    var acc: i64 = 0;\n"
                + pad_calls
                + f"{main_extra}"
                + "    return acc + wrap_shrink(local_a, 7) + g_view.len;\n"
                "}\n"
                "fn main() {\n"
                "    var local_a: i64[>..<] = [5, 6];\n"
                "    print(run_top(local_a));\n"
                "}\n"
            )

        # Prime .isl
        write_prog("")
        r0 = self.run_goose(
            "gshr_main.goose", "-O0", "-o", str(out_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(r0.returncode, 0, r0.stderr)
        isl_files = list(self.cache.glob("is_*.isl"))
        self.assertEqual(len(isl_files), 1)

        # Two consecutive distinct structural edits in class-keyed wrap_shrink():
        # must hydrate unchanged leaf_shrink() + pad islands, emit .isld delta chunks,
        # and produce bit-identical Wasm vs fresh uncached builds.
        edits = [
            "    var e1: i64[>..<] = [1, 2]; let r1: i64& = e1[0]; acc += r1; e1.pop();\n",
            "    var e2: i64[>..<] = [1, 2]; var e2b: i64[>..<] = [3, 4]; let r2: i64& = e2[0]; acc += r2 + e2b[0]; e2.pop(); e2b.pop();\n",
        ]
        previous_delta = self.work / "first-delta"
        for revision, extra in enumerate(edits):
            write_prog("", extra)
            rp = self.run_goose("gshr_main.goose", "-O0", "-o", str(out_plain))
            self.assertEqual(rp.returncode, 0, rp.stderr)
            rc = self.run_goose(
                "gshr_main.goose", "-O0", "-o", str(out_cached),
                "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
            )
            self.assertEqual(rc.returncode, 0, rc.stderr)
            st = json.loads(stats.read_text())
            self.assertFalse(st["life_cache_hit"])
            self.assertGreater(st.get("life_isl_hits", 0), 0)
            self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())

            if os.name == "posix":
                current_delta, = self.cache.glob("is_*.isld")
                if revision == 0:
                    # Preserve the inode a concurrent reader opened before the next save.
                    os.link(current_delta, previous_delta)
                    first_bytes = previous_delta.read_bytes()
                else:
                    self.assertEqual(previous_delta.read_bytes(), first_bytes)
                    self.assertNotEqual(current_delta.read_bytes(), first_bytes)

        delta_files = list(self.cache.glob("is_*.isld"))
        self.assertEqual(len(delta_files), 1, "structural edits with unchanged globals should emit a delta .isld")

        # Corrupt .isld -> must recover cleanly and still produce bit-exact Wasm.
        dpath = delta_files[0]
        dpath.write_bytes(dpath.read_bytes()[:-8] + b"0000000\n")
        extra3 = "    var e3: i64[>..<] = [7, 8]; var e3b: i64[>..<] = [9]; var e3c: i64[>..<] = [10]; acc += e3[0] + e3b[0] + e3c[0]; e3.pop();\n"
        write_prog("", extra3)
        rp3 = self.run_goose("gshr_main.goose", "-O0", "-o", str(out_plain))
        self.assertEqual(rp3.returncode, 0, rp3.stderr)
        rc3 = self.run_goose(
            "gshr_main.goose", "-O0", "-o", str(out_cached),
            "--cache-dir", str(self.cache), "--wasm-stats", str(stats),
        )
        self.assertEqual(rc3.returncode, 0, rc3.stderr)
        self.assertEqual(out_cached.read_bytes(), out_plain.read_bytes())

        # Hostile edit: store a slice of g_buf into g_view before calling hydrated wrap_shrink ->
        # deferred global-shrink obligation in .isl MUST detect the aliasing violation and match
        # the exact uncached diagnostic!
        write_prog("    g_view = g_buf[..];\n")
        r_bad_plain = self.run_goose("gshr_main.goose", "--check")
        self.assertNotEqual(r_bad_plain.returncode, 0)
        self.assertIn("cannot clear g_buf: global g_view may hold a reference into it", r_bad_plain.stderr)
        r_bad_cached = self.run_goose("gshr_main.goose", "--check", "--cache-dir", str(self.cache))
        self.assertNotEqual(r_bad_cached.returncode, 0)
        self.assertEqual(r_bad_cached.stderr, r_bad_plain.stderr)

    def _run_watch_sequence(self, entry, command, steps, check_deps=False):
        """Drive a live --watch session through a list of (name, mutator, check_fn) steps,
        comparing stderr and Wasm output byte-for-byte against a fresh build on every step."""
        stats = self.work / "watch_stats.json"
        output = self.work / "watch_out.wasm"
        plain = self.work / "plain_out.wasm"
        watch_flags = ["--wasm-deps", "watch.json"] if check_deps else []
        plain_flags = ["--wasm-deps", "plain.json"] if check_deps else []
        with subprocess.Popen([*command, "--watch", "-o", output, "--wasm-stats", stats, *watch_flags],
                              cwd=self.work, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as watcher:
            messages = queue.Queue()

            def read_stderr():
                for line in watcher.stderr:
                    messages.put(line)
                messages.put(None)

            reader = threading.Thread(target=read_stderr, daemon=True)
            reader.start()
            last_good_wasm = None
            try:
                for step_name, mutator, check_fn in steps:
                    if mutator is not None:
                        mutator()
                    diagnostics = bytearray()
                    while True:
                        line = messages.get(timeout=30)
                        self.assertIsNotNone(line, f"{step_name}: watcher exited: {diagnostics.decode()}")
                        if line == b"goosew: watching for changes\n":
                            break
                        diagnostics.extend(line)
                    if plain.exists():
                        plain.unlink()
                    one = subprocess.run([*command, "-o", plain, *plain_flags], cwd=self.work, capture_output=True)
                    self.assertEqual(bytes(diagnostics), one.stderr, f"{step_name}: stderr mismatch")
                    if one.returncode == 0 and check_deps:
                        self.assertFalse(output.exists())
                        self.assertFalse(plain.exists())
                        self.assertEqual((self.work / "watch.json").read_bytes(),
                                         (self.work / "plain.json").read_bytes(), step_name)
                    elif one.returncode == 0:
                        self.assertTrue(output.is_file(), f"{step_name}: missing watch wasm")
                        current = output.read_bytes()
                        self.assertEqual(current, plain.read_bytes(), f"{step_name}: wasm mismatch")
                        last_good_wasm = current
                    elif last_good_wasm is not None:
                        self.assertTrue(output.is_file(), f"{step_name}: failed rebuild deleted prior good wasm")
                        self.assertEqual(output.read_bytes(), last_good_wasm, f"{step_name}: failed rebuild corrupted prior good wasm")
                    data = json.loads(stats.read_bytes()) if stats.is_file() and one.returncode == 0 else None
                    if check_fn is not None:
                        check_fn(one, data)
            finally:
                watcher.terminate()
                watcher.wait(timeout=10)
                reader.join(timeout=5)
                watcher.stderr.close()

    def test_watch_first_and_last_float_wrap(self):
        entry = self.work / "main.goose"
        start = "export fn convert(x: f64) -> i64 { return 7; } fn main() { print(convert(1.5)); }"
        edited = start.replace("return 7;", "return x as! i64;")
        entry.write_text(start)
        for width in ([], ["--wasm-memory64"]):
            self._run_watch_sequence(entry, [COMPILER, entry, "--no-daemon", "--stdlib", STDLIB,
                                             "-O0", "--jobs", "4", *width], [
                ("no wrap", None, None),
                ("introduce wrap", lambda: entry.write_text(edited), None),
                ("remove wrap", lambda: entry.write_text(start.replace("7", "8")), None),
                ("revert", lambda: entry.write_text(start), None),
            ])

    def test_watch_replay_hostile_callee_and_cycle_invalidation(self):
        """Hostile edits across callee divergence, return roots, newly introduced mutual
        recursion cycles, overloads, struct/enum/const decls, and deferred generic bodies."""
        entry = self.work / "main.goose"
        lib = self.work / "lib.goose"
        leaf = self.work / "leaf.goose"

        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        leaf.write_text(
            "namespace leaf;\n"
            "let BIAS: i64 = 10;\n"
            "struct Pair { a: i64 = 1, b: i64 = 2 }\n"
            "enum Mode { Fast, Slow }\n"
            "fn step(x: i64) -> i64 { return x + BIAS; }\n"
            "fn pick(a: i64&, b: i64&) -> i64& { return a; }\n"
            "fn ov(x: i64) -> i64 { return x + 1; }\n"
            "fn wrap<T>(x: T) -> T { return x; }\n"
        )
        lib.write_text(
            "import leaf;\n"
            "namespace lib;\n"
            "fn caller(x: i64) -> i64 {\n"
            "    let y = leaf::step(x);\n"
            "    let p = leaf::Pair { a: y };\n"
            "    let q = leaf::Pair { a: y };\n"
            "    let eq: i64 = if p == q { 1 } else { 0 };\n"
            "    let m = leaf::Mode.Fast;\n"
            "    let mv: i64 = match m { Fast => 3, Slow => 5 };\n"
            "    return leaf::wrap(y) + leaf::ov(eq) + mv;\n"
            "}\n"
            "fn use_pick(a: i64&, b: i64&) -> i64& {\n"
            "    return leaf::pick(a, b);\n"
            "}\n"
        )
        entry.write_text(
            "import lib;\n"
            "fn main() {\n"
            "    var x: i64 = 3; var y: i64 = 4;\n"
            "    let r = lib::use_pick(x, y);\n"
            "    print(lib::caller(r));\n"
            "}\n"
        )
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "2", "-O0"]

        steps = [
            ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 1. Scalar edit in main -> lib functions must replay and match bit-for-bit.
            ("scalar_replay",
             lambda: write_atom(entry,
                 "import lib;\n"
                 "fn main() {\n"
                 "    var x: i64 = 9; var y: i64 = 4;\n"
                 "    let r = lib::use_pick(x, y);\n"
                 "    print(lib::caller(r));\n"
                 "}\n"),
             lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                              self.assertGreater(st["reused_typed_bodies"], 0))),
            # 2. Callee divergence flip (F_DIVERGES) in leaf::step.
            ("callee_diverges",
             lambda: write_atom(leaf,
                 "namespace leaf;\n"
                 "let BIAS: i64 = 10;\n"
                 "struct Pair { a: i64 = 1, b: i64 = 2 }\n"
                 "enum Mode { Fast, Slow }\n"
                 "fn step(x: i64) -> i64 { abort(\"boom\"); }\n"
                 "fn pick(a: i64&, b: i64&) -> i64& { return a; }\n"
                 "fn ov(x: i64) -> i64 { return x + 1; }\n"
                 "fn wrap<T>(x: T) -> T { return x; }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 3. Callee return_roots flip: leaf::pick now returns b instead of a; main drops b early -> lifetime error!
            ("return_roots_flip",
             lambda: (
                 write_atom(leaf,
                     "namespace leaf;\n"
                     "let BIAS: i64 = 10;\n"
                     "struct Pair { a: i64 = 1, b: i64 = 2 }\n"
                     "enum Mode { Fast, Slow }\n"
                     "fn step(x: i64) -> i64 { return x + BIAS; }\n"
                     "fn pick(a: i64&, b: i64&) -> i64& { return b; }\n"
                     "fn ov(x: i64) -> i64 { return x + 1; }\n"
                     "fn wrap<T>(x: T) -> T { return x; }\n"),
             ),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 4. Newly introduced mutual recursion cycle: leaf::step calls lib::caller (which is not recursive!).
            ("mutual_recursion_cycle",
             lambda: write_atom(leaf,
                 "import lib;\n"
                 "namespace leaf;\n"
                 "let BIAS: i64 = 10;\n"
                 "struct Pair { a: i64 = 1, b: i64 = 2 }\n"
                 "enum Mode { Fast, Slow }\n"
                 "recursive fn step(x: i64) -> i64 { if x <= 0 { return BIAS; } return lib::caller(x - 1); }\n"
                 "fn pick(a: i64&, b: i64&) -> i64& { return a; }\n"
                 "fn ov(x: i64) -> i64 { return x + 1; }\n"
                 "fn wrap<T>(x: T) -> T { return x; }\n"),
             lambda one, st: (self.assertNotEqual(one.returncode, 0),
                              self.assertIn(b"recursive cycle requires recursive declarations", one.stderr))),
            # 5. Deferred generic body edit + struct default + const global + enum variant edit.
            ("env_and_generic_body_edit",
             lambda: write_atom(leaf,
                 "namespace leaf;\n"
                 "let BIAS: i64 = 99;\n"
                 "struct Pair { a: i64 = 7, b: i64 = 8, c: i64 = 9 }\n"
                 "enum Mode { Slow, Fast }\n"
                 "fn step(x: i64) -> i64 { return x + BIAS; }\n"
                 "fn pick(a: i64&, b: i64&) -> i64& { return a; }\n"
                 "fn ov(x: i64) -> i64 { return x * 3; }\n"
                 "fn wrap<T>(x: T) -> T { let k = x; return k; }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
        ]
        self._run_watch_sequence(entry, command, steps)

    def test_watch_wasm_cache_hostile_parallel_invalidation(self):
        """Exercise Layer 2-slim O(1) parallel Wasm body cache (>=64 fns, --jobs 4) across
        scalar edits, added string literals, specialization call-order swaps, provenance
        changes, and global layout shifts."""
        entry = self.work / "main.goose"
        lib = self.work / "lib.goose"
        dyn = self.work / "dyn.goose"

        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        dyn.write_text(
            "namespace dyn;\n"
            "var g_arr: i64[>..<] = [1, 2, 3];\n"
            "var g_pad: i64 = 7;\n"
            "fn touch(x: i64) -> i64 { return x + g_pad + g_arr[0]; }\n"
            "fn id<T>(x: T) -> T { return x; }\n"
        )
        lib_lines = ["import dyn;", "namespace lib;"]
        for i in range(72):
            lib_lines.append(
                f"fn work{i}(n: i64) -> i64 {{ "
                f"var buf: i64[>..] = [n, {i}]; "
                f"let s: i64[:] = buf[..]; "
                f"return dyn::touch(s[0] + s[1]); }}"
            )
        lib_lines.append(
            "fn call_all(n: i64) -> i64 {\n"
            "    var acc: i64 = 0;\n" +
            "".join(f"    acc += work{i}(n);\n" for i in range(72)) +
            "    return acc;\n}\n"
        )
        lib.write_text("\n".join(lib_lines) + "\n")
        entry.write_text(
            "import lib;\nimport dyn;\n"
            "fn main() {\n"
            "    let a: i64 = dyn::id(10);\n"
            "    let b: u64 = dyn::id(20 as u64);\n"
            "    print(lib::call_all(a) + (b as i64));\n"
            "}\n"
        )
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "4", "-O0"]

        steps = [
            ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 1. Scalar edit in main -> hits both Layer 3 and Layer 2-slim parallel Wasm cache!
            ("scalar_hit",
             lambda: write_atom(entry,
                 "import lib;\nimport dyn;\n"
                 "fn main() {\n"
                 "    let a: i64 = dyn::id(11);\n"
                 "    let b: u64 = dyn::id(22 as u64);\n"
                 "    print(lib::call_all(a) + (b as i64));\n"
                 "}\n"),
             lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                              self.assertGreaterEqual(st["reused_typed_bodies"], 70),
                              self.assertGreaterEqual(st["reused_wasm_bodies"], 70))),
            # 2. Add string literals in main -> deferred CG_REQ_DATA fixups shift data offsets.
            ("string_literal_shift",
             lambda: write_atom(entry,
                 "import lib;\nimport dyn;\n"
                 "fn main() {\n"
                 '    print("alpha_beta_gamma_delta");\n'
                 "    let a: i64 = dyn::id(11);\n"
                 "    let b: u64 = dyn::id(22 as u64);\n"
                 "    print(lib::call_all(a) + (b as i64));\n"
                 "}\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 3. Swap specialization order of id<i64> and id<u64> (identical Wasm signature i64->i64!).
            ("swap_spec_order",
             lambda: write_atom(entry,
                 "import lib;\nimport dyn;\n"
                 "fn main() {\n"
                 '    print("alpha_beta_gamma_delta");\n'
                 "    let b: u64 = dyn::id(22 as u64);\n"
                 "    let a: i64 = dyn::id(11);\n"
                 "    print(lib::call_all(a) + (b as i64));\n"
                 "}\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 4. Global offset & provenance/unwind change in dyn.goose.
            ("global_and_unwind_shift",
             lambda: write_atom(dyn,
                 "namespace dyn;\n"
                 "var g_extra: i64[8] = [1, 2, 3, 4, 5, 6, 7, 8];\n"
                 "var g_arr: i64[>..<] = [1, 2, 3];\n"
                 "var g_pad: i64 = 9;\n"
                 "fn touch(x: i64) -> i64 { if x < -99999 { abort(\"boom\"); } return x + g_pad + g_arr[0] + g_extra[0]; }\n"
                 "fn id<T>(x: T) -> T { return x; }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
        ]
        self._run_watch_sequence(entry, command, steps)

    def test_watch_replay_warnings_and_prime_error_recovery(self):
        """A typecheck error on the initial prime build must not poison watch replay state,
        and warnings must be preserved byte-for-byte in exact order across rebuilds."""
        entry = self.work / "main.goose"
        helper = self.work / "helper.goose"

        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        helper.write_text(
            "namespace helper;\n"
            "fn pure_add(x: i64) -> i64 { return x + 1; }\n"
            "fn warn_fn(x: i64) -> i64 { let unused: i64 = 5; return x + 2; }\n"
        )
        # Initial prime build has a deliberate type error!
        entry.write_text(
            "import helper;\n"
            "fn main() { let bad: i64 = \"oops\"; print(helper::pure_add(bad)); }\n"
        )
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "2", "-O0"]

        steps = [
            ("broken_prime", None, lambda one, st: self.assertNotEqual(one.returncode, 0)),
            # Fix error -> should prime cleanly and preserve helper::warn_fn's warning.
            ("fix_prime",
             lambda: write_atom(entry,
                 "import helper;\n"
                 "fn main() { print(helper::pure_add(1) + helper::warn_fn(2)); }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # Subsequent edit -> pure_add replays while warn_fn re-emits its warning identically.
            ("replay_with_warning",
             lambda: write_atom(entry,
                 "import helper;\n"
                 "fn main() { print(helper::pure_add(7) + helper::warn_fn(8)); }\n"),
             lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                              self.assertGreater(st["reused_typed_bodies"], 0))),
        ]
        self._run_watch_sequence(entry, command, steps)

    def test_o2_inline_strict_and_multivar_regression(self):
        """Regression tests for -O2 optimizer inlining: cross-mode strict/non-strict dep
        shortcut and multi-variable let a, b = ... parameter/capture fixup."""
        runner = ROOT / "scripts" / "run_wasm.mjs"
        # 1. Multi-variable inline parameter fixup + closure capture inlining at -O2.
        multi = self.work / "multi.goose"
        multi.write_text(
            "import std;\n"
            "var g_acc: i64 = 0;\n"
            "inline fn pair(x: i64) -> i64 { let a, b = 1, x; return a + b; }\n"
            "recursive fn run(d: i64, v: i64) -> i64 {\n"
            "    if d <= 0 { return pair(v); }\n"
            "    return run(d - 1, v) + 1;\n"
            "}\n"
            "fn each_big<F>(n: i64) {\n"
            "    var i: i64 = 0; var z: i64 = 0;\n"
            "    while i < n {\n"
            "        if i % 2 == 0 { F(i); } else { F(i + 1); }\n"
            "        z += (i * 3 + 1) % 7; if z > 100 { z -= 5; }\n"
            "        z += (i * 5 + 2) % 9; if z > 101 { z -= 6; }\n"
            "        z += (i * 7 + 3) % 11; if z > 102 { z -= 7; }\n"
            "        z += (i * 9 + 4) % 13; if z > 103 { z -= 8; }\n"
            "        z += (i * 11 + 5) % 15; if z > 104 { z -= 9; }\n"
            "        i += 1;\n"
            "    }\n"
            "}\n"
            "fn owner_extra(n: i64) -> i64 {\n"
            "    var secret = n * 100 + 7;\n"
            "    each_big(n) { let a, b = it, secret; g_acc += a + b; };\n"
            "    return g_acc;\n"
            "}\n"
            "fn caller_extra(n: i64) -> i64 { return owner_extra(n) * 2; }\n"
            "fn main() { print(run(17, 30), \" \", caller_extra(3)); }\n"
        )
        # 2. Cross-mode strict/non-strict inline separation: normal() checks helper non-strictly
        #    before recursive strict() checks helper strictly!
        strict = self.work / "strict.goose"
        strict.write_text(
            "recursive fn rec_leaf(n: i64) -> i64 {\n"
            "    if n <= 0 { return 77; }\n"
            "    return rec_leaf(n - 1);\n"
            "}\n"
            "inline fn helper(n: i64) -> i64 { return rec_leaf(n); }\n"
            "fn normal() -> i64 { return helper(2); }\n"
            "recursive fn strict_fn(d: i64) -> i64 {\n"
            "    if d <= 0 { return helper(2); }\n"
            "    return strict_fn(d - 1);\n"
            "}\n"
            "fn main() { print(normal(), \" \", strict_fn(2)); }\n"
        )
        for src in (multi, strict):
            w0 = self.work / (src.stem + "_o0.wasm")
            w2 = self.work / (src.stem + "_o2.wasm")
            r0 = self.run_goose(str(src), "-O0", "--jobs", "4", "-o", str(w0))
            self.assertEqual(r0.returncode, 0, f"{src.name} -O0 failed: {r0.stderr}")
            r2 = self.run_goose(str(src), "-O2", "--jobs", "4", "-o", str(w2))
            self.assertEqual(r2.returncode, 0, f"{src.name} -O2 failed: {r2.stderr}")
            run0 = subprocess.run(["node", str(runner), str(w0)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True, timeout=30)
            run2 = subprocess.run(["node", str(runner), str(w2)], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True, timeout=30)
            self.assertEqual(run2.stdout, run0.stdout, f"{src.name} -O2 output mismatch vs -O0")

    def test_watch_embed_file_global_const_and_stdlib_const_clones(self):
        """Regression tests for --watch replay soundness:
        1. embed_file changes on first AND second edit trigger rebuilds with updated bytes.
        2. Global named-constant writable/literal conflicts across modules are never missed.
        3. Deep (>64 AST depth) global constant initializers invalidate watch env hash.
        4. Replaying a stdlib function preserves pristine T_LAZY_BODY for const-poly clones."""
        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        # Part A: embed_file + second edit trigger + global let constant conflict + deep const.
        g = self.work / "g.goose"
        x = self.work / "x.goose"
        y = self.work / "y.goose"
        emb = self.work / "emb.goose"
        data_file = self.work / "data.txt"
        entry = self.work / "main.goose"

        def nest(depth, leaf_val):
            return "1 + (" * depth + str(leaf_val) + ")" * depth

        data_file.write_text("OLD-DATA\n")
        g.write_text(
            f"namespace g;\nlet G = 5;\nlet DEEP = {nest(72, 1)};\n"
            "fn bump(r: i64&) { r += 1; }\n"
        )
        x.write_text("import g;\nnamespace x;\nfn a() { g::bump(g::G); }\n")
        y.write_text("import g;\nnamespace y;\nfn b() { g::bump(g::G); }\n")
        emb.write_text(
            "namespace emb;\n"
            "fn blob1() -> const u8[:] { return embed_file(\"data.txt\"); }\n"
            "fn blob2() -> const u8[:] { return embed_file(\"data.txt\"); }\n"
            "fn keep(v: i64) -> i64 { return v + 1; }\n"
        )
        entry.write_text(
            "import std;\nimport g;\nimport x;\nimport y;\nimport emb;\n"
            "fn main() {\n"
            "    x::a(); y::b();\n"
            "    var m: u8[>..] = []; m.append(\"abc\");\n"
            "    var n: u8[>..] = []; n.append(\"abd\");\n"
            "    print(compare(m[..], n[..]), g::DEEP, emb::blob1(), emb::blob2(), emb::keep(1));\n"
            "}\n"
        )
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "2", "-O0"]
        steps = [
            ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 1. Edit embedded file data.txt -> must rebuild with new bytes.
            ("embed_edit_1",
             lambda: write_atom(data_file, "NEW-DATA-LONGER\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 2. Edit data.txt a SECOND time -> watcher must still be subscribed and rebuild!
            ("embed_edit_2",
             lambda: write_atom(data_file, "THIRD\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 3. Add two const-polymorphic calls to replayed stdlib compare().
            ("stdlib_const_clones",
             lambda: write_atom(entry,
                 "import std;\nimport g;\nimport x;\nimport y;\nimport emb;\n"
                 "fn main() {\n"
                 "    x::a(); y::b();\n"
                 "    var m: u8[>..] = []; m.append(\"abc\");\n"
                 "    var n: u8[>..] = []; n.append(\"abd\");\n"
                 "    let c: const u8[:] = \"abd\";\n"
                 "    print(compare(m[..], n[..]), compare(c, m[..]), compare(m[..], c), g::DEEP, emb::blob1(), emb::keep(2));\n"
                 "}\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 4. Global named-constant conflict: x::a uses g::G as u8 literal while y::b binds g::G writable!
            ("global_const_conflict",
             lambda: write_atom(x, "import g;\nnamespace x;\nfn a() { let v: u8 = g::G; print(v); }\n"),
             lambda one, st: (self.assertNotEqual(one.returncode, 0),
                              self.assertIn(b"named constant is bound to a writable reference", one.stderr))),
            # 5. Revert x::a (single-file step so inotify never races), then mutate DEEP leaf past depth 64.
            ("revert_x_const_conflict",
             lambda: write_atom(x, "import g;\nnamespace x;\nfn a() { g::bump(g::G); }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            ("deep_global_const",
             lambda: write_atom(g,
                 f"namespace g;\nlet G = 5;\nlet DEEP = {nest(72, 9)};\n"
                 "fn bump(r: i64&) { r += 1; }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
        ]
        self._run_watch_sequence(entry, command, steps)

    def test_watch_failed_spec_replay_batch_and_expansion_limit(self):
        """Regression tests for failed specialization replay recovery (newly recursive callee +
        preserved instantiation diagnostic note), parallel pre-check batch + fixed scalar array
        globals, and --expansion-node-limit enforcement on replayed const-for bodies."""
        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        # Part A: failed spec replay (newly recursive cycle + instantiation note) + parallel batch array global.
        leaf = self.work / "leaf.goose"
        u = self.work / "u.goose"
        arr = self.work / "arr.goose"
        entry = self.work / "main.goose"
        leaf.write_text(
            "import u;\nnamespace leaf;\n"
            "recursive fn step(n: i64) -> i64 { return n - 1; }\n"
        )
        u.write_text(
            "import leaf;\nnamespace u;\n"
            "recursive fn walk<T>(x: T, n: i64) -> i64 { if n <= 0 { return 0; } return leaf::step(n) + 1; }\n"
        )
        arr.write_text(
            "namespace arr;\n"
            "let TABLE: i64[4] = [1, 2, 3, 4];\n" +
            "".join(f"fn f{i}(x: i64) -> i64 {{ return x + TABLE[{i % 4}] + {i}; }}\n" for i in range(16))
        )
        entry.write_text(
            "import u;\nimport arr;\n"
            "fn main() {\n"
            "    let v: i64 = 3;\n"
            "    var s: i64 = u::walk(v, 4);\n" +
            "".join(f"    s += arr::f{i}(1);\n" for i in range(16)) +
            "    print(s);\n}\n"
        )
        command = [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "4", "-O0"]
        steps = [
            ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 1. Scalar edit in main exercises parallel pre-check batch + fixed array global replay.
            ("batch_array_replay",
             lambda: write_atom(entry,
                 "import u;\nimport arr;\n"
                 "fn main() {\n"
                 "    let v: i64 = 5;\n"
                 "    var s: i64 = u::walk(v, 4);\n" +
                 "".join(f"    s += arr::f{i}(2);\n" for i in range(16)) +
                 "    print(s);\n}\n"),
             lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                              self.assertGreater(st["reused_typed_bodies"], 0))),
            # 2. leaf::step becomes mutually recursive with u::walk<i64> -> spec replay fails & recovers in-place!
            ("spec_newly_recursive",
             lambda: write_atom(leaf,
                 "import u;\nnamespace leaf;\n"
                 "recursive fn step(n: i64) -> i64 { let v: i64 = 7; if n <= 1 { return 0; } return u::walk(v, n - 1); }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            # 3. leaf::step fails with an error -> must preserve `while instantiating` note!
            ("spec_error_note",
             lambda: write_atom(leaf,
                 "import u;\nnamespace leaf;\n"
                 "recursive fn step(n: i64) -> i64 { let bad: u8 = 300; return bad + n; }\n"),
             lambda one, st: (self.assertNotEqual(one.returncode, 0),
                              self.assertIn(b"while instantiating", one.stderr))),
            # 4. Recover cleanly.
            ("spec_recover",
             lambda: write_atom(leaf,
                 "import u;\nnamespace leaf;\n"
                 "recursive fn step(n: i64) -> i64 { return n - 1; }\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
        ]
        self._run_watch_sequence(entry, command, steps)

        # Part B: --expansion-node-limit enforcement across replayed const-for bodies.
        exp_h = self.work / "exp_h.goose"
        exp_m = self.work / "exp_m.goose"
        exp_h.write_text(
            "namespace exp_h;\n"
            "fn unroll() -> i64 {\n"
            "    var s: i64 = 0;\n"
            "    const for<V> in [1, 2, 3, 4] { s += V; }\n"
            "    return s;\n}\n"
        )
        exp_m.write_text(
            "import exp_h;\n"
            "fn main() {\n"
            "    var t: i64 = exp_h::unroll();\n"
            "    const for<W> in [1, 2] { t += W; }\n"
            "    print(t);\n}\n"
        )
        # Set a tight limit that passes on prime (6 iterations) and overflows on edit (10 iterations)!
        exp_cmd = [COMPILER, exp_m, "--stdlib", STDLIB, "--jobs", "2", "-O0", "--expansion-node-limit", "35"]
        exp_steps = [
            ("exp_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            ("exp_overflow",
             lambda: write_atom(exp_m,
                 "import exp_h;\n"
                 "fn main() {\n"
                 "    var t: i64 = exp_h::unroll();\n"
                 "    const for<W> in [1, 2, 3, 4, 5, 6, 7, 8] { t += W; }\n"
                 "    print(t);\n}\n"),
             lambda one, st: self.assertNotEqual(one.returncode, 0)),
            ("exp_recover",
             lambda: write_atom(exp_m,
                 "import exp_h;\n"
                 "fn main() {\n"
                 "    var t: i64 = exp_h::unroll();\n"
                 "    const for<W> in [1] { t += W; }\n"
                 "    print(t);\n}\n"),
             lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
        ]
        self._run_watch_sequence(exp_m, exp_cmd, exp_steps)

    def test_watch_wasm_cache_checkfree_same_abi_spec_and_reprime(self):
        """Regression tests for parallel Wasm body cache soundness & post-body-check prime error recovery:
        1. -O0 checkfree + inline fn edit must not serve stale Wasm bodies.
        2. Parameterless same-ABI specialization swap (width<u8>() vs width<u64>()) must invalidate.
        3. Large (>=64 fns) -> small (<64 fns, decl change) -> large transition must not resurrect stale Wasm.
        4. Prime build failing in lifetime analysis (after body checking) must clear replay state cleanly."""
        def write_atom(path, text):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            tmp.replace(path)

        # Part A: checkfree + inline fn at -O0 with >= 64 functions.
        cf_lib = self.work / "cf_lib.goose"
        cf_inl = self.work / "cf_inl.goose"
        cf_main = self.work / "cf_main.goose"
        cf_inl.write_text("namespace cf_inl;\ninline fn addk(x: i64) -> i64 { return x + 10; }\n")
        cf_lib.write_text(
            "import cf_inl;\nnamespace cf_lib;\n"
            "checkfree fn sum_arr(xs: i64[:]) -> i64 {\n"
            "    var s: i64 = 0;\n"
            "    for i in 0..xs.len { s += cf_inl::addk(xs[i]); }\n"
            "    return s;\n}\n" +
            "".join(f"fn p{i}(x: i64) -> i64 {{ return cf_inl::addk(x) + {i}; }}\n" for i in range(68))
        )
        cf_main.write_text(
            "import cf_lib;\n"
            "fn main() {\n"
            "    var xs: i64[>..] = [1, 2, 3];\n"
            "    var t: i64 = cf_lib::sum_arr(xs[..]);\n" +
            "".join(f"    t += cf_lib::p{i}(1);\n" for i in range(68)) +
            "    print(t);\n}\n"
        )
        self._run_watch_sequence(
            cf_main,
            [COMPILER, cf_main, "--stdlib", STDLIB, "--jobs", "4", "-O0"],
            [
                ("cf_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                ("cf_edit_inline",
                 lambda: write_atom(cf_inl, "namespace cf_inl;\ninline fn addk(x: i64) -> i64 { return x + 99; }\n"),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            ],
        )

        # Part B: parameterless same-ABI spec swap (width<u8>() vs width<u64>()) + large -> small -> large re-prime.
        sp_lib = self.work / "sp_lib.goose"
        sp_main = self.work / "sp_main.goose"

        def make_sp_lib(count, delta):
            return (
                "namespace sp_lib;\n"
                "fn width<T>() -> i64 { var one: T[1] = [0]; return bytes_of(one).len; }\n" +
                "".join(f"fn q{i}(x: i64) -> i64 {{ var buf: i64[>..] = [x, {i + delta}]; return buf[0] + buf[1]; }}\n" for i in range(count)) +
                "fn run_all(x: i64) -> i64 {\n"
                "    var t: i64 = 0;\n" +
                "".join(f"    t += q{i}(x);\n" for i in range(count)) +
                "    return t;\n}\n"
            )

        def make_sp_main(type_name, k):
            return (
                "import sp_lib;\n"
                "fn main() {\n"
                f"    var t: i64 = sp_lib::width<{type_name}>() + sp_lib::run_all({k});\n"
                "    print(t);\n}\n"
            )

        sp_lib.write_text(make_sp_lib(70, 0))
        sp_main.write_text(make_sp_main("u8", 1))
        self._run_watch_sequence(
            sp_main,
            [COMPILER, sp_main, "--stdlib", STDLIB, "--jobs", "4", "-O0"],
            [
                ("sp_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Swap parameterless specialization from width<u8>() to width<u64>() (same Wasm ABI ()->i64!).
                ("sp_swap_same_abi",
                 lambda: write_atom(sp_main, make_sp_main("u64", 1)),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Shrink below 64 fns with declaration change (checker re-primes; serial Wasm path runs).
                ("sp_shrink_small",
                 lambda: write_atom(sp_lib, make_sp_lib(4, 1)),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Grow back to 70 fns with altered bodies (must not resurrect stale Build 1 Wasm!).
                ("sp_grow_large",
                 lambda: write_atom(sp_lib, make_sp_lib(70, 100)),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Scalar edit in main on the new large build -> hits Wasm body cache cleanly!
                ("sp_large_hit",
                 lambda: write_atom(sp_main, make_sp_main("u64", 2)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 65))),
            ],
        )

        # Part C: Prime build fails in LIFETIME analysis (after body checking succeeded!), then recovers.
        lf_h = self.work / "lf_h.goose"
        lf_m = self.work / "lf_m.goose"
        lf_h.write_text("namespace lf_h;\nfn helper(x: i64) -> i64 { return x * 3 + 1; }\n")
        lf_m.write_text(
            "import lf_h;\n"
            "fn main() {\n"
            "    var xs: i64[>..] = [1, 2, 3];\n"
            "    let r: i64& = xs[0];\n"
            "    xs.clear();\n"
            "    print(r + lf_h::helper(2));\n}\n"
        )
        self._run_watch_sequence(
            lf_m,
            [COMPILER, lf_m, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            [
                ("life_prime_err", None, lambda one, st: self.assertNotEqual(one.returncode, 0)),
                ("life_fix",
                 lambda: write_atom(lf_m,
                     "import lf_h;\n"
                     "fn main() {\n"
                     "    var xs: i64[>..] = [1, 2, 3];\n"
                     "    let v = xs[0];\n"
                     "    xs.clear();\n"
                     "    print(v + lf_h::helper(2));\n}\n"),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                ("life_replay",
                 lambda: write_atom(lf_m,
                     "import lf_h;\n"
                     "fn main() {\n"
                     "    var xs: i64[>..] = [1, 2, 3];\n"
                     "    let v = xs[1];\n"
                     "    xs.clear();\n"
                     "    print(v + lf_h::helper(5));\n}\n"),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreater(st["reused_typed_bodies"], 0))),
            ],
        )

    def test_watch_batchA_generic_tparam_nominal_and_global_const_replay(self):
        """Batch A: generic specializations naming T, post-decl generic structs/enums (including
        deferred-layout indirections), global literal/nonneg/writable constant replay & conflicts,
        and split reused_chk_bodies / reused_batch_bodies stats."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        gmod = self.work / "gmod.goose"
        cmod = self.work / "cmod.goose"
        entry = self.work / "gen_main.goose"
        gmod.write_text(
            "namespace gmod;\n"
            "struct Box<T> { val: T, items: T[>..<] = [] }\n"
            "struct Slot<T> { val: T, tag: i32 }\n"
            "enum Maybe<T> { none, some { val: T, tag: i32 } }\n"
            "struct Holder<T> { slots: Slot<T>[>..<] = [] }\n"
            "fn wrap_box<T>(x: T) -> Box<T> {\n"
            "    let tmp: T = x;\n"
            "    var b = Box<T> { val: tmp, items: [] };\n"
            "    b.items.push(tmp);\n"
            "    return b;\n"
            "}\n"
            "fn read_maybe<T>(m: const Maybe<T>&, fallback: T) -> T {\n"
            "    let zero: T = fallback;\n"
            "    match m {\n"
            "        some s => { if s.tag > 0 { return s.val; } return zero; },\n"
            "        none => { return zero; }\n"
            "    }\n"
            "}\n"
            "fn use_holder<T>(h: Holder<T>&, x: T) -> T {\n"
            "    h.slots.push(Slot<T> { val: x, tag: 1 });\n"
            "    return h.slots[0].val;\n"
            "}\n"
        )
        cmod.write_text(
            "namespace cmod;\n"
            "let LIMIT = 100;\n"
            "let NONNEG = 7;\n"
            "var ACC: i64[>..] = [1, 2];\n"
            "fn bump_acc(v: i64) -> i64 {\n"
            "    ACC.push(v);\n"
            "    let lim: i32 = LIMIT;\n"
            "    let u: u64 = 5;\n"
            "    let ok: i64 = if NONNEG < u { 1 } else { 0 };\n"
            "    return lim + ok + ACC.len;\n"
            "}\n"
            "fn side_touch() -> i64 { return 0; }\n"
        )
        def make_entry(k: int) -> str:
            return (
                "import gmod;\nimport cmod;\n"
                "fn main() {\n"
                f"    let b = gmod::wrap_box<i64>({k});\n"
                f"    let m: gmod::Maybe<i64> = gmod::Maybe<i64>.some {{ val: b.val + 1, tag: 2 }};\n"
                "    var h = gmod::Holder<i64> {};\n"
                "    let v = gmod::read_maybe<i64>(m, 0) + gmod::use_holder<i64>(h, b.val);\n"
                "    let c = cmod::bump_acc(v) + cmod::side_touch();\n"
                "    print(c);\n"
                "}\n"
            )
        entry.write_text(make_entry(10))
        self._run_watch_sequence(
            entry,
            [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            [
                ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Edit main: generic specs naming T, Box/Maybe/Holder, and global literal/writable fns all replay!
                ("replay_all",
                 lambda: write_atom(entry, make_entry(20)),
                 lambda one, st: (
                     self.assertEqual(one.returncode, 0, one.stderr),
                     self.assertGreaterEqual(st["reused_chk_bodies"], 4),
                     self.assertEqual(st["reused_typed_bodies"], st["reused_chk_bodies"] + st["reused_batch_bodies"]),
                 )),
                # Hostile order-dependent global conflict: side_touch takes writable ref to LIMIT after bump_acc used LIMIT as literal!
                ("hostile_global_writable_conflict",
                 lambda: write_atom(cmod,
                     "namespace cmod;\n"
                     "let LIMIT = 100;\n"
                     "let NONNEG = 7;\n"
                     "var ACC: i64[>..] = [1, 2];\n"
                     "fn bump_acc(v: i64) -> i64 {\n"
                     "    ACC.push(v);\n"
                     "    let lim: i32 = LIMIT;\n"
                     "    let u: u64 = 5;\n"
                     "    let ok: i64 = if NONNEG < u { 1 } else { 0 };\n"
                     "    return lim + ok + ACC.len;\n"
                     "}\n"
                     "fn take_mut(r: i64&) -> i64 { return r; }\n"
                     "fn side_touch() -> i64 { return take_mut(LIMIT); }\n"),
                 lambda one, st: self.assertNotEqual(one.returncode, 0)),
                # Recover cleanly and verify replay resumes.
                ("recover_ok",
                 lambda: write_atom(cmod,
                     "namespace cmod;\n"
                     "let LIMIT = 100;\n"
                     "let NONNEG = 7;\n"
                     "var ACC: i64[>..] = [1, 2];\n"
                     "fn bump_acc(v: i64) -> i64 {\n"
                     "    ACC.push(v);\n"
                     "    let lim: i32 = LIMIT;\n"
                     "    let u: u64 = 5;\n"
                     "    let ok: i64 = if NONNEG < u { 1 } else { 0 };\n"
                     "    return lim + ok + ACC.len;\n"
                     "}\n"
                     "fn side_touch() -> i64 { return 1; }\n"),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                ("post_recover_replay",
                 lambda: write_atom(entry, make_entry(30)),
                 lambda one, st: (
                     self.assertEqual(one.returncode, 0, one.stderr),
                     self.assertGreaterEqual(st["reused_chk_bodies"], 4),
                 )),
            ],
        )

    def test_watch_batchA_rotating_edits_no_decay_and_replay_error_rollback(self):
        """Batch A: rotating edits across 3 files must not decay replay count (replay-build admission),
        and a post-body-check lifetime error on a replay build must roll back cleanly without wiping
        the previously valid store."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        fa = self.work / "ra.goose"
        fb = self.work / "rb.goose"
        fm = self.work / "rm.goose"
        def make_mod(ns: str, base: int) -> str:
            return (
                f"namespace {ns};\n"
                + "".join(
                    f"fn f{i}(x: i64) -> i64 {{ var a: i64[>..] = [x, {base + i}]; return a[0] + a[1]; }}\n"
                    for i in range(10)
                )
            )
        def make_main(k: int, bad_life: bool = False) -> str:
            bad_stmt = (
                "    var xs: i64[>..] = [1, 2]; let r: i64& = xs[0]; xs.clear(); s += r;\n"
                if bad_life else f"    s += {k};\n"
            )
            return (
                "import ra;\nimport rb;\n"
                "fn main() {\n"
                "    var s: i64 = 0;\n"
                + "".join(f"    s += ra::f{i}({k}) + rb::f{i}({k});\n" for i in range(10))
                + bad_stmt
                + "    print(s);\n}\n"
            )
        fa.write_text(make_mod("ra", 1))
        fb.write_text(make_mod("rb", 100))
        fm.write_text(make_main(1))
        counts = []
        self._run_watch_sequence(
            fm,
            [COMPILER, fm, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            [
                ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                ("edit_a_1",
                 lambda: write_atom(fa, make_mod("ra", 2)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  counts.append(st["reused_chk_bodies"]),
                                  self.assertGreaterEqual(st["reused_chk_bodies"], 11))),
                # Edit b: all 10 functions admitted in edit_a_1 must NOW replay (no decay!).
                ("edit_b_1",
                 lambda: write_atom(fb, make_mod("rb", 200)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  counts.append(st["reused_chk_bodies"]),
                                  self.assertGreaterEqual(st["reused_chk_bodies"], 11))),
                # Edit main: BOTH ra and rb (all 20 functions!) must replay!
                ("edit_m_1",
                 lambda: write_atom(fm, make_main(2)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_chk_bodies"], 20))),
                # Post-body-check lifetime error on replay build -> must roll back newly admitted entries!
                ("replay_life_error",
                 lambda: write_atom(fm, make_main(3, bad_life=True)),
                 lambda one, st: self.assertNotEqual(one.returncode, 0)),
                # Repair main -> store must still be intact (>= 20 replays immediately, no full re-prime!).
                ("replay_after_rollback",
                 lambda: write_atom(fm, make_main(4, bad_life=False)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_chk_bodies"], 20))),
            ],
        )

    def test_watch_batchA_mutual_recursion_scc_replay_and_hostile_invalidation(self):
        """Batch A: mutual recursion SCC unit recording/replay (including cross-edge helpers and
        mutable-ref effect cycles) plus hostile invalidation when editing an SCC member or turning
        an external downstream callee into a new cycle backedge."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        leaf = self.work / "scc_leaf.goose"
        cyc = self.work / "scc_cyc.goose"
        entry = self.work / "scc_main.goose"
        leaf.write_text(
            "namespace scc_leaf;\n"
            "fn bump(acc: i64&, v: i64) -> i64 { acc += v; return acc; }\n"
        )
        cyc.write_text(
            "namespace scc_cyc;\n"
            "import scc_leaf;\n"
            "recursive fn even_n(n: i64) -> i64 { if n <= 0 { return 1; } return odd_n(n - 1); }\n"
            "recursive fn odd_n(n: i64) -> i64 { if n <= 0 { return 0; } return even_n(n - 1); }\n"
            "recursive fn helper_cross(acc: i64&, n: i64) -> i64 { return scc_b(acc, n - 1); }\n"
            "recursive fn scc_a(acc: i64&, n: i64) -> i64 {\n"
            "    if n <= 0 { return scc_leaf::bump(acc, 1); }\n"
            "    let x = scc_b(acc, n - 1);\n"
            "    return x + helper_cross(acc, n - 1);\n"
            "}\n"
            "recursive fn scc_b(acc: i64&, n: i64) -> i64 {\n"
            "    if n <= 0 { return scc_leaf::bump(acc, 2); }\n"
            "    return scc_a(acc, n - 1);\n"
            "}\n"
        )
        def make_entry(k: int) -> str:
            return (
                "import scc_cyc;\n"
                "fn main() {\n"
                f"    var acc: i64 = {k};\n"
                "    let r = scc_cyc::scc_a(acc, 3) + scc_cyc::even_n(6);\n"
                "    print(r + acc);\n"
                "}\n"
            )
        entry.write_text(make_entry(10))
        self._run_watch_sequence(
            entry,
            [COMPILER, entry, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            [
                ("prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Edit main: ALL 5 SCC members (even_n, odd_n, scc_a, scc_b, helper_cross) + bump must replay!
                ("scc_replay_hit",
                 lambda: write_atom(entry, make_entry(20)),
                 lambda one, st: (
                     self.assertEqual(one.returncode, 0, one.stderr),
                     self.assertGreaterEqual(st["reused_chk_bodies"], 6),
                 )),
                # Hostile 1: edit one SCC member (scc_b) -> SCC must invalidate & re-check bit-exactly.
                ("scc_member_edit",
                 lambda: write_atom(cyc, cyc.read_text().replace("bump(acc, 2)", "bump(acc, 5)")),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Edit main again: newly admitted SCC must replay cleanly!
                ("scc_readmitted_hit",
                 lambda: write_atom(entry, make_entry(30)),
                 lambda one, st: (
                     self.assertEqual(one.returncode, 0, one.stderr),
                     self.assertGreaterEqual(st["reused_chk_bodies"], 6),
                 )),
                # Hostile 2: edit external downstream callee scc_leaf::bump to call back into scc_b WITHOUT `recursive`!
                ("scc_new_cycle_missing_recursive",
                 lambda: write_atom(leaf,
                     "namespace scc_leaf;\nimport scc_cyc;\n"
                     "fn bump(acc: i64&, v: i64) -> i64 {\n"
                     "    acc += v;\n"
                     "    if acc < 15 { return scc_cyc::scc_b(acc, 0); }\n"
                     "    return acc;\n"
                     "}\n"),
                 lambda one, st: (
                     self.assertNotEqual(one.returncode, 0),
                     self.assertIn(b"recursive", one.stderr),
                 )),
                # Mark bump recursive -> must succeed bit-exact!
                ("scc_new_cycle_valid",
                 lambda: write_atom(leaf,
                     "namespace scc_leaf;\nimport scc_cyc;\n"
                     "recursive fn bump(acc: i64&, v: i64) -> i64 {\n"
                     "    acc += v;\n"
                     "    if acc < 15 { return scc_cyc::scc_b(acc, 0); }\n"
                     "    return acc;\n"
                     "}\n"),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
            ],
        )

    def test_watch_batchA_differential_fuzz(self):
        """Deterministic 15-step seeded randomized --watch differential fuzzer across generics,
        post-decl nominals, mutual recursion, globals, type/lifetime errors, and decl edits."""
        import random
        rng = random.Random(20261202)

        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        ma = self.work / "fz_a.goose"
        mb = self.work / "fz_b.goose"
        mm = self.work / "fz_m.goose"

        state = {
            "a_k": 1, "a_err": 0, "a_extra": False,
            "b_k": 2, "b_err": 0, "b_extra": False,
            "m_k": 3, "m_err": 0,
        }

        def render_a(s):
            extra = "fn extra_a(x: i64) -> i64 { return x + 7; }\n" if s["a_extra"] else ""
            call_ea = " + extra_a(1)" if s["a_extra"] else ""
            bad = "    let bad: u8 = 999;\n" if s["a_err"] == 1 else ""
            return (
                "namespace fz_a;\n"
                "struct Pair<T> { lo: T, hi: T }\n"
                f"let G_A = {10 + s['a_k']};\n"
                "var BUF_A: i64[>..] = [1];\n"
                "fn make_pair<T>(x: T, y: T) -> Pair<T> {\n"
                "    let t: T = x;\n"
                "    return Pair<T> { lo: t, hi: y };\n"
                "}\n"
                "recursive fn ping(acc: i64&, n: i64) -> i64 {\n"
                f"{bad}"
                f"    if n <= 0 {{ BUF_A.push(acc); let g: i32 = G_A; return acc + (g as i64) + {s['a_k']}; }}\n"
                "    acc += 1;\n"
                "    return pong(acc, n - 1);\n"
                "}\n"
                "recursive fn pong(acc: i64&, n: i64) -> i64 {\n"
                f"    if n <= 0 {{ return acc + {s['a_k']}{call_ea}; }}\n"
                "    return ping(acc, n - 1);\n"
                "}\n"
                + extra
            )

        def render_b(s):
            extra = "fn extra_b(x: i64) -> i64 { return x * 2; }\n" if s["b_extra"] else ""
            call_eb = " + extra_b(2)" if s["b_extra"] else ""
            bad = "    var xs: i64[>..] = [1]; let r: i64& = xs[0]; xs.clear(); v += r;\n" if s["b_err"] == 1 else ""
            return (
                "namespace fz_b;\nimport fz_a;\n"
                "fn combine(x: i64) -> i64 {\n"
                f"    var v: i64 = x + {s['b_k']};\n"
                "    let p = fz_a::make_pair<i64>(v, v + 1);\n"
                "    let r = fz_a::ping(v, 2);\n"
                f"{bad}"
                f"    return p.lo + p.hi + r{call_eb};\n"
                "}\n"
                + extra
            )

        def render_m(s):
            bad = "    let z: i64 = \"oops\";\n" if s["m_err"] == 1 else ""
            return (
                "import fz_a;\nimport fz_b;\n"
                "fn main() {\n"
                f"{bad}"
                f"    let r = fz_b::combine({s['m_k']});\n"
                "    print(r);\n"
                "}\n"
            )

        ma.write_text(render_a(state))
        mb.write_text(render_b(state))
        mm.write_text(render_m(state))

        steps = [("fz_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr))]
        for step_idx in range(15):
            # Snapshot next mutation deterministically.
            choice = rng.randrange(8)
            if choice == 0:
                state["a_k"] += 1; state["a_err"] = 0
                snap = dict(state)
                mut = (lambda s=snap: write_atom(ma, render_a(s)))
            elif choice == 1:
                state["b_k"] += 1; state["b_err"] = 0
                snap = dict(state)
                mut = (lambda s=snap: write_atom(mb, render_b(s)))
            elif choice == 2:
                state["m_k"] += 1; state["m_err"] = 0
                snap = dict(state)
                mut = (lambda s=snap: write_atom(mm, render_m(s)))
            elif choice == 3:
                state["a_err"] = 1 - state["a_err"]
                snap = dict(state)
                mut = (lambda s=snap: write_atom(ma, render_a(s)))
            elif choice == 4:
                state["b_err"] = 1 - state["b_err"]
                snap = dict(state)
                mut = (lambda s=snap: write_atom(mb, render_b(s)))
            elif choice == 5:
                state["m_err"] = 1 - state["m_err"]
                snap = dict(state)
                mut = (lambda s=snap: write_atom(mm, render_m(s)))
            elif choice == 6:
                state["a_extra"] = not state["a_extra"]
                snap = dict(state)
                mut = (lambda s=snap: write_atom(ma, render_a(s)))
            else:
                state["b_extra"] = not state["b_extra"]
                snap = dict(state)
                mut = (lambda s=snap: write_atom(mb, render_b(s)))
            expect_ok = (state["a_err"] == 0 and state["b_err"] == 0 and state["m_err"] == 0)
            steps.append((
                f"fz_step_{step_idx}",
                mut,
                (lambda one, st, ok=expect_ok: self.assertEqual(one.returncode == 0, ok, one.stderr)),
            ))
        self._run_watch_sequence(mm, [COMPILER, mm, "--stdlib", STDLIB, "--jobs", "2", "-O0"], steps)

    def test_watch_batchB_zero_copy_wasm_rotating_admission_and_relocs(self):
        """Batch B: parallel zero-copy watch_wasm hits, string/fixup relocations, and
        incremental replay-build Wasm admission across rotating edits (>= 64 functions)."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        ma = self.work / "wb_a.goose"
        mb = self.work / "wb_b.goose"
        mm = self.work / "wb_m.goose"

        def render_a(k: int, tag: str) -> str:
            lines = ["namespace wb_a;\n"]
            for i in range(36):
                if i == 0:
                    lines.append(
                        f'fn fa_0(x: i64) -> i64 {{ let s = "{tag}"; return x + {k} + s.len; }}\n'
                    )
                else:
                    lines.append(
                        f'fn fa_{i}(x: i64) -> i64 {{ var a: i64[>..] = [x, {i}]; a.push(x + {i}); let t = "a_{i}"; return a[0] + a[2] + t.len; }}\n'
                    )
            lines.append("fn sum_a(x: i64) -> i64 {\n    var acc: i64 = 0;\n")
            for i in range(36):
                lines.append(f"    acc += fa_{i}(x + {i});\n")
            lines.append("    return acc;\n}\n")
            return "".join(lines)

        def render_b(k: int, extra_ref: bool) -> str:
            lines = ["namespace wb_b;\n"]
            for i in range(36):
                if i == 0:
                    if extra_ref:
                        lines.append(
                            f"fn fb_0(x: i64) -> i64 {{ var xs: i64[>..] = [x, {k}]; let r: i64& = xs[1]; let v = r + 1; xs.push(v); return xs[0] + xs[2]; }}\n"
                        )
                    else:
                        lines.append(f"fn fb_0(x: i64) -> i64 {{ return x + {k}; }}\n")
                else:
                    lines.append(
                        f'fn fb_{i}(x: i64) -> i64 {{ let t = "b_{i}"; return x * 2 + {i} + t.len; }}\n'
                    )
            lines.append("fn sum_b(x: i64) -> i64 {\n    var acc: i64 = 0;\n")
            for i in range(36):
                lines.append(f"    acc += fb_{i}(x + {i});\n")
            lines.append("    return acc;\n}\n")
            return "".join(lines)

        def render_m(k: int) -> str:
            return (
                "import wb_a;\nimport wb_b;\n"
                f"fn main() {{ print(wb_a::sum_a({k}) + wb_b::sum_b({k})); }}\n"
            )

        ma.write_text(render_a(1, "alpha"))
        mb.write_text(render_b(2, False))
        mm.write_text(render_m(3))

        self._run_watch_sequence(
            mm,
            [COMPILER, mm, "--stdlib", STDLIB, "--jobs", "4", "-O0"],
            [
                ("wb_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                ("wb_edit_m1",
                 lambda: write_atom(mm, render_m(4)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 70))),
                # Edit wb_a with a longer string literal (shifts data-segment fixups across cached bodies).
                ("wb_edit_a_reloc",
                 lambda: write_atom(ma, render_a(9, "alpha_much_longer_data_segment_tag")),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 37))),
                # Structural edit to wb_b (allocates/borrows a growable array); newly admitted wb_a hits!
                ("wb_edit_b_struct",
                 lambda: write_atom(mb, render_b(11, True)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 37))),
                # Rotate back to wb_m: newly emitted bodies from BOTH wb_a & wb_b MUST have been incrementally admitted!
                ("wb_rotate_back_m",
                 lambda: write_atom(mm, render_m(12)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 73))),
                # Revert wb_a string length back (tests fixup width shrink).
                ("wb_edit_a_shrink",
                 lambda: write_atom(ma, render_a(1, "x")),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertGreaterEqual(st["reused_wasm_bodies"], 37))),
            ],
        )

    def test_watch_batchB_lifetime_fp_cache_invalidation_and_resident_isl(self):
        """Batch B: watch_lfp (mode 4), watch_lisl_fp (mode 5), and zero-copy resident .isl
        must invalidate cleanly when a callee changes inertness/aliasing or introduces a lifetime error."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        lh = self.work / "bl_h.goose"
        lu = self.work / "bl_u.goose"
        lm = self.work / "bl_m.goose"

        def render_h(shrink_arg: bool) -> str:
            if shrink_arg:
                return (
                    "namespace bl_h;\n"
                    "fn touch(xs: i64[>..]& , x: i64) -> i64 { xs.clear(); xs.push(x); return xs.len; }\n"
                )
            return (
                "namespace bl_h;\n"
                "fn touch(xs: i64[>..]& , x: i64) -> i64 { return xs.len + x; }\n"
            )

        def render_u() -> str:
            lines = ["namespace bl_u;\nimport bl_h;\n"]
            for i in range(40):
                lines.append(
                    f"fn helper_{i}(v: i64) -> i64 {{ var a: i64[>..] = [v, {i}]; return bl_h::touch(a, {i}) + a[0]; }}\n"
                )
            lines.append("fn sum_u(v: i64) -> i64 {\n    var acc: i64 = 0;\n")
            for i in range(40):
                lines.append(f"    acc += helper_{i}(v + {i});\n")
            lines.append("    return acc;\n}\n")
            return "".join(lines)

        def render_m(k: int, hold_across_touch: bool) -> str:
            if hold_across_touch:
                return (
                    "import bl_h;\nimport bl_u;\n"
                    "fn main() {\n"
                    f"    var xs: i64[>..] = [{k}, 2];\n"
                    "    let r: i64& = xs[0];\n"
                    f"    let n = bl_h::touch(xs, {k});\n"
                    "    print(r + n + bl_u::sum_u(1));\n"
                    "}\n"
                )
            return (
                "import bl_h;\nimport bl_u;\n"
                "fn main() {\n"
                f"    var xs: i64[>..] = [{k}, 2];\n"
                f"    let n = bl_h::touch(xs, {k});\n"
                "    print(xs[0] + n + bl_u::sum_u(1));\n"
                "}\n"
            )

        lh.write_text(render_h(False))
        lu.write_text(render_u())
        lm.write_text(render_m(1, True))

        self._run_watch_sequence(
            lm,
            [COMPILER, lm, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            [
                # Prime: touch() does NOT grow xs, so holding r across touch() is valid!
                ("bl_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Scalar edit: hits .life cache & watch_lfp.
                ("bl_scalar_hit",
                 lambda: write_atom(lm, render_m(5, True)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertTrue(st["life_cache_hit"]))),
                # Structural edit to bl_h: touch() now calls xs.push(x), invalidating r in main()!
                ("bl_callee_grow_err",
                 lambda: write_atom(lh, render_h(True)),
                 lambda one, st: self.assertNotEqual(one.returncode, 0)),
                # Fix main() not to hold r across touch(): must succeed via resident .isl + delta!
                ("bl_fix_main",
                 lambda: write_atom(lm, render_m(7, False)),
                 lambda one, st: self.assertEqual(one.returncode, 0, one.stderr)),
                # Follow-up scalar edit after resident .isl delta update.
                ("bl_post_delta_scalar",
                 lambda: write_atom(lm, render_m(9, False)),
                 lambda one, st: (self.assertEqual(one.returncode, 0, one.stderr),
                                  self.assertTrue(st["life_cache_hit"]))),
            ],
        )

    def test_watch_batchC_per_path_compaction_never_wipes_long_session(self):
        """Batch C: 25 consecutive edits to one large module trigger watch_compact_modules +
        watch_chk_remap_modules without ever wiping unchanged modules, SCCs, specs, or Wasm cache."""
        def write_atom(path: Path, text: str):
            tmp = path.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        keep = self.work / "lc_keep.goose"
        big = self.work / "lc_big.goose"
        main = self.work / "lc_main.goose"

        keep_lines = [
            "namespace lc_keep;\n",
            "struct Pair<T> { a: T, b: T }\n",
            "fn make_pair<T>(x: T, y: T) -> Pair<T> { return Pair<T> { a: x, b: y }; }\n",
            "recursive fn ev(n: i64) -> i64 { if n <= 0 { return 1; } return od(n - 1); }\n",
            "recursive fn od(n: i64) -> i64 { if n <= 0 { return 0; } return ev(n - 1); }\n",
        ]
        for i in range(62):
            keep_lines.append(
                f'fn k_{i}(x: i64) -> i64 {{ let t = "keep_{i}"; return x + {i} + t.len; }}\n'
            )
        keep_lines.append("fn sum_keep(x: i64) -> i64 {\n    let p = make_pair<i64>(x, x + 1);\n    var acc = p.a + p.b + ev(4);\n")
        for i in range(62):
            keep_lines.append(f"    acc += k_{i}(x + {i});\n")
        keep_lines.append("    return acc;\n}\n")
        keep.write_text("".join(keep_lines))

        pad_comment = "// " + ("x" * 90) + "\n"
        pad_block = pad_comment * 600  # ~56 KiB per edit; 25 edits > 1.4 MiB + > 22 modules

        def render_big(k: int) -> str:
            return (
                "namespace lc_big;\n"
                + pad_block
                + f'fn big_val(x: i64) -> i64 {{ let s = "iter_{k}"; return x + {k} + s.len; }}\n'
            )

        big.write_text(render_big(0))
        main.write_text(
            "import lc_keep;\nimport lc_big;\n"
            "fn main() { print(lc_keep::sum_keep(3) + lc_big::big_val(5)); }\n"
        )

        steps = [("lc_prime", None, lambda one, st: self.assertEqual(one.returncode, 0, one.stderr))]
        for i in range(1, 26):
            steps.append((
                f"lc_edit_{i}",
                (lambda k=i: write_atom(big, render_big(k))),
                lambda one, st: (
                    self.assertEqual(one.returncode, 0, one.stderr),
                    self.assertGreaterEqual(st["reused_parse_modules"], 2),
                    self.assertGreaterEqual(st["reused_typed_bodies"], 65),
                    self.assertGreaterEqual(st["reused_wasm_bodies"], 65),
                ),
            ))
        self._run_watch_sequence(
            main,
            [COMPILER, main, "--stdlib", STDLIB, "--jobs", "2", "-O0"],
            steps,
        )

    def test_aot_target_reuses_cache_dir_intermediate_wasm(self):
        """Batch C: --target aot-x64 with --cache-dir stores and reuses intermediate Wasm
        (sharing the cache key with --target wasm-direct) and cleans up temporary .goose.wasm."""
        src = self.work / "aot_prog.goose"
        src.write_text("fn main() { print(40 + 2); }\n")
        cdir = self.work / "aot_cache"
        out1 = self.work / "prog1.bin"
        out2 = self.work / "prog2.bin"
        out_wasm = self.work / "prog.wasm"
        out3 = self.work / "prog3.bin"
        s1 = self.work / "s1.json"
        s2 = self.work / "s2.json"
        s3 = self.work / "s3.json"
        s4 = self.work / "s4.json"
        log_file = self.work / "mock_aot.log"

        mock_aot = self.work / "mock_wtime_aot.sh"
        mock_aot.write_text(
            "#!/bin/sh\n"
            "set -e\n"
            f'echo "$@" >> "{log_file}"\n'
            'backend=""\n'
            'in_file=""\n'
            'out_file=""\n'
            'while [ $# -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    --backend) backend="$2"; shift 2 ;;\n'
            '    --jobs) shift 2 ;;\n'
            '    --baseline|--opt-size) shift 1 ;;\n'
            '    -o) out_file="$2"; shift 2 ;;\n'
            '    *) in_file="$1"; shift 1 ;;\n'
            '  esac\n'
            'done\n'
            'test "$backend" = "x64"\n'
            'cp "$in_file" "$out_file"\n'
        )
        os.chmod(mock_aot, 0o755)
        env = dict(os.environ)
        env["WTIME_AOT_BIN"] = str(mock_aot)

        r1 = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64",
             "--cache-dir", str(cdir), "--wasm-stats", str(s1), "-o", str(out1)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(r1.returncode, 0, r1.stderr)
        st1 = json.loads(s1.read_text())
        self.assertFalse(st1["cache_hit"])
        self.assertTrue(st1["cache_complete"])
        self.assertFalse(Path(str(out1) + ".goose.wasm").exists())

        r2 = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64",
             "--cache-dir", str(cdir), "--wasm-stats", str(s2), "-o", str(out2)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(r2.returncode, 0, r2.stderr)
        st2 = json.loads(s2.read_text())
        self.assertTrue(st2["cache_hit"])
        self.assertEqual(out1.read_bytes(), out2.read_bytes())
        self.assertFalse(Path(str(out2) + ".goose.wasm").exists())

        # Cross-target share: --target wasm-direct hits the exact Wasm cached by --target aot-x64!
        r3 = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "wasm-direct",
             "--cache-dir", str(cdir), "--wasm-stats", str(s3), "-o", str(out_wasm)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(r3.returncode, 0, r3.stderr)
        st3 = json.loads(s3.read_text())
        self.assertTrue(st3["cache_hit"])
        self.assertEqual(out1.read_bytes(), out_wasm.read_bytes())

        # Source edit invalidates cleanly.
        src.write_text("fn main() { print(99); }\n")
        r4 = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64",
             "--cache-dir", str(cdir), "--wasm-stats", str(s4), "-o", str(out3)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(r4.returncode, 0, r4.stderr)
        st4 = json.loads(s4.read_text())
        self.assertFalse(st4["cache_hit"])
        self.assertNotEqual(out1.read_bytes(), out3.read_bytes())
        # r1 cold (call 1), r2 warm AOT ELF cache hit (no call), r4 edited (call 2).
        self.assertEqual(len(log_file.read_text().strip().splitlines()), 2)

        # Updating the wtime-aot tool binary invalidates the cached AOT ELF.
        mock_aot.write_text(mock_aot.read_text() + "# v2\n")
        out4 = self.work / "prog4.bin"
        r5 = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64",
             "--cache-dir", str(cdir), "-o", str(out4)],
            capture_output=True, text=True, env=env,
        )
        self.assertEqual(r5.returncode, 0, r5.stderr)
        self.assertEqual(len(log_file.read_text().strip().splitlines()), 3)

    def test_wtime_aot_elf_opt_levels_and_cache(self):
        """wtime-aot emits executable x64 (-O0/--baseline, -O1/--opt-size, -O2) and AArch64 ELFs with aot-elf caching."""
        aot_bin = (
            Path(os.environ["WTIME_AOT_BIN"]) if os.environ.get("WTIME_AOT_BIN")
            else (Path(shutil.which("wtime-aot")) if shutil.which("wtime-aot")
                  else ROOT.parent / "wtime/build/wtime-aot")
        )
        if not aot_bin.is_file():
            self.skipTest("wtime-aot binary not installed")
        src = self.work / "aot_opt.goose"
        src.write_text("fn helper(x: i64) -> i64 { return x * 2; }\nfn main() { print(helper(21)); }\n")
        cdir = self.work / "aot_cache"
        env = dict(os.environ)
        env["WTIME_AOT_BIN"] = str(aot_bin)

        for opt in ("-O0", "-O1", "-O2"):
            out = self.work / f"aot_x64_{opt[1:]}"
            r = subprocess.run(
                [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64", opt,
                 "--cache-dir", str(cdir), "-o", str(out)],
                capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse(Path(str(out) + ".goose.wasm").exists())
            run_out = subprocess.check_output([str(out)], stdin=subprocess.DEVNULL, text=True)
            self.assertEqual(run_out.strip(), "42")

        # Edit 1 function and rebuild with warm cache directory.
        src.write_text("fn helper(x: i64) -> i64 { return x * 3; }\nfn main() { print(helper(21)); }\n")
        out_ed = self.work / "aot_x64_ed"
        r_ed = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-x64", "-O2",
             "--cache-dir", str(cdir), "-o", str(out_ed)],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
        )
        self.assertEqual(r_ed.returncode, 0, r_ed.stderr)
        self.assertEqual(subprocess.check_output([str(out_ed)], stdin=subprocess.DEVNULL, text=True).strip(), "63")
        self.assertTrue((cdir / "aot-elf").is_dir())

        # Cross-compile AArch64 ELF64 header check.
        arm_out = self.work / "aot_a64"
        r_arm = subprocess.run(
            [COMPILER, str(src), "--stdlib", STDLIB, "--target", "aot-aarch64", "-O0", "-o", str(arm_out)],
            capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
        )
        self.assertEqual(r_arm.returncode, 0, r_arm.stderr)
        hdr = arm_out.read_bytes()[:20]
        self.assertEqual(hdr[:4], b"\x7fELF")
        self.assertEqual(hdr[18:20], b"\xb7\x00")

    def test_split_units_ignore_comment_size_boundaries(self):
        src = self.work / "main.goose"
        program = "".join(f"fn add{i}(x:i64) -> i64 {{ return x + {i}; }}\n" for i in range(600))
        program += "fn main() { var x:i64 = 0;\n"
        program += "".join(f"x = add{i}(x);\n" for i in range(600)) + "print(x); }\n//"
        for level in ("-O0", "-O2"):
            reference = None
            for size, jobs in ((47999, "1"), (48001, "4"), (96001, "1")):
                src.write_text(program.ljust(size, "x"))
                units = self.work / f"split-{level}-{size}"
                result = self.run_goose(src, level, "--jobs", jobs, "--target", "c",
                                        "--c-split-dir", units, "--c-units", "8")
                self.assertEqual(result.returncode, 0, result.stderr)
                files = {path.name: path.read_bytes() for path in units.iterdir()}
                if reference is None:
                    reference = files
                self.assertEqual(files.keys(), reference.keys())
                for name in files:
                    self.assertEqual(files[name], reference[name], (level, size, name))

    def test_c_split_dir_determinism_and_object_cache(self):
        """--c-split-dir emits --jobs-invariant units with stable IDs across edits and populates c-obj/."""
        helper_a = self.work / "split_a.goose"
        helper_b = self.work / "split_b.goose"
        main_src = self.work / "split_main.goose"
        helper_a.write_text(
            "struct Point { x: i64, y: i64 }\n"
            "fn eq_points(a: Point, b: Point) -> bool { return a == b; }\n"
            "fn fmt_point(a: Point) { print(a); }\n"
            "fn alpha(n: i64) -> i64 { return n + 10; }\n"
        )
        helper_b.write_text(
            "fn beta(n: i64) -> i64 { return n * 3; }\n"
            "fn gamma(n: i64) -> i64 { return beta(n) + 1; }\n"
        )
        main_src.write_text(
            "import split_a;\n"
            "import split_b;\n"
            "fn main() {\n"
            "    let p = Point { x: 1, y: 2 };\n"
            "    let q = Point { x: 1, y: 2 };\n"
            "    print(alpha(gamma(5)));\n"
            "    if eq_points(p, q) { fmt_point(p); }\n"
            "}\n"
        )

        # 1. --jobs 1 vs --jobs 4 bit-exact split output.
        s_j1 = self.work / "split_j1"
        s_j4 = self.work / "split_j4"
        for jobs, out_dir in (("1", s_j1), ("4", s_j4)):
            r = subprocess.run(
                [COMPILER, "--jobs", jobs, "--stdlib", STDLIB, "--target", "c",
                 "--c-split-dir", str(out_dir), "--c-units", "8", "-O0", str(main_src)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
        files_j1 = sorted(p.name for p in s_j1.iterdir() if p.is_file())
        files_j4 = sorted(p.name for p in s_j4.iterdir() if p.is_file())
        self.assertEqual(files_j1, files_j4)
        self.assertIn("runtime.c", files_j1)
        self.assertIn("unit-entry.c", files_j1)
        self.assertIn("manifest.txt", files_j1)
        for name in files_j1:
            self.assertEqual((s_j1 / name).read_bytes(), (s_j4 / name).read_bytes(), f"mismatch in {name}")

        # 2. 1-fn edit in split_b.goose leaves unchanged buckets + runtime bit-exact.
        helper_b.write_text(
            "fn beta(n: i64) -> i64 { return n * 4; }\n"
            "fn gamma(n: i64) -> i64 { return beta(n) + 1; }\n"
        )
        s_ed = self.work / "split_ed"
        r_ed = subprocess.run(
            [COMPILER, "--jobs", "4", "--stdlib", STDLIB, "--target", "c",
             "--c-split-dir", str(s_ed), "--c-units", "8", "-O0", str(main_src)],
            capture_output=True, text=True, stdin=subprocess.DEVNULL,
        )
        self.assertEqual(r_ed.returncode, 0, r_ed.stderr)
        unit_files = [n for n in files_j1 if n.startswith("unit-")]
        unchanged = sum(1 for n in unit_files if (s_j1 / n).read_bytes() == (s_ed / n).read_bytes())
        self.assertGreaterEqual(unchanged, max(1, len(unit_files) - 1), f"expected stable units: {unit_files}")
        self.assertEqual((s_j1 / "runtime.c").read_bytes(), (s_ed / "runtime.c").read_bytes())

        # 3. --target c --run --cache-dir populates c-obj/ and executes accurately (cold + warm).
        cdir = self.work / "split_run_cache"
        for _ in range(2):
            rr = subprocess.run(
                [COMPILER, "--jobs", "4", "--stdlib", STDLIB, "--target", "c", "--run",
                 "--cache-dir", str(cdir), "-O2", str(main_src)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(rr.returncode, 0, rr.stderr)
            self.assertEqual(rr.stdout.strip().splitlines(), ["31", "Point { 1, 2 }"])
        self.assertTrue((cdir / "c-obj").is_dir())
        self.assertGreater(len(list((cdir / "c-obj").glob("*.o"))), 0)

        # 4. scripts/goose_wasm.py --backend native --c-split populates c-obj/ and hits warm cache.
        gw_bin = self.work / "gw_split_bin"
        gw_cache = self.work / "gw_split_cache"
        gw_stats1 = self.work / "gw_s1.json"
        gw_stats2 = self.work / "gw_s2.json"
        for st_path in (gw_stats1, gw_stats2):
            rg = subprocess.run(
                [sys.executable, str(ROOT / "scripts/goose_wasm.py"), "build", str(main_src),
                 "--backend", "native", "--c-split", "--jobs", "4",
                 "--goose", COMPILER, "--stdlib", STDLIB,
                 "--cache-dir", str(gw_cache), "--stats", str(st_path), "-o", str(gw_bin)],
                capture_output=True, text=True, stdin=subprocess.DEVNULL,
            )
            self.assertEqual(rg.returncode, 0, rg.stderr)
            out_g = subprocess.check_output([str(gw_bin)], text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(out_g.strip().splitlines(), ["31", "Point { 1, 2 }"])
        s2 = json.loads(gw_stats2.read_text())
        self.assertEqual(s2.get("split_mode"), "c-obj")
        self.assertEqual(s2.get("c_obj_misses"), 0)
        self.assertGreater(s2.get("c_obj_hits", 0), 0)

    def test_watch_session_inplace_soundness_and_bit_exactness(self):
        """Persistent WatchSession stays SHA-256 bit-exact across edits, shifts, src_line, reachability, globals, and error rollbacks."""
        mod_a = self.work / "ws_a.goose"
        mod_b = self.work / "ws_b.goose"
        main_src = self.work / "ws_main.goose"
        base_a = (
            "var g_const: i64 = 10;\n"
            "fn helper_only(x: i64) -> i64 { return x + 7; }\n"
            "fn work_a(x: i64) -> i64 { return helper_only(x) + g_const; }\n"
            "fn line_after() -> i64 { return src_line(); }\n"
        )
        base_b = (
            "fn work_b(x: i64) -> i64 { return x * 2; }\n"
            "fn borrow_no_new_local(a: i64[>..]& ) -> i64 { let r: const i64& = a[0]; return r; }\n"
        )
        main_src.write_text(
            "import ws_a;\n"
            "import ws_b;\n"
            "fn main() { var v: i64[>..] = [7, 8]; print(work_a(3) + work_b(4) + borrow_no_new_local(v) + line_after()); }\n"
        )
        mod_a.write_text(base_a)
        mod_b.write_text(base_b)
        out_w = self.work / "ws_watch.wasm"
        out_c = self.work / "ws_cold.wasm"
        cdir = self.work / "ws_cache"

        proc = subprocess.Popen(
            [COMPILER, str(main_src), "--stdlib", STDLIB, "--watch", "--reachable-program",
             "--cache-dir", str(cdir), "-O0", "-o", str(out_w)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            def wait_ready():
                buf = []
                while True:
                    line = proc.stderr.readline()
                    if not line:
                        raise AssertionError("watch exited early: " + "".join(buf))
                    buf.append(line)
                    if "watching for changes" in line:
                        return "".join(buf)

            def save_atomic(path, text):
                tmp = path.with_suffix(".goose.tmp")
                tmp.write_text(text)
                os.replace(tmp, path)
                return wait_ready()

            def assert_bit_exact(tag):
                rc = subprocess.run(
                    [COMPILER, str(main_src), "--stdlib", STDLIB, "--reachable-program",
                     "-O0", "-o", str(out_c)],
                    capture_output=True, text=True, stdin=subprocess.DEVNULL,
                )
                self.assertEqual(rc.returncode, 0, f"{tag}: {rc.stderr}")
                self.assertEqual(out_w.read_bytes(), out_c.read_bytes(), f"{tag}: watch != cold SHA-256")

            wait_ready()
            assert_bit_exact("cold")

            # 1. Scalar same-line edit
            save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "var k: i64 = 2; k += 1; return helper_only(x) + g_const + k;"))
            assert_bit_exact("scalar_sameline")

            # 2. Multi-line edit ABOVE a function calling src_line() -> must keep src_line() bit-exact!
            save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "\n    var k: i64 = 4;\n    return helper_only(x) + g_const + k;\n"))
            assert_bit_exact("multiline_src_line")

            # 3. Structural growable array edit -> invalid borrow-across-pop error -> clean fix rollback!
            save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "var a: i64[>..<] = [1, 2]; a.push(3); a.pop(); return helper_only(x) + g_const + a[0];"))
            assert_bit_exact("structural_ok")
            bad_life = base_a.replace("return helper_only(x) + g_const;", "var a: i64[>..<] = [1, 2]; let r: i64& = a[0]; a.pop(); return helper_only(x) + r;")
            err_life = save_atomic(mod_a, bad_life)
            self.assertIn("error:", err_life, "dangling ref after pop must be diagnosed")
            save_atomic(mod_a, base_a)
            assert_bit_exact("after_life_rollback")

            # 4. Syntax error -> type error -> fix -> rotate to mod_b!
            err_syn = save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "let broken = ; return x;"))
            self.assertIn("error:", err_syn)
            err_ty = save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "let wrong: i64 = \"str\"; return wrong;"))
            self.assertIn("error:", err_ty)
            save_atomic(mod_a, base_a)
            assert_bit_exact("after_err_fix")
            save_atomic(mod_b, base_b.replace("return x * 2;", "return x * 5;"))
            assert_bit_exact("rotate_mod_b")

            # 4b. Zero-new-local structural lifetime violation (must NOT hit stale watch_lfp!)
            err_znl = save_atomic(mod_b, base_b.replace("let r: const i64& = a[0]; return r;", "let r: const i64& = a[0]; a.pop(); return r;"))
            self.assertIn("error:", err_znl, "zero-new-local dangling ref after pop must be diagnosed")
            save_atomic(mod_b, base_b)
            assert_bit_exact("after_znl_rollback")

            # 5. Delete the ONLY call to helper_only under --reachable-program -> reachability guard must match cold!
            save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "return x + g_const;"))
            assert_bit_exact("removed_sole_callee")

            # 6. Mutate previously unwritten literal-initialized global `g_const` -> opt-fact guard must match cold!
            save_atomic(mod_a, base_a.replace("return helper_only(x) + g_const;", "g_const = 99; return helper_only(x) + g_const;"))
            assert_bit_exact("mutated_literal_global")
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux filesystem notifications")
    def test_watch_adds_and_removes_header_publication(self):
        fixture = ROOT / "tests/fixtures/contracts/upstream-differential/harvest/prefix_resolution/a42eb0276e.goose"
        publishes = fixture.read_text()
        plain = publishes.replace(
            "values=create() { print(7); 7 };",
            "values.clear(); values.push(7); values.push(8); values.push(9); print(7);",
        )
        self.assertNotEqual(plain, publishes)
        entry = self.work / "main.goose"
        entry.write_text(plain)
        cold = self.work / "cold.wasm"
        watched = self.work / "watched.wasm"
        args = [COMPILER, entry, "--stdlib", STDLIB, "--wasm-memory64", "-O0", "--jobs", "4"]

        with subprocess.Popen([*args, "--watch", "--cache-dir", self.cache, "-o", watched],
                              cwd=self.work, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE) as watcher:
            messages = queue.Queue()

            def read_stderr():
                for line in watcher.stderr:
                    messages.put(line)
                messages.put(None)

            reader = threading.Thread(target=read_stderr, daemon=True)
            reader.start()
            try:
                for source in (plain, publishes, plain, publishes):
                    if entry.read_text() != source:
                        edited = entry.with_suffix(".tmp")
                        edited.write_text(source)
                        edited.replace(entry)
                    diagnostics = bytearray()
                    while True:
                        line = messages.get(timeout=30)
                        self.assertIsNotNone(line, diagnostics.decode())
                        if line == b"goosew: watching for changes\n":
                            break
                        diagnostics.extend(line)
                    result = subprocess.run([*args, "-o", cold], cwd=self.work, capture_output=True)
                    self.assertEqual((result.returncode, result.stderr), (0, bytes(diagnostics)))
                    self.assertEqual(watched.read_bytes(), cold.read_bytes())
            finally:
                watcher.terminate()
                watcher.wait(timeout=10)
                reader.join(timeout=5)

    def test_watch_hot_splice_soundness_and_bit_exactness(self):
        """Batch 1B: CgWatchImage pwrite/writev hot-splice, CG_ENC_LINE, external default lines,
        resource first_fn order-invariance, file rotation commits, and cached stats line numbers."""
        mod_a = self.work / "hs_a.goose"
        mod_b = self.work / "hs_b.goose"
        main_src = self.work / "hs_main.goose"
        base_a = (
            "fn above_struct(x: i64) -> i64 { return x + 1; }\n"
            "struct Box { arr: u32[4] = [0; 4], tag: i64 = 0 }\n"
            "fn first_str(x: i64) -> const u8[:] { if x == 0 { return \"shared_alpha\"; } return \"shared_beta\"; }\n"
            "fn edit_a(x: i64) -> i64 { return x + 1; }\n"
            "fn edit_b(x: i64) -> i64 { return x + 2; }\n"
            "fn below_with_box(x: i64) -> i64 { assert(x >= 0); var b = Box {..}; return b.tag + x; }\n"
            "fn second_str(x: i64) -> const u8[:] { if x == 0 { return \"shared_alpha\"; } return \"shared_gamma\"; }\n"
        )
        base_b = (
            "fn helper_b(x: i64) -> i64 { assert(x >= 0); return x * 3; }\n"
        )
        main_src.write_text(
            "import hs_a;\n"
            "import hs_b;\n"
            "fn main() {\n"
            "    let s1 = first_str(0); let s2 = second_str(1);\n"
            "    print(above_struct(1) + edit_a(2) + edit_b(3) + below_with_box(4) + helper_b(5) + s1.len + s2.len);\n"
            "}\n"
        )
        mod_a.write_text(base_a)
        mod_b.write_text(base_b)
        out_w = self.work / "hs_watch.wasm"
        out_c = self.work / "hs_cold.wasm"
        st_w = self.work / "hs_watch.stats.json"
        st_c = self.work / "hs_cold.stats.json"
        cdir = self.work / "hs_cache"

        proc = subprocess.Popen(
            [COMPILER, str(main_src), "--stdlib", STDLIB, "--watch",
             "--cache-dir", str(cdir), "-O0", "-o", str(out_w), "--wasm-stats", str(st_w)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            def wait_ready():
                buf = []
                while True:
                    line = proc.stderr.readline()
                    if not line:
                        raise AssertionError("watch exited early: " + "".join(buf))
                    buf.append(line)
                    if "watching for changes" in line:
                        return "".join(buf)

            def save_atomic(path, text):
                tmp = path.with_suffix(".goose.tmp")
                tmp.write_text(text)
                os.replace(tmp, path)
                return wait_ready()

            def assert_bit_exact(tag, check_stats=True):
                rc = subprocess.run(
                    [COMPILER, str(main_src), "--stdlib", STDLIB, "-O0",
                     "-o", str(out_c), "--wasm-stats", str(st_c)],
                    capture_output=True, text=True, stdin=subprocess.DEVNULL,
                )
                self.assertEqual(rc.returncode, 0, f"{tag}: {rc.stderr}")
                self.assertEqual(out_w.read_bytes(), out_c.read_bytes(), f"{tag}: watch != cold SHA-256")
                if check_stats:
                    jw = json.loads(st_w.read_text())
                    jc = json.loads(st_c.read_text())
                    self.assertEqual(jw["module_bytes"], jc["module_bytes"], f"{tag}: module_bytes mismatch")
                    w_lines = {(e["name"], e["source"]): e["line"] for e in jw["function_names"]}
                    c_lines = {(e["name"], e["source"]): e["line"] for e in jc["function_names"]}
                    self.assertEqual(w_lines, c_lines, f"{tag}: stats function_names lines mismatch")

            wait_ready()
            assert_bit_exact("baseline")

            # 1. Same-length pwrite on edit_a, then revert edit_a & pwrite edit_b (tests last_spliced restore!)
            save_atomic(mod_a, base_a.replace("fn edit_a(x: i64) -> i64 { return x + 1; }",
                                              "fn edit_a(x: i64) -> i64 { return x + 9; }"))
            assert_bit_exact("pwrite_edit_a")
            save_atomic(mod_a, base_a.replace("fn edit_b(x: i64) -> i64 { return x + 2; }",
                                              "fn edit_b(x: i64) -> i64 { return x + 8; }"))
            assert_bit_exact("pwrite_switch_to_edit_b")

            # 2. Size-growing writev, then shrink back to baseline size
            save_atomic(mod_a, base_a.replace("fn edit_a(x: i64) -> i64 { return x + 1; }",
                                              "fn edit_a(x: i64) -> i64 { var s: i64 = x + 100; s += x * 3; return s + 7; }"))
            assert_bit_exact("writev_grow")
            save_atomic(mod_a, base_a.replace("fn edit_a(x: i64) -> i64 { return x + 1; }",
                                              "fn edit_a(x: i64) -> i64 { return x + 5; }"))
            assert_bit_exact("writev_shrink_back")

            # 3. Multiline edit BELOW `struct Box` (line 2) & ABOVE `below_with_box` (line 6):
            #    CG_ENC_LINE must shift assert() inside below_with_box WITHOUT shifting Box's [0; 4] on line 2!
            save_atomic(mod_a, base_a.replace("fn edit_a(x: i64) -> i64 { return x + 1; }",
                                              "fn edit_a(x: i64) -> i64 {\n    return x + 1;\n}"))
            assert_bit_exact("multiline_below_struct_box")

            # 4. Multiline edit ABOVE `struct Box` (shifts line 2 -> line 4 -> ext_line guard must keep bit-exact!)
            save_atomic(mod_a, base_a.replace("fn above_struct(x: i64) -> i64 { return x + 1; }",
                                              "fn above_struct(x: i64) -> i64 {\n    return x + 1;\n}"))
            assert_bit_exact("multiline_above_struct_box")

            # 5. Remove FIRST occurrence of shared string literal (Condition 2: first_fn == idx -> bailout)
            save_atomic(mod_a, base_a.replace("return \"shared_alpha\"; } return \"shared_beta\";",
                                              "return \"shared_beta\"; } return \"shared_beta\";"))
            assert_bit_exact("remove_first_shared_str")

            # 6. Move shared_gamma EARLIER than second_str (Condition 3: first_fn >= idx -> bailout)
            save_atomic(mod_a, base_a.replace("return \"shared_alpha\"; } return \"shared_beta\";",
                                              "return \"shared_gamma\"; } return \"shared_beta\";"))
            assert_bit_exact("move_shared_str_earlier")

            # 7. Brand-new string literal in mod_a, then rotate to mod_b (commit fallback!) and hot-splice mod_b!
            new_a = base_a.replace("return \"shared_beta\";", "return \"brand_new_literal_12345\";")
            save_atomic(mod_a, new_a)
            assert_bit_exact("brand_new_str_mod_a")
            save_atomic(mod_b, base_b.replace("return x * 3;", "return x * 7;"))
            assert_bit_exact("rotate_to_mod_b_after_fallback")
            save_atomic(mod_b, base_b.replace("return x * 3;", "\n    var t: i64 = x * 7;\n    return t + 1;\n"))
            assert_bit_exact("mod_b_multiline_grow")
            # Rotate back to mod_a (commits mod_b's size-growing splice into cg_ws_wasm!)
            save_atomic(mod_a, new_a.replace("fn edit_a(x: i64) -> i64 { return x + 1; }",
                                             "fn edit_a(x: i64) -> i64 { return x + 4; }"))
            assert_bit_exact("rotate_back_mod_a_after_grow_commit")
        finally:
            proc.terminate()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()

    def test_daemon_lifecycle_isolation_concurrency_and_bit_exactness(self):
        """Batch 1C: local Unix-socket resident daemon lifecycle, zero-change fast return,
        deleted-output recovery, hot-splice bit-exactness, diagnostic soundness, cwd/env isolation,
        concurrent flock auto-spawn, and binary-identity socket rotation."""
        if sys.platform != "linux":
            self.skipTest("Unix-socket daemon tests target Linux")
        import concurrent.futures
        import shutil

        proj1 = self.work / "d_proj1"
        proj2 = self.work / "d_proj2"
        proj1.mkdir()
        proj2.mkdir()
        sock = self.work / "test_daemon.sock"

        mod_a = proj1 / "dm_a.goose"
        mod_b = proj1 / "dm_b.goose"
        main1 = proj1 / "dm_main.goose"
        base_a = (
            "fn f_a(x: i64) -> i64 { return x + 1; }\n"
            "fn f_b(x: i64) -> i64 { assert(x >= 0); return x + 2; }\n"
        )
        base_b = "fn helper_b(x: i64) -> i64 { return x * 3; }\n"
        main1.write_text(
            "import dm_a;\nimport dm_b;\n"
            "fn main() { print(f_a(1) + f_b(2) + helper_b(3)); }\n"
        )
        mod_a.write_text(base_a)
        mod_b.write_text(base_b)

        main2 = proj2 / "other.goose"
        main2.write_text("fn main() { print(42); }\n")

        out_d = proj1 / "out_d.wasm"
        out_c = proj1 / "out_c.wasm"
        st_d = proj1 / "stats_d.json"

        def run_cli(args, cwd=proj1, extra_env=None):
            env = {k: v for k, v in os.environ.items() if k not in ("GOOSEW_DAEMON", "GOOSEW_DAEMON_SOCK", "NO_COLOR", "CLICOLOR_FORCE")}
            env["GOOSEW_DAEMON_IDLE_SECS"] = "30"
            if extra_env:
                env.update(extra_env)
            return subprocess.run(
                [COMPILER, *args], cwd=str(cwd), env=env,
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )

        def assert_exact(tag):
            rc = run_cli([str(main1), "--stdlib", STDLIB, "--no-daemon", "-O0", "-o", str(out_c)])
            self.assertEqual(rc.returncode, 0, f"{tag} cold: {rc.stderr}")
            self.assertEqual(out_d.read_bytes(), out_c.read_bytes(), f"{tag}: daemon != cold SHA-256")

        try:
            # 1. Status when stopped -> rc 1
            st0 = run_cli(["--daemon-status", "--daemon-sock", str(sock)])
            self.assertEqual(st0.returncode, 1, st0.stdout + st0.stderr)

            # 2. Cold --daemon build auto-spawns server & produces bit-exact output
            r1 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r1.returncode, 0, r1.stderr)
            assert_exact("cold")
            st1 = run_cli(["--daemon-status", "--daemon-sock", str(sock)])
            self.assertEqual(st1.returncode, 0, st1.stdout + st1.stderr)
            self.assertIn("daemon running", st1.stdout)

            # 3. Zero-change second call returns 0 and preserves bit-exact output + stats
            r2 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r2.returncode, 0, r2.stderr)
            assert_exact("zero_change")
            self.assertGreater(json.loads(st_d.read_text())["module_bytes"], 0)

            # 4. External output deletion -> daemon detects missing output & regenerates bit-exact
            out_d.unlink()
            r3 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r3.returncode, 0, r3.stderr)
            assert_exact("after_unlink")

            # 5. Hot-splice same-line, multiline grow, and file rotation (all SHA-256 bit-exact)
            mod_a.write_text(base_a.replace("return x + 1;", "return x + 9;"))
            r4 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r4.returncode, 0, r4.stderr)
            assert_exact("sameline_splice")
            self.assertGreater(json.loads(st_d.read_text()).get("reused_wasm_bodies", 0), 0)

            mod_a.write_text(base_a.replace("return x + 1;", "\n    var t: i64 = x + 10;\n    return t + 3;\n"))
            r5 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r5.returncode, 0, r5.stderr)
            assert_exact("multiline_splice")

            mod_b.write_text(base_b.replace("return x * 3;", "return x * 7;"))
            r6 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                          "-O0", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r6.returncode, 0, r6.stderr)
            assert_exact("rotate_mod_b")

            # 6. Type error -> repeat without editing MUST still fail (no false 0-change pass!) -> fix
            mod_a.write_text(base_a.replace("return x + 1;", "let bad: i64 = \"oops\"; return bad;"))
            re1 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                           "-O0", "-o", str(out_d)], extra_env={"CLICOLOR_FORCE": "1"})
            self.assertEqual(re1.returncode, 1)
            self.assertIn("\x1b[", re1.stderr, "CLICOLOR_FORCE=1 should colorize daemon diagnostics")

            re2 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                           "-O0", "-o", str(out_d)], extra_env={"NO_COLOR": "1"})
            self.assertEqual(re2.returncode, 1, "repeated broken build must NOT falsely return 0")
            self.assertNotIn("\x1b[", re2.stderr, "NO_COLOR=1 must isolate env from prior CLICOLOR_FORCE=1")

            mod_a.write_text(base_a)
            mod_b.write_text(base_b)
            rfix = run_cli(["--daemon", "--daemon-sock", str(sock), str(main1), "--stdlib", STDLIB,
                            "-O0", "-o", str(out_d)])
            self.assertEqual(rfix.returncode, 0, rfix.stderr)
            assert_exact("after_error_fix")

            # 7. CWD isolation & GOOSEW_DAEMON=1 env activation on same explicit socket
            out2 = proj2 / "other.wasm"
            r_other = run_cli(["other.goose", "--stdlib", STDLIB, "-O0", "-o", "other.wasm"],
                              cwd=proj2, extra_env={"GOOSEW_DAEMON": "1", "GOOSEW_DAEMON_SOCK": str(sock)})
            self.assertEqual(r_other.returncode, 0, r_other.stderr)
            self.assertTrue(out2.is_file() and out2.stat().st_size > 0)

            # 8. Stop daemon & verify clean socket removal
            stp = run_cli(["--daemon-stop", "--daemon-sock", str(sock)])
            self.assertEqual(stp.returncode, 0, stp.stdout + stp.stderr)
            self.assertFalse(sock.exists(), "daemon socket should be unlinked after --daemon-stop")

            # 9. Concurrent 6-way cold auto-spawn race test
            sock_conc = self.work / "conc_daemon.sock"
            def one_client(i):
                return run_cli(["--daemon", "--daemon-sock", str(sock_conc), str(main1),
                                "--stdlib", STDLIB, "-O0", "-o", str(proj1 / f"conc_{i}.wasm")])
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
                    results = list(ex.map(one_client, range(6)))
                for i, res in enumerate(results):
                    self.assertEqual(res.returncode, 0, f"concurrent client {i}: {res.stderr}")
                    self.assertEqual((proj1 / f"conc_{i}.wasm").read_bytes(), out_c.read_bytes())
            finally:
                run_cli(["--daemon-stop", "--daemon-sock", str(sock_conc)])

            # 10. Binary-identity default socket rotation (two distinct compiler copies -> two distinct sockets)
            bin1 = self.work / "goosew_copy1"
            bin2 = self.work / "goosew_copy2"
            shutil.copy2(COMPILER, bin1)
            shutil.copy2(COMPILER, bin2)
            env_clean = {k: v for k, v in os.environ.items() if k not in ("GOOSEW_DAEMON", "GOOSEW_DAEMON_SOCK")}
            s1 = subprocess.run([str(bin1), "--daemon-status"], cwd=str(proj1), env=env_clean,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
            s2 = subprocess.run([str(bin2), "--daemon-status"], cwd=str(proj1), env=env_clean,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertEqual(s1.returncode, 1)
            self.assertEqual(s2.returncode, 1)
            self.assertNotEqual(s1.stdout.strip(), s2.stdout.strip(),
                                "different compiler binaries must derive distinct default socket paths")
        finally:
            run_cli(["--daemon-stop", "--daemon-sock", str(sock)])

    def test_daemon_o2_resident_bit_exactness_and_recovery(self):
        """Resident --daemon -O2 (and -O2 --check) keeps Program clean across edits,
        re-optimizes on a cloned snapshot, and matches cold -O2 output bit-for-bit."""
        if sys.platform != "linux":
            self.skipTest("Unix-socket daemon tests target Linux")

        proj = self.work / "d_o2_proj"
        proj.mkdir()
        sock = self.work / "test_daemon_o2.sock"
        mod_a = proj / "o2_a.goose"
        mod_b = proj / "o2_b.goose"
        main_src = proj / "o2_main.goose"
        base_a = (
            "inline fn tiny_add(x: i64) -> i64 { return x + 1; }\n"
            "fn work_a(x: i64) -> i64 {\n"
            "    var xs: i64[>..] = [1, 2, 3, 4];\n"
            "    var s: i64 = 0;\n"
            "    for i in 0..xs.len { s += xs[i] + tiny_add(x); }\n"
            "    return s;\n"
            "}\n"
        )
        base_b = "fn work_b(x: i64) -> i64 { return x * 3 + 5; }\n"
        main_src.write_text(
            "import o2_a;\nimport o2_b;\n"
            "fn main() { print(work_a(7) + work_b(11)); }\n"
        )
        mod_a.write_text(base_a)
        mod_b.write_text(base_b)
        out_d = proj / "out_d.wasm"
        out_c = proj / "out_c.wasm"
        st_d = proj / "stats_d.json"

        def run_cli(args):
            env = {k: v for k, v in os.environ.items() if k not in ("GOOSEW_DAEMON", "GOOSEW_DAEMON_SOCK")}
            env["GOOSEW_DAEMON_IDLE_SECS"] = "30"
            return subprocess.run(
                [COMPILER, *args], cwd=str(proj), env=env,
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )

        def assert_exact(tag):
            rc = run_cli([str(main_src), "--stdlib", STDLIB, "--no-daemon", "-O2", "-o", str(out_c)])
            self.assertEqual(rc.returncode, 0, f"{tag} cold: {rc.stderr}")
            self.assertEqual(out_d.read_bytes(), out_c.read_bytes(), f"{tag}: daemon -O2 != cold -O2 SHA-256")

        try:
            # 1. Cold -O2 seed
            r1 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r1.returncode, 0, r1.stderr)
            assert_exact("o2_cold")

            # 2. Zero-change repeat
            r2 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r2.returncode, 0, r2.stderr)
            assert_exact("o2_zero_change")
            self.assertGreater(json.loads(st_d.read_text())["module_bytes"], 0)

            # 3. Deleted output recovery
            out_d.unlink()
            r3 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d)])
            self.assertEqual(r3.returncode, 0, r3.stderr)
            assert_exact("o2_after_unlink")

            # 4. Edit inline fn body (affects caller after -O2 inlining!) -> bit-exact
            mod_a.write_text(base_a.replace("return x + 1;", "return x * 2 + 9;"))
            r4 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d), "--wasm-stats", str(st_d)])
            self.assertEqual(r4.returncode, 0, r4.stderr)
            assert_exact("o2_inline_callee_edit")

            # 5. Revert mod_a back to baseline (status == 2) -> bit-exact
            mod_a.write_text(base_a)
            r5 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d)])
            self.assertEqual(r5.returncode, 0, r5.stderr)
            assert_exact("o2_revert_base")

            # 6. Multiline edit in mod_a + rotate to mod_b -> bit-exact
            mod_a.write_text(base_a.replace("return s;", "\n    var extra: i64 = s * 2;\n    return extra + 3;\n"))
            r6 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d)])
            self.assertEqual(r6.returncode, 0, r6.stderr)
            assert_exact("o2_multiline_mod_a")

            mod_b.write_text(base_b.replace("return x * 3 + 5;", "return x * 7 + 1;"))
            r7 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d)])
            self.assertEqual(r7.returncode, 0, r7.stderr)
            assert_exact("o2_rotate_mod_b")

            # 7. Type error + lifetime error rollback & recovery
            mod_a.write_text(base_a.replace("return s;", 'let bad: i64 = "nope"; return bad;'))
            re1 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "-o", str(out_d)])
            self.assertEqual(re1.returncode, 1)
            re2 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "-o", str(out_d)])
            self.assertEqual(re2.returncode, 1, "repeated broken -O2 build must still fail")

            mod_a.write_text(base_a)
            mod_b.write_text(base_b)
            r8 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                          "-O2", "-o", str(out_d)])
            self.assertEqual(r8.returncode, 0, r8.stderr)
            assert_exact("o2_error_recovery")

            # 8. --check -O2 mode (cold, repeat, body edit, error, recovery)
            rc1 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "--check"])
            self.assertEqual(rc1.returncode, 0, rc1.stderr)
            mod_b.write_text(base_b.replace("return x * 3 + 5;", "return x * 11;"))
            rc2 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "--check"])
            self.assertEqual(rc2.returncode, 0, rc2.stderr)
            mod_b.write_text(base_b.replace("return x * 3 + 5;", 'return "bad";'))
            rc3 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "--check"])
            self.assertEqual(rc3.returncode, 1)
            mod_b.write_text(base_b)
            rc4 = run_cli(["--daemon", "--daemon-sock", str(sock), str(main_src), "--stdlib", STDLIB,
                           "-O2", "--check"])
            self.assertEqual(rc4.returncode, 0, rc4.stderr)
        finally:
            run_cli(["--daemon-stop", "--daemon-sock", str(sock)])


if __name__ == "__main__":
    unittest.main()
