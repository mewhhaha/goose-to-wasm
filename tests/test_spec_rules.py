"""Diagnostic and representation assertions complementing the spec contracts."""
import os
import re
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

# It looks at what this compiler makes, and gosling makes something else.
os.environ["GOOSEW_COMPILER"] = "classic"

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("GOOSE_COMPILER", ROOT / "build/bin/goosew")).resolve()
SPEC = ROOT / "tests/fixtures/spec"


@unittest.skipUnless(COMPILER.is_file(), "bootstrap the compiler first")
class SpecRules(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def compile(self, source, *args, success=True, stdlib=ROOT / "stdlib"):
        src = self.work / "main.goose"
        src.write_text(source)
        result = subprocess.run([COMPILER, src, "--stdlib", stdlib, *args],
                                cwd=self.work, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result.stderr

    def test_return_copy_warning(self):
        source = (SPEC / "return-copy.goose").read_text()
        for level in ("-O0", "-O2"):
            for target in ("native", "wasm-direct"):
                with self.subTest(level=level, target=target):
                    args = (level, "--target", target, "-o", "program")
                    warning = "returned local is copied"
                    self.assertEqual(self.compile(source, *args).count(warning), 1)
                    safe = source.replace("change(s)", "97")
                    self.assertNotIn(warning, self.compile(safe, *args))

    def test_reusable_silent(self):
        # §5.4 still permits the legacy spelling without a warning.
        source = "fn main() { reusable var p: i64[>..] = []; print(p.len); }"
        self.assertEqual(self.compile(source, "--check"), "")

    def test_const_branch(self):
        source = "fn main() { const if false { missing(); } else { print(3); } }"
        self.assertEqual(self.compile(source, "--check"), "")
        error = self.compile(source.replace("false", "true"), "--check", success=False)
        self.assertIn("missing", error)
        self.assertEqual(error.count("error:"), 1)

    def native(self, source, *objects, args=(), stdlib=ROOT / "stdlib"):
        code = self.work / "main.c"
        self.compile(source, "--target", "native", "--standalone", "-o", code, *args, stdlib=stdlib)
        exe = self.work / "program"
        self.link(code, *objects, "-lm", "-pthread", "-o", exe)
        return exe

    def link(self, *args):
        command = [os.environ.get("CC", "cc"), "-std=gnu11", "-I", ROOT / "native/runtime", *args]
        result = subprocess.run(command, cwd=self.work, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)

    def execute(self, exe, stdout, error=None):
        # Resource paths must still work when launched from another directory.
        cwd = self.work / "elsewhere"
        cwd.mkdir(exist_ok=True)
        result = subprocess.run([exe], cwd=cwd, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.stdout, stdout, result.stderr)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertGreater(result.returncode, 0)
            self.assertIn(error, result.stderr)

    def test_foreign_abi(self):
        obj = self.work / "foreign.o"
        self.link("-O2", "-c", SPEC / "foreign.c", "-o", obj)
        for level in ("-O0", "-O2"):
            with self.subTest(level=level):
                exe = self.native((SPEC / "foreign.goose").read_text(), obj, args=(level,))
                self.execute(exe, "9 42 3\nfalse 45 -8 7 19\nprefix! fix\n")

    def test_library_binding(self):
        name = "libcounter.so"
        if sys.platform == "darwin":
            name = "libcounter.dylib"
        if sys.platform == "win32":
            name = "counter.dll"
        directory = self.work / "plugins"
        directory.mkdir()
        lib = directory / name
        self.link("-fPIC", "-shared", SPEC / "foreign.c", "-o", lib)
        source = """
            extern "plugins/counter" {
                fn tick() -> i64;
                fn next() -> i64 = "tick";
                fn unused();
            }
            extern "unused" { fn also_unused(); }
            fn init() -> i64 { print("init"); return tick(); }
            let n = init();
            fn main() { print(n, next(), tick()); }
        """
        for spelling in ("plugins/counter", "plugins/" + name, lib.as_posix()):
            with self.subTest(spelling=spelling):
                self.execute(self.native(source.replace("plugins/counter", spelling)), "init\n123\n")
        # A missing symbol referenced only in main still stops global effects.
        missing = source.replace('= "tick"', '= "unknown_symbol"')
        self.execute(self.native(missing), "", "has no symbol unknown_symbol")
        lib.unlink()
        self.execute(self.native(source), "", "cannot load plugins/counter")

    def test_export_signatures(self):
        for signature in (
            "fn f(x:i64 = 1) {}",
            "fn f<T>(x:T) {}",
            "fn f(x) {}",
            "fn f() -> i64, i64 { return 1, 2; }",
            "fn f() { return 2; }",
            "fn f(x:u8[>..]&) {}",
            "fn f() -> u8[] { return []; }",
            "fn f(x:u8[:]) -> u8[:] { return x; }",
            "fn f(x:i64&) -> i64& { return x; }",
        ):
            with self.subTest(signature=signature):
                src = "export " + signature + "\nfn main() {}"
                self.assertIn("export fn", self.compile(src, "--target", "native", "--check", success=False))
        self.compile('export fn f() -> const u8[:] { return "ok"; } fn main() {}',
                     "--target", "native", "--check")

    def test_extern_blocks(self):
        for signature in ("thread_fn f();", "export fn f();", "fn f(n:i32, ...);", "fn f() {}"):
            with self.subTest(signature=signature):
                self.compile('extern "counter" { ' + signature + ' } fn main() {}',
                             "--target", "native", "--check", success=False)
        old = 'extern "sqrtf" fn root(x:f32) -> f32;'
        warning = self.compile(old + " fn main() {}", "--check")
        self.assertIn('= "sqrtf"', warning)
        self.assertIn("deprecated", warning)
        self.assertEqual(self.compile('extern fn root(x:f32) -> f32 = "sqrtf"; fn main() {}',
                                      "--check"), "")
        library = self.work / "lib"
        library.mkdir()
        (library / "mathlib.goose").write_text(old)
        self.assertEqual(self.compile("import mathlib; fn main() {}", "--check", stdlib=library), "")

    def test_library_sidecar(self):
        src = self.work / "main.goose"
        src.write_text('extern "local_api" { fn tick() -> i64; } fn main() { print(tick()); }')
        path = self.work / "main.build"
        platform = {"darwin": "macos", "win32": "windows"}.get(sys.platform, "linux")
        path.write_text(f'dylibs = ["local_api=missing"]; dylibs_{platform} = ["local_api=./renamed.lib"];')
        self.link("-fPIC", "-shared", SPEC / "foreign.c", "-o", "renamed.lib")
        exe = self.work / "program"
        command = [sys.executable, ROOT / "scripts/goose_wasm.py", "build", src, "--backend", "native",
                   "--goose", COMPILER, "--build-file", path, "--jobs", "1", "-o", exe]
        result = subprocess.run(command, cwd=self.work, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.execute(exe, "1\n")
        path.write_text('dylibs = ["typo=./renamed.lib"];')
        result = subprocess.run(command, cwd=self.work, text=True, capture_output=True, timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("typo", result.stderr)

    def test_packed_boundaries(self):
        for count, output in [(256, "2 255 255\n"), (257, "3 0 1\n")]:
            names = ", ".join(f"V{i}" for i in range(count))
            src = f"""
                enum E {{ {names} }}
                fn main() {{
                    let last: E = E.V{count - 1};
                    let image = [last].to_bytes();
                    print(image.len, " ", image[1], " ", image[image.len - 1]);
                }}
            """
            self.execute(self.native(src), output)

        # The two-byte payload size precedes the packed fields. The 255-slot
        # count uses one byte. 256 slots need two, in little endian order.
        src = """
            struct Packet { a: u8[..255], b: u8[..256] }
            struct Len { n: varint }
            struct Buf { xs: u8[varint], pad, n: u32 }
            fn main() {
                let p = Packet { [42], [9; 256] };
                let bytes = [p].to_bytes();
                print(bytes.len, " ", bytes[2], " ", bytes[3], " ",
                      bytes[258], " ", bytes[259], " ", bytes[260]);
                let b = Buf { [0; 128], 0x01020304 };
                let n = Len { b.xs.len };
                let l = [n].to_bytes();
                let raw = [b].to_bytes();
                print(raw.len, " ", raw[2], " ", raw[3], " ", raw[132], " ", l[1], " ", l[2]);
            }
        """
        # Bare pad in a variable layout adds no bytes. 128 as a length
        # encodes to 80 01, and the same number as a signed field to 80 02.
        self.execute(self.native(src), "516 1 42 0 1 9\n136 128 1 4 128 2\n")

    def test_zigzag_boundaries(self):
        # Exercise both sides of every signed 7-bit boundary, including
        # the transition to the tenth byte and both endpoints of i64.
        values = [-(1 << 63), -1, 0, 1, (1 << 63) - 1]
        for bits in range(6, 63, 7):
            n = 1 << bits
            values.extend([-n - 1, -n, n - 1, n])
        checks = []
        for value in values:
            encoded = (value << 1) ^ (value >> 63)
            octets = []
            while encoded >= 128:
                octets.append(128 | (encoded & 127))
                encoded >>= 7
            octets.append(encoded)
            checks.append(f"{{ let b = [Item {{ {value} }}].to_bytes(); "
                          f"let expected: u8[{len(octets)+1}] = {[len(octets), *octets]}; "
                          "assert(b == expected); }")
        src = "struct Item { value: varint }\nfn main() {\n" + "\n".join(checks) + "\n}"
        self.execute(self.native(src), "")

    def test_serialized_ownership(self):
        src = (SPEC / "storage.goose").read_text()
        expected = "true 11 false 0\n[0, 0]\n[7, 0]\n"
        self.execute(self.native(src), expected)
        for args in ([], ["--wasm-memory64"]):
            self.compile(src, "--target", "wasm-direct", *args, "-o", "main.wasm")
            result = self.run_wasm()
            self.assertEqual((result.returncode, result.stdout), (0, expected), result.stderr)

    def test_variable_element_image(self):
        src = (SPEC / "variable-image.goose").read_text()
        expected = "128 195 193 1\n"
        self.execute(self.native(src), expected)
        for args in ([], ["--wasm-memory64"]):
            self.compile(src, "--target", "wasm-direct", *args, "-o", "main.wasm")
            result = self.run_wasm()
            self.assertEqual((result.returncode, result.stdout), (0, expected), result.stderr)

    def emitted(self, source, level="-O0"):
        output = self.work / "program.c"
        self.compile(source, "--target", "native", level, "-o", output)
        return output.read_text()

    def test_stack_indices(self):
        src = """
            fn main() {
                { var a: i64[>..] = []; a.push(7); print(a); }
                { var b: i64[>..] = []; var c: i64[>..] = [];
                  b.push(9); c.push(b[0]); print(c); }
            }
        """
        for level in ("-O0", "-O2"):
            code = self.emitted(src, level)
            # b takes a's vacated region. c needs a second, and printing
            # while both are live uses a third for the line buffer.
            self.assertEqual(re.findall(r"g_init_\d+\(g_ref\(&g_s\d+\),g_base\+(\d+)\);", code),
                             ["0", "0", "1"])
            self.assertIn("g_runtime_start(g_argc,g_argv,3,0)", code)
            self.assertIn("g_restore_regions(g_base+0,1,", code)

    def test_fixed_storage_cutoff(self):
        source = """
            fn main() {
                var a: u8[4096] = [3;4096];
                var b: u8[4097] = [4;4097];
                print(a[7],b[8]);
            }
        """
        code = self.emitted(source)
        for width in (4096, 4097):
            ty = re.search(r"unsigned char data\[%d\]; } (g_t\d+);" % width, code)[1]
            self.assertEqual(f"g_fixed_begin(sizeof({ty})," in code, width > 4096)
            if width == 4096:
                self.assertRegex(code, rf"{ty} g_s\d+=\{{\}};")

    def test_literal_specialization(self):
        src = """
            fn push_n<A,T>(xs:A&, v:T) { xs.push(v); }
            inline fn add(x:i64)->i64 { return x+3; }
            fn main() {
                var a:u8[>..] = [];
                push_n(a, 1); push_n(a, 2); push_n(a, 3);
                print(a.len," ",add(2));
            }
        """
        code = self.emitted(src)
        calls = re.findall(r"^(g_fn\d+)\(g_v\d+,g_v\d+\);", code, re.M)
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(set(calls)), 1)
        self.assertEqual(len(re.findall(rf"^G_L\d+ \w+ {calls[0]}\(.*\) {{", code, re.M)), 1)
        self.assertRegex(code, r"g_v\d+=g_fn\d+\(g_v\d+\);")
        self.assertNotRegex(self.emitted(src, "-O2"), r"g_v\d+=g_fn\d+\(g_v\d+\);")

    def test_recursive_reference_signature(self):
        src = """
            recursive fn rec(x:u8[>..]&, n:i64) {
                if n==0 { return x; }
                return rec(x,n-1);
            }
            fn main() { var x = str("k"); print(rec(x,1)); }
        """
        self.assertIn("result", self.compile(src, "--check", success=False))
        self.compile(src.replace("n:i64) {", "n:i64) -> u8[>..]& {"), "--check")

    def test_import_lookup(self):
        lib = self.work / "lib"
        lib.mkdir()
        (lib / "module.goose").write_text("fn n() -> i64 { return 1; }")
        (self.work / "module.goose").write_text("fn n() -> i64 { return 2; }")
        src = "import module; fn main() { print(n()); }"
        self.execute(self.native(src, stdlib=lib), "2\n")
        (self.work / "module.goose").unlink()
        self.execute(self.native(src, stdlib=lib), "1\n")

    def test_file_local_names(self):
        (self.work / "lib.goose").write_text("namespace image; fn n() -> i64 { return 7; }")
        user = self.work / "user.goose"
        user.write_text("fn main() {} fn call() -> i64 { return im::n(); }")
        source = "import lib; namespace im = image; import user; fn main() { print(call()); }"
        self.assertIn("im", self.compile(source, "--check", success=False))
        user.write_text("fn main() {} fn call() -> i64 { return image::n(); }")
        self.compile(source, "--check")
        # No root main is present to mask an accidental call of the imported one.
        self.compile("import lib; import user; fn run() { main(); }", "--check", success=False)

    def test_coroutine_optional(self):
        for param, glob in (("p:P?", ""), ("", "var p:P? = null;")):
            src = f"""
                struct P {{ x:i64 }}
                {glob}
                coro fn chain({param}) yield i64 {{
                    if p {{ yield p.x; SECOND }}
                }}
                fn main() {{}}
            """
            with self.subTest(param=param):
                self.compile(src.replace("SECOND", "yield p.x;"), "--check", success=False)
                self.compile(src.replace("SECOND", "if p { yield p.x; }"), "--check")

    def run_wasm(self):
        return subprocess.run([sys.executable, ROOT / "scripts/run_wasmtime.py", "main.wasm"],
                              cwd=self.work, text=True, capture_output=True, timeout=30)

    def test_prefix_relocation(self):
        # The second length byte is needed only after 128 calls. Relocation
        # must preserve the neighboring field and never rerun the producer.
        src = (SPEC / "prefix.goose").read_text()
        expected = "128 128 128 99\n"
        self.execute(self.native(src), expected)
        for args in ([], ["--wasm-memory64"]):
            self.compile(src, "--target", "wasm-direct", *args, "-o", "main.wasm")
            result = self.run_wasm()
            self.assertEqual((result.returncode, result.stdout), (0, expected), result.stderr)

    def upstream(self, name):
        with tarfile.open(ROOT / "tests/conformance/upstream.tar.gz") as archive:
            return archive.extractfile("test/" + name + ".goose").read().decode()

    def test_export_tail_reference(self):
        src = (SPEC.parent / "contracts/frame-tail-reference/adt-inplace.goose").read_text()
        error = self.compile(src.replace("fn mutate", "export fn mutate"), "--target", "native",
                             "--check", success=False)
        self.assertIn("export fn mutate: parameter p", error)

    def test_queue_types(self):
        src = self.upstream("threads/queue_unsent_warning")
        warnings = self.compile(src, "--check")
        self.assertCountEqual(re.findall(r"no qput sends (\w+)", warnings), ["Ev", "i32", "Unsent"])
        self.execute(self.native(src), "false false false\n7 7 5\n")

    def test_recursive_live_storage(self):
        src = """
            recursive fn rec(n:i64) -> u8[>..] {
                if n>0 { var scratch = str("x"); return rec(n-1); }
                return str("val");
            }
            fn main() { print(rec(2)); }
        """
        error = self.compile(src, "--check", success=False)
        self.assertRegex(error, r"main.goose:3:\d+: error: .*scratch.*call to rec\b")
        self.execute(self.native(src.replace('var scratch = str("x");', '')), "val\n")

    def test_ambiguous_link(self):
        src = self.upstream("errors_tc/relative_readback_ambiguous")
        error = self.compile(src, "--check", success=False)
        self.assertRegex(error, r"main.goose:16:18: error: .*slots.*pool or spare")

    def test_array_limit(self):
        limit = 1 << 48
        for ty, count in (("u8", limit), ("u64", limit // 8), ("u8[65536]", limit // 65536),
                          ("u8", f"..{limit - 8}")):
            with self.subTest(ty=ty, count=count):
                src = f"fn f(x:{ty}[{count}]&) {{}} fn main() {{}}"
                self.compile(src, "--target", "native", "--check")
                n = str(count).lstrip(".")
                error = self.compile(src.replace(n, str(int(n) + 1)), "--target", "native",
                                     "--check", success=False)
                self.assertIn("2^48", error)
        src = "struct S { x:u8[%d], n:u8 } fn main() {}"
        self.compile(src % (limit - 1), "--target", "native", "--check")
        self.assertIn("aggregate layout", self.compile(src % limit, "--target", "native",
                                                      "--check", success=False))

    def test_reference_field_warning(self):
        src = (ROOT / "tests/fixtures/contracts/upstream-differential/reference-field.goose").read_text()
        diagnostics = self.compile(src, "--check")
        self.assertEqual(re.findall(r"main.goose:(\d+):\d+: warning: redundant &", diagnostics), ["5", "7"])
        self.assertNotIn("redundant &", self.compile(src.replace("&n }", "n }").replace("&end", "end"), "--check"))

    def test_contextual_widening(self):
        fixtures = ROOT / "tests/fixtures/contracts/upstream-differential"
        for name, lines in [("field-after-varint", [3]), ("contextual-widening", [2, 5, 6])]:
            src = (fixtures / (name + ".goose")).read_text()
            diagnostics = self.compile(src, "--check")
            locations = re.findall(r"main.goose:(\d+):\d+: warning: redundant", diagnostics)
            self.assertCountEqual([int(line) for line in locations], lines)
        # A negative literal cannot fix the width of the subtraction.
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "7 15.25 -5\n")

    def test_redundant_casts(self):
        warnings = self.compile(self.upstream("typing/redundant_casts"), "--check")
        locations = re.findall(r"main.goose:(\d+:\d+): warning: redundant", warnings)
        self.assertCountEqual(locations, [
            "40:20", "41:20", "42:24", "43:20", "45:22", "46:46", "47:28",
            "48:31", "49:16", "54:19", "54:49", "54:60", "67:29",
        ])
        calls = self.compile(self.upstream("typing/redundant_call_casts"), "--check")
        self.assertCountEqual(re.findall(r"main.goose:(\d+:\d+): warning: redundant", calls),
                              ["20:15", "21:15", "23:11"])
        src = """
            fn main() {
                var n:i32=7;
                let x:i32=n as i32;
                let y:i64=n as i64;
                let z:u32=17 as u32;
                print(x,y,z);
            }
        """
        warnings = self.compile(src, "--check")
        self.assertIn("redundant `as i32`: n is already i32", warnings)
        self.assertIn("redundant `as i64`: n converts implicitly to i64", warnings)
        self.assertIn("redundant `as u32`: 17 converts implicitly to u32", warnings)
        src = """
            fn widen<T>(x:T) -> i64 { return x as i64; }
            fn main() {
                var a:i32=7;
                let x:i64 = (a as i64)*a;
                let y = 17 as u32;
                print(x,y,widen(x));
            }
        """
        self.assertEqual(self.compile(src, "--check"), "")

    def test_recursive_fixed_storage(self):
        src = """
            recursive fn rec(n:i64)->u8 {
                var big:u8[4097]=[13;4097];
                if n==0 { return big[0]; }
                return rec(n-1)+big[1];
            }
            fn main() { print(rec(2)); }
        """
        code = self.emitted(src)
        ty = re.search(r"unsigned char data\[4097\]; } (g_t\d+);", code)[1]
        self.assertNotIn(f"g_fixed_begin(sizeof({ty}),", code)
        self.assertRegex(code, rf"{ty} g_s\d+[=;]")
        self.execute(self.native(src), "39\n")

    def test_capture_aliases(self):
        src = """
            fn main() {
                var x = 1; var y = 2;
                fn f(n:i64) -> i64 { x += n; y+=x; return y; }
                print(f(2)," ",x," ",y);
            }
        """
        code = self.emitted(src)
        self.assertEqual(re.findall(r"g_v\d+->captures\[(\d+)\]=", code), ["0", "1"])
        self.assertEqual(set(re.findall(r"g_env->captures\[(\d+)\]", code)), {"0", "1"})
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "5 3 5\n")

    def test_abandoned_literal(self):
        src = """
            fn bail()->i64 { return [3,4] from f; }
            fn f()->i64[>..] { return [1,bail()]; }
            fn main() { var x = f(); x.push(9); print(x); }
        """
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "[3, 4, 9]\n")
        code = self.emitted(src)
        target = re.search(r"g_ref\(g_return_destination\((\d+)\)\)", code)[1]
        self.assertIn(f"g_throw({target},", code)
        self.assertIn(f"g_frame.function={target};", code)
        self.assertIn("GS_TLS int64_t g_throw_target;", code)
        self.assertIn("if(__builtin_expect(g_throw_target!=0,0))", code)
        self.assertNotIn("setjmp(g_frame.", code)
        self.assertNotIn("longjmp(f->jump", code)

    def test_nullable_and_multiple_results(self):
        src = """
            inline fn pair(n:i64) -> i64,i64 { return n,n+1; }
            fn maybe(n:i64?) -> bool { if n {return true;} return false; }
            fn main() { let a,b=pair(3); print(a,b,maybe(null)); }
        """
        code = self.emitted(src)
        ref = re.search(r"typedef GRef (g_t\d+);", code)[1]
        self.assertRegex(code, rf"{ref} (g_v\d+)=0;\n[^;]+;\ng_v\d+=g_fn\d+\(\1\);")
        fn = re.search(r"^G_L\d+ (\w+) (g_fn\d+)\(\1 g_s\d+,\1 \*g_out1\)", code, re.M)[2]
        self.assertRegex(code, rf"(g_v\d+)\.f0={fn}\(g_v\d+,&\1\.f1\);")
        self.assertIn("*g_out1=g_result.f1;", code)
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "34false\n")

    def test_relative_result_receiver(self):
        src = self.upstream("codegen/relative_result_channels")
        code = self.emitted(src)
        target = re.search(r"g_ref\(g_return_destination\((\d+)\)\)", code)[1]
        ty = re.search(rf"void g_fn{target}\([^)]*,(g_t\d+) \*g_into\)", code)[1]
        self.assertGreaterEqual(len(re.findall(rf"void g_fn\d+\([^)]*,{ty} \*g_into\) \{{", code)), 2)
        self.assertIn("#define g_result (*g_into)", code)
        self.assertIn("g_frame.result=", code)

    def test_by_value_builder(self):
        src = """
            fn grow(var x:u8[>..]) { x.push(49); print(x); }
            fn main() { var x = str("b"); grow(copy(x)); print(x); }
        """
        code = self.emitted(src)
        fn, ty = re.search(r"^G_L\d+ g_t0 (g_fn\d+)\((g_t\d+) g_s\d+\) \{", code, re.M).groups()
        arg = re.search(rf"^{fn}\((g_v\d+)\);", code, re.M)[1]
        self.assertRegex(code, rf"g_init_{ty[3:]}\(g_ref\(&{arg}\),g_base\+[1-9]\d*\);")
        self.execute(self.native(src), "b1\nb\n")

    @unittest.skipUnless(os.environ.get("GOOSE_UPSTREAM"), "requires upstream Goose for format")
    def test_float_separators(self):
        literals = ["3.141_592", "1_000e3", "0x1.A_Bp3", "1e1_0", "0x1.8p1_0"]
        src = self.work / "main.goose"
        src.write_text("fn main(){print(" + ",".join(literals) + ");}")
        subprocess.run([COMPILER, "fmt", src], cwd=self.work, check=True, timeout=30)
        formatted = src.read_text()
        self.assertIn("fn main() {", formatted)
        for literal in literals:
            self.assertIn(literal, formatted)
        self.compile(formatted, "--check")

    def test_resizable_growth(self):
        src = "fn main() { var x:u8[>..] = []; x.push(7); }"
        code = self.emitted(src)
        body = code.split("G_FN void g_initialize(void);", 1)[1]
        self.assertRegex(body, r"g_push_slot_nn\(g_v\d+,3,-1,0,1\)")
        self.assertNotRegex(body, r"\b(capacity|malloc|calloc|realloc)\b")

    def test_simd_baseline(self):
        # §7.12 permits ignoring simd. Check every runtime cap against the
        # upstream output, including the multiply/add rounding discriminator.
        src = self.upstream("codegen/simd_versions")
        with tarfile.open(ROOT / "tests/conformance/upstream.tar.gz") as archive:
            expected = archive.extractfile("test/expected/simd_versions.out").read().decode()
        code = self.emitted(src, "-O2")
        body = code.split("G_FN void g_initialize(void);", 1)[1]
        self.assertNotIn("gs_simd_level(", body)
        self.assertNotIn("GS_SIMD_TARGET", body)
        for cap in range(3):
            with self.subTest(cap=cap):
                exe = self.work / "simd"
                self.link("-O2", f"-DGS_SIMD={cap}", "program.c", "-lm", "-pthread", "-o", exe)
                self.execute(exe, expected)

    def test_bounds_proofs(self):
        src = """export fn reduced(n:i64) -> u8 { var v:u8[4]=[3,4,5,6]; return v[n%4]; }
export fn raw(n:i64) -> u8 { var v:u8[4]=[3,4,5,6]; return v[n]; }
recursive fn read(n:i64) -> u8 { var v:u8[4]=[3,4,5,6]; if n>0 { return read(n-1); } return v[n]; }
thread_fn worker(n:i64) { var v:u8[4]=[3,4,5,6]; print(v[n]); }
fn main() { print(reduced(-1),raw(2),read(1)); thread_wait(thread_spawn(worker,2)); }
"""
        code = self.emitted(src, "-O2").split("G_FN void g_initialize(void);", 1)[1]
        # An unknown caller can still reach raw. Entry to the worker or
        # recursive cycle cannot inherit a bound from main's constant.
        checked = re.findall(r'g_element_at_nn\(.*main.goose",(\d+)\);', code)
        self.assertCountEqual(checked, ["2", "3", "4"])
        self.assertIn("g_element_unchecked_nn(", code)
        self.execute(self.native(src, args=("-O2",)), "653\n5\n")

    def test_thread_watermarks(self):
        code = self.emitted(self.upstream("threads/thread_spawn_stack"), "-O2")
        # Slot zero stays live while a packet occupies slot one. Release
        # the packet before reusing its slot for print's line buffer.
        self.assertIn("g_runtime_start(g_argc,g_argv,2,3)", code)
        self.assertIn("g_worker_regions=2;", code)
        pos = re.search(r"GArray g_packet\d+=g_array\(g_base\+1\);", code).end()
        release = code.index("g_restore_regions(g_base+1,1,", pos)
        self.assertRegex(code[release:], r"GArray g_builder\d+=g_array\(g_base\+1\);")

    def test_frame_tail_offsets(self):
        src = """
            struct Env { n:i64, xs:u8[>..] }
            struct Outer { key:i32, env:Env }
            fn main() {
                var x=Outer{7,Env{1,[65]}};
                x.env.xs.push(66);
                print(x.key," ",x.env.n," ",x.env.xs);
            }
        """
        code = self.emitted(src)
        tail = re.search(r"typedef GArray g_t(\d+);", code)[1]
        inner = re.search(rf"typedef struct {{g_t\d+ f0;g_t{tail} f1;}} g_t(\d+);", code)[1]
        self.assertRegex(code, rf"typedef struct {{g_t\d+ f0;g_t{inner} f1;}} g_t\d+;")
        self.assertIn(f"g_init_{inner}(g_offset(p,4),slot+0);", code)
        self.assertIn(f"g_init_{tail}(g_offset(p,8),slot+0);", code)
        self.execute(self.native(src), "7 1 AB\n")

    def test_array_copy_cost(self):
        # Count payload moves independently of header publication. Count
        # actual calls, since the same helper handles both operations.
        src = """
            fn make(n:i64) -> u8[>..] {
                if n>0 { return [12,45]; }
                return [3];
            }
            fn main() {
                var x = make(1);
                x.push(7);
                var a:u8[>..]=[1;4096];
                var b = copy(a);
                a[0]=2;
                print(x.len," ",b[0]," ",a[0]);
            }
        """
        code = self.emitted(src)
        site = "if(source.len)g_move_bytes(target.data,source.data,"
        self.assertIn(site, code)
        code = code.replace(site, 'if(source.len)printf("move %lld\\n",(long long)source.len);' + site)
        path = self.work / "count.c"
        path.write_text(code)
        exe = self.work / "count"
        self.link(path, "-lm", "-pthread", "-o", exe)
        self.execute(exe, "move 4096\n3 1 2\n")

    def test_compound_classes(self):
        src = """
            struct Fixed { x:i64 }
            struct Variable { x:u8[] }
            struct Grow { x:u8[>..] }
            struct Nested { n:Variable }
            struct Wrapped { n:Grow }
            enum Choice { A{v:Variable}, B{f:Fixed} }
            root struct State { x:Grow, y:Grow }
        """
        # Fixed arrays admit only fixed elements. Builders can also hold
        # variable elements. Neither accepts a resizable element.
        def check(decl, success=True):
            return self.compile(src + "fn main() { var x: " + decl + "; }",
                                "--check", success=success)

        for ty in ("Fixed", "State&"):
            check(ty + "[2]")
        for ty in ("Variable", "Nested", "Choice..", "Grow", "Wrapped"):
            with self.subTest(ty=ty):
                self.assertIn("requires fixed-size", check(ty + "[2]", False))
                if ty in ("Grow", "Wrapped"):
                    self.assertIn("cannot be resizable", check(ty + "[>..] = []", False))
                else:
                    check(ty + "[>..] = []")

    def test_generic_link_storage(self):
        src = """
            struct Cell { v:i64 }
            var cells:Cell[>..]=[];
            fn pass<T>(r:T) -> T { let s:T = r; return s; }
            fn get<T>(a:T[>..]&) -> T {
                for r in a { let local:T = r; return pass<T>(local); }
                return default<T>();
            }
            fn main() {
                cells.push(Cell{7});
                var list:(Cell&<WIDTH in cells>?)[>..] = [cells[0],null];
                let x:Cell? = get(list);
                if x { x.v++; }
                print(cells[0].v);
            }
        """
        for width in ("u8", "u16", "u32", "u64", "varint"):
            with self.subTest(width=width):
                program = src.replace("WIDTH", width)
                code = self.emitted(program)
                ty = re.search(r"^G_L\d+ (g_t\d+) g_fn\d+\(\1 g_s\d+\) \{", code, re.M)[1]
                self.assertIn(f"typedef GRef {ty};", code)
                self.execute(self.native(program), "8\n")

    def test_shared_stack_parameters(self):
        src = """
            fn push(xs:u8[>..]&, c:u8) { xs.push(c); }
            fn main() { var x = str("a"); var y = str("b"); push(x,65); push(y,66); print(x,y); }
        """
        code = self.emitted(src)
        signatures = re.findall(r"^G_L\d+ g_t0 (g_fn\d+)\((g_t\d+) g_s\d+,g_t\d+ g_s\d+\) \{", code, re.M)
        self.assertEqual(len(signatures), 1)
        fn, ref = signatures[0]
        self.assertIn(f"typedef GRef {ref};", code)
        self.assertEqual(len(re.findall(rf"^{fn}\(g_v\d+,g_v\d+\);", code, re.M)), 2)
        self.execute(self.native(src), "aAbB\n")

    def test_frame_relative_guard(self):
        code = self.emitted(self.upstream("codegen/frame_relative_offsets"))
        # The tail and the prefix may lie farther than 2 GiB apart even
        # for a tiny reservation. The narrow store still needs its check.
        self.assertRegex(code, r'g_relative_store\(g_v\d+,g_v\d+,4,1,0,".*main.goose",8\);')

    def test_linear_borrow_and_bytes(self):
        src = """
            struct Node { v:i64 }
            var pool:Node[>..]=[];
            trusted fn make() -> linear Node& { return pool.push(Node{3}); }
            trusted fn consume(x:linear Node&) {}
            fn peek(x)->i64 { return x.v; }
            fn main() {
                let x=make();
                print(peek(x));
                var a:(linear Node&)[>..] = [];
                a.push(x);
                consume(a.pop());
            }
        """
        rejected = src.replace("consume(a.pop());", "print(a.to_bytes()); consume(a.pop());")
        self.assertIn("byte images", self.compile(rejected, "--check", success=False))
        code = self.emitted(src)
        peek = re.search(r"^G_L\d+ g_t[1-9]\d* g_fn\d+\(g_t\d+ g_s\d+\) \{\n(.*?)^\}\n#endif",
                         code, re.M | re.S)[1]
        self.assertIn("g_ptr(", peek)
        self.assertNotRegex(peek, r"g_store_|memset\(")
        self.execute(self.native(src), "3\n")

    def test_recursive_destinations(self):
        src = """
            recursive fn collect(n:i64, out:u8[>..]&) -> u8[>..] {
                if n==0 { return str("end"); }
                out.append(collect(n-1,out));
                return str(n);
            }
            fn main() { var x = str("v"); let y=collect(3,x); print(x," ",y); }
        """
        # A cycle that grows the external destination overlaps its own
        # pending run. Forwarding the whole recursive result is valid.
        error = self.compile(src, "--check", success=False)
        self.assertIn("growth overlaps", error)
        forward = src.replace("out.append(collect(n-1,out));", "return collect(n-1,out);")
        self.execute(self.native(forward), "v end\n")

    def test_reservation_fallback(self):
        src = """
            fn main() {
                var x:u8[>..] = [];
                for i in 200000 { x.push(1); }
                print(x.len);
            }
        """
        self.execute(self.native(src, args=("--stack-reserve", "64K")), "", "data stack overflow")
        self.execute(self.native(src, args=("--stack-reserve", "256K")), "200000\n")
        for extra in ([], ["--wasm-memory64"]):
            for pages in ("4", "8"):
                self.compile(src, "--target", "wasm-direct", *extra, "--wasm-initial-pages", "2",
                             "--wasm-max-pages", pages, "-o", "main.wasm")
                result = self.run_wasm()
                if pages == "4":
                    self.assertEqual(result.returncode, 1)
                    self.assertIn("data region exhausted", result.stderr)
                else:
                    self.assertEqual((result.returncode, result.stdout), (0, "200000\n"), result.stderr)

    def test_library_deprecation(self):
        lib = self.work / "lib"
        lib.mkdir()
        (lib / "helpers.goose").write_text("""
            deprecated "use fresh" fn stale() -> i64 { return 7; }
            fn wrapped() -> i64 { return stale(); }
        """)
        src = "import helpers; fn main() { print(wrapped()); }"
        self.assertEqual(self.compile(src, "--check", stdlib=lib), "")
        warning = self.compile(src.replace("wrapped()", "stale()"), "--check", stdlib=lib)
        self.assertRegex(warning, r"main.goose:1:\d+: warning: stale is deprecated: use fresh")

    def test_specialization_bodies(self):
        src = self.upstream("codegen/merged_specs")
        code = self.emitted(src)
        # 15 non-generic declarations, including two distinct no-ops.
        # mapped<F> gets two bodies and two distinct block arguments.
        bodies = re.findall(r"^G_L\d+ \w+ (g_fn\d+)\(.*\) \{", code, re.M)
        self.assertEqual(len(bodies), 15 + 2 + 2)
        blocks = re.findall(r"g_v\d+=(g_fn\d+)\(g_v\d+,NULL\);", code)
        self.assertEqual(len(set(blocks)), 2)
        self.assertTrue(set(blocks).issubset(bodies))

    def test_resizing_invalidates_index(self):
        resize = """
            var xs:i64[>..] = [1,2];
            fn resize() -> i64,bool { xs.clear(); return 2,true; }
        """
        loop = "for i in xs.len { resize(); print(xs[i]); }"
        for src in (resize + "fn main() {" + loop + "}", "fn main() {" + resize + loop + "}"):
            self.execute(self.native(src, args=("-O2",)), "", "index 0 out of bounds")

    def test_upstream_bounds_annotations(self):
        src = self.upstream("optimizer/bce")
        code = self.emitted(src, "-O2")
        # Indexed loads carry the source line. Two grow-only callees
        # preserve all existing indices. Exercise shrinking counterparts
        # separately in test_resizing_invalidates_index.
        checked = set(map(int, re.findall(r'(?:g_element_at(?:_nn)?|g_index_fail)\(.*main.goose",(\d+)\);', code)))
        annotations = {}
        for i, line in enumerate(src.splitlines(), 1):
            expr, sep, rule = line.partition("// bce:")
            if sep:
                annotations[i] = (rule.split()[0], bool(re.search(r"\[[^]]*\.\.", expr)))
        self.assertEqual(len(annotations), 103)
        keep = {i for i, pair in annotations.items() if pair == ("keep", False)}
        self.assertEqual(len(keep), 24)
        self.assertLessEqual(keep - checked, {628, 665})
        elide = {i for i, pair in annotations.items() if pair == ("elide", False)}
        # Conservative checks are allowed by §10.5. Detect new missed
        # opportunities without requiring today's extras to stay forever.
        extra = {36, 48, 73, 160, 165, 177, 186, 209, 225, 239, 351, 354, 412, 419, 437, 463,
                 494, 510, 515, 543, 546, 605, 614, 624, 681, 703, 706, 714, 716, 834, 852}
        self.assertEqual(len(elide), 68)
        self.assertLessEqual(elide & checked, extra)

        # Slice guards carry no source line. Compile each annotated
        # function alone, with an unknown caller, to locate its guards.
        slices = {i for i, (_, is_slice) in annotations.items() if is_slice}
        for match in re.finditer(r"^fn (\w+).*?^\}", src, re.M | re.S):
            start = src.count("\n", 0, match.start()) + 1
            lines = slices.intersection(range(start, start + len(match[0].splitlines())))
            if not lines:
                continue
            with self.subTest(function=match[1]):
                code = self.emitted("export " + match[0] + "\nfn main() {}", "-O2")
                count = code.count('g_panic("slice bounds out of range")')
                required = sum(annotations[i][0] == "keep" for i in lines)
                self.assertGreaterEqual(count, required)
                # Full slices and the guarded head have no explicit check.
                allowed = len(lines - {137, 185})
                self.assertLessEqual(count, allowed)
                slices.difference_update(lines)
        self.assertFalse(slices)

    def test_append_result(self):
        src = """
            fn make(n:i64) -> i64[>..] { return [n,n+1]; }
            fn main() { var x = make(4); x.append(make(7)); print(x); }
        """
        code = self.emitted(src)
        self.assertIn("=g_append_begin(g_v", code)
        run = code.split("=g_append_begin(g_v", 1)[1].split("g_append_finish(g_v", 1)[0]
        self.assertNotIn("g_map_", run)
        self.assertNotIn("g_append_fixed_nn(g_v", code)
        self.assertEqual(len(re.findall(r"g_init_\d+\(g_ref\(&g_[sv]\d+\),g_base\+", code)), 1)
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "[4, 5, 7, 8]\n")

    def test_git_packages(self):
        # A local repository exercises real Git refs without a network.
        repo = self.work / "origin"
        repo.mkdir()

        def git(*args):
            result = subprocess.run(
                ["git", "-c", "user.name=Spec", "-c", "user.email=spec@example.org",
                 "-c", "commit.gpgsign=false", *args],
                cwd=repo, check=True, capture_output=True, text=True,
            )
            return result.stdout.strip()

        git("init", "-q")
        (repo / "tool.goose").write_text("""
            import .detail;
            deprecated "use fresh" fn stale() -> i64 { return detail(); }
            fn wrapped() -> i64 { return stale(); }
        """)
        (repo / "detail.goose").write_text("fn detail() -> i64 { return 7; }")
        git("add", ".")
        git("commit", "-qm", "first")
        git("tag", "v1")
        (repo / "detail.goose").write_text("fn detail() -> i64 { return 8; }")
        git("commit", "-qam", "second")
        git("tag", "v2")
        git("branch", "feature/stable")
        commit = git("rev-parse", "--short", "HEAD")
        url = repo.as_uri()
        requirement = self.work / "other.goose"
        requirement.write_text(f'import tool from "{url}@v2";')
        src = f'import other; import tool from "{url}@v1"; fn main() {{ print(wrapped()); }}'
        with patch.dict(os.environ, GOOSE_HOME=str(self.work / "cache")):
            warnings = self.compile(src, "--check", "--jobs", "4")
            self.assertIn("different ref: v2", warnings)
            self.assertNotIn("deprecated", warnings)
            for ref in (commit, "feature/stable"):
                self.execute(self.native(src.replace("@v1", "@" + ref)), "8\n")
            repo.rename(self.work / "offline")
            self.execute(self.native(src), "7\n")
            self.assertIn("stale is deprecated", self.compile(src.replace("wrapped()", "stale()"), "--check"))
            requirement.write_text('import tool from "org/elsewhere@v1";')
            self.assertIn("different source", self.compile(src, "--check", success=False))
            missing = self.compile("import other; fn main() {}", "--check", success=False)
            self.assertIn('import tool from "org/elsewhere@v1";', missing)

    def test_main_thread_package(self):
        from scripts.build_sidecar import settings

        package = self.work / "api"
        package.mkdir()
        (package / "api.goose").write_text('import .calls; fn wrapper() { invoke(); }')
        sidecar = package / "api.build"
        sidecar.write_text('/* main_thread_only = false; */ main_thread_only = true;')
        settings(sidecar)
        for decl in ("extern fn invoke();", 'extern "graphics" { fn invoke(); }'):
            with self.subTest(decl=decl):
                (package / "calls.goose").write_text(decl)
                src = 'import api from "./api"; fn main() { wrapper(); }'
                self.compile(src, "--check", "--target", "native")
                src += " thread_fn worker() { wrapper(); }"
                self.assertIn("main_thread_only", self.compile(src, "--check", success=False))
                sidecar.write_text("main_thread_only = false;")
                self.compile(src, "--check")
                sidecar.write_text("main_thread_only = true;")

    def test_pool_base_and_relative_distance(self):
        src = """
            struct Node { v:i64, next: Node&<u32>?, p: Node&<u32 in pool>? }
            var pool: Node[>..] = [];
            fn main() {
                pool.push(Node{v:2});
                pool.push(Node{v:3});
                pool[0].next .= pool[1];
                pool[1].p .= pool[0];
                let n=pool[1].p;
                let other=pool[0].next;
                if n && other {print(n.v,other.v);}
            }
        """
        for level in ("-O0", "-O2"):
            code = self.emitted(src, level)
            self.assertEqual(len(re.findall(r"const GRef g_origin0=g_pool_origin_\d+\(\);", code)), 1)
            self.assertRegex(code, r"g_relative_store\(g_v\d+,g_v\d+,4,1,g_origin0,")
            self.assertRegex(code, r"g_relative_load\(g_v\d+,4,1,g_origin0\)")
            self.assertRegex(code, r"g_relative_store_local\(g_v\d+,g_v\d+,4,1,")
            self.execute(self.native(src, args=(level,)), "23\n")
        self.compile(src, "--target", "native", "--stack-reserve", "4G", "-o", "large.c")
        self.assertNotIn("g_relative_store_local(g_v", (self.work / "large.c").read_text())

    def test_root_descriptor(self):
        src = self.upstream("codegen/root_parameter_identity")
        code = self.emitted(src)
        self.assertIn("typedef struct {GRef fields[3];}", code)
        self.assertRegex(code, r"g_s\d+\.fields\[2\]=g_ref\(g_field_")
        self.assertRegex(code, r"g_component\(g_v\d+,16\)")
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "root parameter identity: ok\n")

    def test_append_run(self):
        src = self.upstream("codegen/append_destination_storage")
        for level in ("-O0", "-O2"):
            code = self.emitted(src, level)
            self.assertIn("=g_append_begin(g_v", code)
            self.assertIn("g_append_finish(g_v", code)
            self.assertNotIn("g_append_fixed(g_v", code)
            self.execute(self.native(src, args=(level,)), "")
            # One receiver for three conditional calls returning limited,
            # variable and grow-only arrays, including a zero-length run.
            mixed = self.emitted(self.upstream("codegen/append_constructed_results"), level)
            self.assertEqual(mixed.count("=g_append_begin(g_v"), 3)
            self.assertEqual(mixed.count("g_append_finish(g_v"), 3)
            self.assertEqual(len(re.findall(r"g_init_\d+\(g_ref\(&g_[sv]\d+\),g_base\+", mixed)), 1)

    def test_variable_record_roundtrip(self):
        src = (SPEC / "variable-roundtrip.goose").read_text()
        expected = "true 2 -23\nfalsefalsefalse 000\n"
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), expected)
            for args in ([], ["--wasm-memory64"]):
                self.compile(src, "--target", "wasm-direct", level, *args, "-o", "main.wasm")
                result = self.run_wasm()
                self.assertEqual((result.returncode, result.stdout), (0, expected), result.stderr)

    def test_member_parameters_and_fixed_outputs(self):
        code = self.emitted(self.upstream("codegen/member_parameters"))
        # walk takes two slices separated by a depth and an owner reference.
        members = r"GRef g_parameter_(\d+)_base,int64_t g_parameter_\1_len"
        self.assertRegex(code, rf"g_fn\d+\({members},g_t\d+ g_s\d+,g_t\d+ g_s\d+,"
                               r"GRef g_parameter_(\d+)_base,int64_t g_parameter_\2_len\)")
        src = """
            struct Pair { x:i64, y:i64 }
            fn both(x:i64)-> Pair,i64,Pair { return Pair{x,2},x,Pair{3,x}; }
            fn main(){ let a,k,c=both(7); print(a.x,k,c.y); }
        """
        self.assertRegex(self.emitted(src), r"(g_t\d+) g_fn\d+\(g_t\d+ g_s\d+,g_t\d+ \*g_out1,\1 \*g_out2\)")
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "777\n")

    def test_hidden_argument_order(self):
        src = """
            fn main() {
                var a: i64 = 10;
                fn add(n: i64) -> i64[>..] { return [a, n]; }
                var out = add(3);
                a = 9;
                out.append(add(4));
                print(out);
            }
        """
        code = self.emitted(src)
        signature = r"^G_L\d+ (g_t\d+) (g_fn\d+)\(g_t\d+ g_s\d+,GClosure \*g_env,\1 \*g_into\)"
        fn = re.search(signature, code, re.M)[2]
        self.assertEqual(len(re.findall(rf"={fn}\(g_v\d+,g_v\d+,&g_v\d+\);", code)), 2)
        for level in ("-O0", "-O2"):
            self.execute(self.native(src, args=(level,)), "[10, 3, 9, 4]\n")


if __name__ == "__main__":
    unittest.main()
