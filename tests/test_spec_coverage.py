"""Check the hand-maintained Goose spec map against the frozen contracts."""
from collections import Counter, defaultdict
from functools import cache
import json
from pathlib import Path
import re
import unittest

TESTS = Path(__file__).resolve().parent
MAP = TESTS.parent / "docs/SPEC_COVERAGE.md"
COLUMNS = ("groups", "mapped", "partial", "gap", "known", "native", "wasm-direct", "reject")
RUNS = {
    frozenset(): "—",
    frozenset(["native"]): "N · ·",
    frozenset(["wasm-direct"]): "· 32 64",
    frozenset(["native", "wasm-direct"]): "N 32 64",
}


def contracts(filename):
    return json.loads((TESTS / "conformance" / filename).read_text())


@cache
def methods(filename):
    return set(re.findall(r"^    def (test_\w+)\(", (TESTS / filename).read_text(), re.M))


def case_label(case):
    if case["phase"] in ("run", "success"):
        label = {"native": "N", "wasm-direct": "W"}[case["target"]]
        if case["expect"]["exit"] != 0:
            label += "!"
        return label
    return {"parse-error": "P−", "type-error": "T−", "tokens": "F", "parse": "F", "check": "F"}[case["phase"]]


class SpecCoverage(unittest.TestCase):
    def test_map(self):
        manifest = contracts("cases.json")
        cases = {case["id"]: case for case in manifest["cases"]}
        pin = manifest["upstream"]
        spec = f"{pin['repository']}/blob/{pin['revision']}/docs/goose_spec.md?plain=1"
        failures = defaultdict(set)
        for width, filename in [(32, "known-gaps.json"), (64, "known-gaps-memory64.json")]:
            for name, level in contracts(filename)["gaps"]:
                self.assertIn(level, cases[name]["levels"])
                failures[name].add(width)

        expected = {}
        counts = defaultdict(Counter)
        cited = set()
        lines = []
        gap_index = []
        gaps = []
        for number, line in enumerate(MAP.read_text().splitlines(), 1):
            if line.startswith("## Chapter "):
                chapter = line.split()[-1]
            if line.startswith("| [§"):
                gap_index.extend(map(int, re.findall(r"L(\d+)", line.split("|")[1])))
            if line.startswith("| **Total**") or re.match(r"^\| \[([0-9]+|C)\]\(#chapter-", line):
                cells = line.split("|")
                key = cells[1].strip().split("]")[0].lstrip("[")
                expected[key] = list(map(int, cells[2:-1]))
            if not re.match(r"^\| \[\d+–", line):
                continue
            with self.subTest(line=number):
                link, rule, runs, evidence, review = line[2:-2].split(" | ")
                first, last = map(int, link[1:].split("]")[0].split("–"))
                self.assertEqual(link, f"[{first}–{last}]({spec}#L{first}-L{last})")
                self.assertLessEqual(first, last)
                lines.extend(range(first, last + 1))
                self.assertTrue(rule)
                targets = set()
                known = set()
                reject = False
                for ref in evidence.split("<br>"):
                    if ref == "—":
                        self.assertEqual(evidence, ref)
                        continue
                    if ref.startswith("[") and ".c]" in ref:
                        native = re.fullmatch(r"\[(\w+\.c)\]\(\.\./native/tests/\1\)", ref)
                        self.assertIsNotNone(native, ref)
                        source = TESTS.parent / "native/tests" / native[1]
                        self.assertIn("int main(", source.read_text())
                        continue
                    if ref.startswith("["):
                        unit = re.fullmatch(r"\[(test_\w+)\]\(\.\./tests/(test_\w+\.py)\)", ref)
                        self.assertIsNotNone(unit, ref)
                        self.assertIn(unit[1], methods(unit[2]))
                        continue
                    label, name = ref.split(" ", 1)
                    self.assertRegex(name, r"^`[^`]+`$")
                    name = name[1:-1]
                    case = cases[name]
                    cited.add(name)
                    self.assertEqual(label, case_label(case), name)
                    known.update(failures.get(name, ()))
                    if case["phase"] in ("run", "success"):
                        targets.add(case["target"])
                    if case["phase"] in ("parse-error", "type-error"):
                        reject = True
                self.assertEqual(runs, RUNS[frozenset(targets)])
                if review.startswith("Excluded,"):
                    self.assertEqual(evidence, "—")
                    continue
                tally = counts[chapter]
                tally["groups"] += 1
                tally.update(targets)
                tally["reject"] += reject
                if known:
                    for width in known:
                        self.assertIn(f"**Known W{width} failure**", review)
                    tally["known"] += 1
                elif evidence == "—":
                    self.assertTrue(review.startswith("**Gap** "))
                    gaps.append(first)
                    tally["gap"] += 1
                elif review.startswith("**Partial** "):
                    tally["partial"] += 1
                else:
                    self.assertEqual(review, "—")
                    tally["mapped"] += 1

        # Safety through chapter 12, then the normative C appendix at this pin.
        self.assertEqual(lines, [*range(32, 5001), *range(5273, 5418)])
        self.assertCountEqual(gaps, gap_index)
        self.assertFalse(failures.keys() - cited)
        counts["**Total**"] = sum(counts.values(), Counter())
        self.assertEqual(expected, {k: [row[col] for col in COLUMNS] for k, row in counts.items()})


if __name__ == "__main__":
    unittest.main()
