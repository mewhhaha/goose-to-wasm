"""Exercise fixed-size memory operations and field-load displacements at byte boundaries."""
import subprocess
import sys
import unittest

import wasmtime
import os

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

from tests import goose_stats


SOURCE = """struct CopyArguments { destination: u8[33]&, source: const u8[33]& }
struct Padded { pad 34, tag: u8 }
extern fn place_copy(arguments: u8[16]&);
extern fn observe_image(image: const Padded&);
var destination: u8[33] = [0; 33];
var source: u8[33] = [0; 33];

export fn move_image() {
    var arguments = CopyArguments { destination, source };
    let reference: CopyArguments&? = &arguments;
    place_copy(reference as! u8[16]&);
    arguments.destination = arguments.source;
}

export fn clear_image() {
    let image = Padded { 9 };
    observe_image(image);
}

fn main() {}
"""


def exported_body(wasm, name):
    sections = dict(goose_stats.sections(wasm))
    # This fixture imports only functions.
    imports, _ = goose_stats.uleb(sections[2], 0)
    exports = sections[7]
    count, offset = goose_stats.uleb(exports, 0)
    for _ in range(count):
        length, offset = goose_stats.uleb(exports, offset)
        export = exports[offset:offset + length].decode()
        offset += length
        kind = exports[offset]
        index, offset = goose_stats.uleb(exports, offset + 1)
        if export == name and kind == 0:
            code = sections[10]
            _, offset = goose_stats.uleb(code, 0)
            for _ in range(index - imports + 1):
                length, offset = goose_stats.uleb(code, offset)
                body = code[offset:offset + length]
                offset += length
            return body
    raise AssertionError(f"missing {name} export")


class FixedMemoryOps(goose_stats.Compile, unittest.TestCase):
    def test_large_global_byte_repeat_reinitializes_dirty_memory(self):
        for wide in (False, True):
            for value in (0, 7, 255):
                with self.subTest(wide=wide, value=value):
                    source = f"""
var a: u8[5000000] = [{value}; 5000000];
export fn dirty() {{ for i in a.len {{ a[i] = 123; }} }}
export fn intact() -> bool {{
    for i in a.len {{ if a[i] != {value} {{ return false; }} }}
    true
}}
fn main() {{ print(a[0], " ", a[4999999]); }}
"""
                    flags = ("--wasm-memory64",) if wide else ()
                    module, _ = self.compile(2, text=source, flags=flags)
                    subprocess.run([goose_stats.NODE, "--input-type=module", "-e", """
                        import assert from "node:assert/strict";
                        import {readFileSync} from "node:fs";
                        import {loadGoose} from "./host/web/index.js";
                        const loaded = await loadGoose(readFileSync(process.argv[1]));
                        try {
                          for (let i = 0; i < 3; i++) {
                            assert.equal(loaded.run().exitCode, 0);
                            assert.equal(loaded.exports.intact(), 1);
                            loaded.exports.dirty();
                            assert.equal(loaded.exports.intact(), 0);
                          }
                        } finally { await loaded.dispose(); }
                    """, module], cwd=goose_stats.ROOT, check=True, timeout=30)

    def test_helper_demand(self):
        for wide in (False, True):
            flags = ("--wasm-memory64",) if wide else ()
            for source, expected, allocate, wrap in (
                ("fn main() {}", b"", False, False),
                ("export fn wrap(x: f64) -> i64 { x as! i64 } fn main() { print(wrap(-2.75)); }",
                 b"-2\n", False, True),
                ("reusable var pool: i64[>..] = []; export fn add(x: i64) -> i64 { pool.alloc_index(x) } "
                 "fn main() { print(add(7), add(12)); }", b"01\n", True, False),
            ):
                with self.subTest(wide=wide, source=source):
                    module, _ = self.compile(2, debug=True, text=source, flags=flags)
                    raw = module.read_bytes()
                    self.assertEqual(b"goose.allocate" in raw, allocate)
                    self.assertEqual(b"goose.float_wrap" in raw, wrap)
                    if not allocate and not wrap:
                        sections = dict(goose_stats.sections(raw))
                        for section in (3, 10):
                            self.assertEqual(goose_stats.uleb(sections[section], 0)[0], 2)
                    out = subprocess.check_output([goose_stats.NODE, goose_stats.ROOT / "scripts/run_wasm.mjs",
                                                   module], timeout=30)
                    self.assertEqual(out, expected)

    def test_byte_equality_tails_and_memory_boundary(self):
        # The public Goose ABI accepts scalars. Exercise the compiler's actual
        # private comparison body with slices that end at the last memory byte.
        source = """
var a: u8[40] = [0; 40];
var b: u8[40] = [0; 40];
export fn same(x: i64, y: i64) -> bool { a[1..x+1] == b[2..y+2] }
fn main() {}
"""
        for wide in (False, True):
            flags = ("--wasm-memory64",) if wide else ()
            module, stats = self.compile(2, text=source, flags=flags)
            raw = module.read_bytes()
            engine = wasmtime.Engine()
            wasmtime.Module.validate(engine, raw)
            index, = [i for i, fn in enumerate(stats["function_names"])
                      if fn["name"].startswith("__goose_operation")]
            code = dict(goose_stats.sections(raw))[10]
            _, offset = goose_stats.uleb(code, 0)
            for _ in range(index + 1):
                size, begin = goose_stats.uleb(code, offset)
                offset = begin + size
            body = code[begin:offset]
            self.assertIn(b"\x29\0\0", body)  # i64.load align=1
            shape = "v128" if wide else "i64"
            def pack(ptr, count):
                if wide:
                    return f"local.get {ptr} i64x2.splat local.get {count} i64x2.replace_lane 1"
                return f"local.get {ptr} local.get {count} i64.const 32 i64.shl i64.or"
            harness = wasmtime.wat2wasm(f"""
                (module (memory (export "memory") {'i64' if wide else ''} 1)
                  (func $eq (param {shape} {shape}) (result i32) unreachable)
                  (func (export "compare") (param i64 i64 i64 i64) (result i32)
                    {pack(0, 1)} {pack(2, 3)} call $eq))
            """)
            def uleb(value):
                return bytes([value]) if value < 128 else bytes([128 | (value & 127)]) + uleb(value >> 7)
            binary = bytearray(harness[:8])
            for section, payload in goose_stats.sections(harness):
                if section == 10:
                    count, start = goose_stats.uleb(payload, 0)
                    length, start = goose_stats.uleb(payload, start)
                    payload = uleb(count) + uleb(len(body)) + body + payload[start + length:]
                binary += bytes([section]) + uleb(len(payload)) + payload
            store = wasmtime.Store(engine)
            exports = wasmtime.Instance(store, wasmtime.Module(engine, binary), []).exports(store)
            memory, compare = exports["memory"], exports["compare"]
            for n in range(32):
                self.assertEqual(compare(store, 1, n, 65536 - n, n), 1)
                self.assertEqual(compare(store, 65536 - n, n, 1, n + 1), 0)
                for k in range(n):
                    memory.write(store, b"\x01", 1 + k)
                    self.assertEqual(compare(store, 65536 - n, n, 1, n), 0, (wide, n, k))
                    memory.write(store, b"\x00", 1 + k)

    def test_field_load_displacement_fits_memory32(self):
        source = """struct Large { pad 65536, field: i64 = 42 }
recursive fn read(record: const Large&) -> i64 { record.field }
fn main() {
    let record = Large {};
    var enabled: u8[>..] = [];
    enabled.push(1);
    if enabled[0] == 1 { print(read(record)); }
}
"""
        for pages, folded in ((256, True), (65535, False)):
            with self.subTest(pages=pages):
                module, _ = self.compile(2, text=source, flags=("--wasm-fixed-regions", "--wasm-bundled-host", "--wasm-max-pages", str(pages)))
                code = dict(goose_stats.sections(module.read_bytes()))[10]
                count, offset = goose_stats.uleb(code, 0)
                loads = []
                for _ in range(count):
                    size, start = goose_stats.uleb(code, offset)
                    offset = start + size
                    loads.extend(arg for op, arg in goose_stats.instruction_operands(code[start:offset]) if op == 0x29)
                self.assertEqual(65536 in loads, folded)
                output = subprocess.check_output([goose_stats.NODE, goose_stats.ROOT / "scripts/run_wasm.mjs", module], timeout=30)
                self.assertEqual(output, b"42\n")
                # A banked address goes through the dispatch helper instead.
                portable, _ = self.compile(2, text=source, flags=("--wasm-bundled-host", "--wasm-max-pages", str(pages)))
                self.assertEqual(subprocess.check_output([goose_stats.NODE, goose_stats.ROOT / "scripts/run_wasm.mjs", portable], timeout=30), output)

    def test_field_load_displacement_memory64(self):
        source = """struct Large { pad 65536, field: i64 = 42 }
recursive fn read(record: const Large&) -> i64 { record.field }
fn main() {
    let record = Large {};
    var enabled: u8[>..] = [];
    enabled.push(1);
    if enabled[0] == 1 { print(read(record)); }
}
"""
        module, _ = self.compile(2, text=source, flags=("--wasm-fixed-regions", "--wasm-memory64", "--wasm-max-pages", "4194304"))
        code = dict(goose_stats.sections(module.read_bytes()))[10]
        count, offset = goose_stats.uleb(code, 0)
        loads = []
        for _ in range(count):
            size, start = goose_stats.uleb(code, offset)
            offset = start + size
            loads.extend(arg for op, arg in goose_stats.instruction_operands(code[start:offset]) if op == 0x29)
        self.assertIn(65536, loads)
        output = subprocess.check_output([sys.executable, goose_stats.ROOT / "scripts/run_wasmtime.py", module], timeout=30)
        self.assertEqual(output, b"42\n")
        portable, _ = self.compile(2, text=source, flags=("--wasm-memory64", "--wasm-max-pages", "4194304"))
        self.assertEqual(subprocess.check_output([sys.executable, goose_stats.ROOT / "scripts/run_wasmtime.py", portable], timeout=30), output)

    def test_vector_copy_and_zero_fill(self):
        source = self.work / "images.goose"
        source.write_text(SOURCE)
        output = self.work / "images.wasm"
        for width, level, bundled in ((32, 2, True), (32, 2, False), (32, 0, True), (64, 2, True)):
            with self.subTest(width=width, level=level, bundled=bundled):
                command = [goose_stats.GOOSE, source, "--target", "wasm-direct", f"-O{level}", "-o", output]
                if width == 64:
                    command.append("--wasm-memory64")
                if bundled:
                    command.append("--wasm-bundled-host")
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                wasm = output.read_bytes()
                vector = width == 32 and level == 2 and bundled
                # v128.load at zero and v128.store at the exact 33-byte tail.
                move = exported_body(wasm, "move_image")
                self.assertEqual(b"\xfd\x00\x00\x00" in move, vector)
                self.assertEqual(b"\xfd\x0b\x00\x11" in move, vector)
                # The fill checks its exact 35-byte extent before its lower stores.
                clear = exported_body(wasm, "clear_image")
                stores = [clear.find(b"\xfd\x0f\xfd\x0b\x00" + bytes([offset])) for offset in (19, 16, 0)]
                if vector:
                    self.assertLess(-1, stores[0])
                    self.assertLess(stores[0], stores[1])
                    self.assertLess(stores[1], stores[2])
                else:
                    self.assertEqual(stores, [-1, -1, -1])
                self.run_images(wasm, width)

    def run_images(self, wasm, width):
        engine = wasmtime.Engine()
        module = wasmtime.Module(engine, wasm)
        store = wasmtime.Store(engine)
        linker = wasmtime.Linker(engine)
        destination = origin = 0
        images = []

        def place_copy(caller, address):
            # The host supplies two raw Wasm addresses in the record's slots.
            arguments = destination.to_bytes(width // 8, "little") + origin.to_bytes(width // 8, "little")
            caller.get("memory").write(caller, arguments, address)

        def observe_image(caller, address):
            memory = caller.get("memory")
            images.append(bytes(memory.read(caller, address, address + 35)))
            # Leave residue in this activation's local and temporary storage.
            memory.write(caller, b"\xaa" * 80, address)

        callbacks = {"place_copy": place_copy, "observe_image": observe_image}
        for item in module.imports:
            if item.name in callbacks:
                linker.define_func(item.module, item.name, item.type, callbacks[item.name], access_caller=True)
            else:
                self.assertEqual(item.module, "goose")
                linker.define_func(item.module, item.name, item.type, lambda *args: None)
        exports = linker.instantiate(store, module).exports(store)
        exports["_start"](store)
        memory = exports["memory"]
        boundary = memory.data_len(store)
        base = boundary - 96
        payload = bytes(range(96))

        for into, start in ((1, 0), (0, 1), (17, 0), (0, 17)):
            destination, origin = base + into, base + start
            memory.write(store, payload, base)
            exports["move_image"](store)
            expected = bytearray(payload)
            expected[into:into + 33] = payload[start:start + 33]
            self.assertEqual(memory.read(store, base, boundary), expected)

        for destination, origin in ((boundary - 16, base), (base, boundary - 16)):
            memory.write(store, payload, base)
            with self.assertRaises(wasmtime.Trap):
                exports["move_image"](store)
            self.assertEqual(memory.read(store, base, boundary), payload)

        exports["clear_image"](store)
        exports["clear_image"](store)
        self.assertEqual(images, [bytes(34) + b"\x09"] * 2)
