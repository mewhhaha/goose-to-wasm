"""Decode the debugger metadata independently from the wtime reader."""
import unittest

from tests import goose_stats

SOURCE = """fn score(depth: i64, high: bool) -> i64 {
    var total: i64 = 0;
    for i in 3 {
        let cost = depth + i;
        if high {
            let weight: f32 = 1.5;
            total += if i == 1 { cost * 2 } else { cost };
        }
    }
    return total;
}
fn main() {
    let n = score(7, true);
    print(n);
}
"""


def decode(payload):
    pos = 0

    def number():
        nonlocal pos
        value, pos = goose_stats.uleb(payload, pos)
        return value

    def name():
        nonlocal pos
        size = number()
        pos += size
        return payload[pos - size:pos].decode()

    assert name() == "goose.debug.v2"
    while pos < len(payload):
        path, line, index, function, entry, text = name(), number(), number(), name(), number(), name()
        symbols = []
        while slot := number():
            symbols.append((name(), slot - 1, number(), number()))
        yield path, line, index, function, entry, text, symbols
    assert pos == len(payload)


class DebugMap(goose_stats.Compile, unittest.TestCase):
    def test_scoped_scalar_slots_and_source(self):
        module, _ = self.compile(0, text=SOURCE, flags=("--wasm-debug-map",))
        data = module.read_bytes()
        self.assertIn(b"debug_point", data)
        maps = [p for k, p in goose_stats.sections(data) if k == 0 and b"goose.debug." in p]
        self.assertEqual(len(maps), 1)
        rows = list(decode(maps[0]))
        self.assertEqual(sorted(row[1] for row in rows), [2, 3, 4, 5, 6, 7, 10, 13, 14])
        self.assertEqual({row[3] for row in rows if row[4]}, {"score", "main"})
        self.assertEqual(sum(row[4] for row in rows), 2)
        self.assertEqual(len({row[2] for row in rows}), 2)
        by_line = {}
        for path, line, _, function, _, text, symbols in rows:
            self.assertTrue(path.endswith("main.goose"))
            self.assertEqual(text, SOURCE.splitlines()[line - 1])
            self.assertEqual(function, "score" if line <= 10 else "main")
            self.assertEqual(len({s[3] for s in symbols}), len(symbols))
            by_line[line] = {name: (slot, kind, key) for name, slot, kind, key in symbols}
        self.assertEqual(by_line[2]["depth"][:2], (0, 5))
        self.assertEqual(by_line[2]["high"][:2], (1, 1))
        self.assertEqual(set(by_line[4]), {"depth", "high", "total", "i"})
        self.assertEqual(set(by_line[7]), {"depth", "high", "total", "i", "cost", "weight"})
        self.assertEqual(by_line[7]["weight"][1], 10)
        self.assertEqual(by_line[7]["total"], by_line[10]["total"])
        self.assertEqual(set(by_line[10]), {"depth", "high", "total"})
        self.assertEqual(set(by_line[13]), set())

    def test_ordinary_compilation_has_no_probes(self):
        for opt in (0, 2):
            module, _ = self.compile(opt, text=SOURCE)
            self.assertNotIn(b"goose.debug.", module.read_bytes())
            self.assertNotIn(b"debug_point", module.read_bytes())

    def test_numbers_wherever_they_are(self):
        src = """struct P { x: i64 }
fn bump(n: i64&) { n += 1; }
fn twice<T>(a: T) -> T {
    return a + a;
}
fn main() {
    var n = 1;
    bump(n);
    let p = P { x: n }; let f = twice(1.5);
    [n, 5].each() { v =>
        print(v, p.x, f);
    };
}
fn each<F>(xs: i64[:]) { for x in xs { F(x); } }
"""
        module, _ = self.compile(0, text=src, flags=("--wasm-debug-map",))
        data = next(p for k, p in goose_stats.sections(module.read_bytes()) if k == 0 and b"goose.debug." in p)
        rows = {r[1]: r for r in decode(data)}
        names = lambda line: [(s[0], s[2]) for s in rows[line][6]]
        self.assertEqual(names(8), [("n", 5)])      # kept in memory, as `bump` writes it
        self.assertEqual(names(4), [("a", 11)])
        self.assertEqual(names(11), [("f", 11), ("v", 5)])
        self.assertEqual(names(8)[0], names(9)[0])

    def test_shadowed_locals_keep_separate_identities(self):
        src = """fn main() {
    var count: i32 = 7;
    if count > 0 {
        let count: u64 = 11;
        print(count); // Héllo
    }
    count++;
    print(count);
}
"""
        module, _ = self.compile(0, text=src, flags=("--wasm-debug-map", "--wasm-memory64"))
        data = next(p for k, p in goose_stats.sections(module.read_bytes()) if k == 0 and b"goose.debug." in p)
        rows = {r[1]: r for r in decode(data)}
        outer, inner = rows[5][6]
        self.assertEqual([outer[0], inner[0]], ["count", "count"])
        self.assertEqual([outer[2], inner[2]], [4, 9])
        self.assertNotEqual(outer[3], inner[3])
        self.assertEqual(rows[7][6], [outer])
        self.assertTrue(rows[5][5].isascii() and rows[5][5].isprintable())
