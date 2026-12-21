"""Small, offline checks of the differential harness and its failure boundaries."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests import differential_runner as runner
from tests.differential.generate import generate, Scope
from tests.differential.interactions import expanded, equivalent, REQUIRES
from tests.differential.matrix import CONFIGS, trap, warnings
from tests.differential.reduce import exception_key, reduce_case


def rows():
    return [dict(config=key, warnings={}, stdout='7\n', exit=0, phase='run', trap=None) for key in CONFIGS]


class Differential(unittest.TestCase):
    def test_inventory(self):
        cases = runner.baseline()
        self.assertEqual(len(cases), 560)
        self.assertEqual(len(CONFIGS), 8)
        self.assertEqual(sum(c['historical']['native']['phase'] == 'run' for c in cases), 534)
        self.assertTrue(all(set(c['historical']) == {'native', 'wasm-direct'} for c in cases))

    def test_deterministic_generation(self):
        cases = generate(100, 33)
        self.assertEqual(generate(100, 33), cases)
        self.assertNotEqual(generate(1, 34)[0]['source'], cases[0]['source'])
        self.assertEqual(len({c['source'] for c in cases}), len(cases))
        self.assertEqual({c['intent'] for c in cases}, {'run', 'trap', 'type-error'})

    def test_historical_diagnostics(self):
        case = next(c for c in runner.baseline() if 'diagnostic_contains' in c['historical']['native'])
        observed = rows()
        for row in observed:
            row.update(exit=1, stdout='', trap='out of bounds', steps=[dict(stderr='array index out of bounds')])
        self.assertEqual(runner.differences(case, observed), [])
        observed[-1]['steps'][0]['stderr'] = 'out of bounds'
        self.assertEqual(runner.differences(case, observed), ['wasm64-O2:historical-diagnostic'])

    def test_borrow_scope(self):
        scope = Scope(None)
        scope.bind('xs', 'i64[>..]', owner=True)
        with scope.borrow('view', 'xs', 'const i64[:]'):
            with self.assertRaises(AssertionError):
                scope.destination('xs')
        self.assertNotIn('view', scope.types)
        self.assertEqual(scope.destination('xs'), 'xs')

    def test_equivalence_preconditions(self):
        self.assertEqual(sum('equivalent_to' in c for c in expanded(1)), len(REQUIRES))
        controls = next(c for c in expanded(1) if c['family'] == 'controls')
        self.assertEqual(len(runner.differences(controls, rows())), 8)
        examples = controls['expected_stdout'].splitlines()
        self.assertEqual(len(examples), len(REQUIRES))
        for line in examples:
            left, right = line.split()
            self.assertNotEqual(left, right)
        # Removing any fact (fresh name, absence of mutation, etc.) is unsafe.
        for kind, facts in REQUIRES.items():
            for fact in facts:
                with self.subTest(kind=kind, missing=fact), self.assertRaises(ValueError):
                    equivalent(kind, facts - {fact}, 'a', 'b')

    def test_output_warning_trap_and_status(self):
        for key, value in [('exit', 1), ('stdout', '\udcff\x00'), ('trap', 'capacity'),
                           ('phase', 'parse-error'), ('warnings', {'copied': 1})]:
            observed = rows()
            observed[-1][key] = value
            self.assertEqual(runner.differences({}, observed), ['wasm64-O2:' + key])
        self.assertEqual(trap('goose runtime error: index 3 out of bounds'), 'out of bounds')
        self.assertEqual(warnings('a: warning: redundant cast\nb: warning: redundant cast'), {'redundant': 2})

    def test_expected_rejection_and_intent(self):
        observed = rows()
        for row in observed:
            row.update(phase='type-error', exit=1, stdout='')
        self.assertEqual(runner.differences({'intent': 'type-error'}, observed), [])
        self.assertEqual(len(runner.differences({'intent': 'run'}, observed)), 8)

    def test_decisions_are_exact(self):
        case = dict(id='sample', source='a')
        observed = rows()
        observed[-1]['warnings'] = {'copied': 1}
        issues = runner.differences(case, observed)
        old = {'sample': dict(fingerprint=exception_key(case, observed), issues=issues)}
        self.assertTrue(runner.audit(case, observed, issues, old))
        self.assertFalse(runner.audit(dict(case, source='b'), observed, issues, old))
        observed[-1]['warnings']['copied'] = 2
        self.assertFalse(runner.audit(case, observed, issues, old))

    def test_reducer_preserves_wrong_output(self):
        def observe(case):
            out = rows()
            if 'print(' not in case['source']:
                out[-1]['phase'] = 'parse-error'
            else:
                out[-1]['stdout'] = '8\n'
            return out
        result = reduce_case(dict(source='let x=10;\nprint(12);\n', stdin='data'),
                             observe, runner.differences, 30)
        self.assertTrue(result['stable'])
        self.assertEqual(result['reduced'], dict(source='print(0);\n', stdin=''))

    def test_exit_codes_and_replay(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(runner, 'tools', return_value=({}, {})):
            base = Path(temp)
            def run(name, *args):
                with patch('sys.argv', ['runner', *args, '--output', str(base / name)]):
                    return runner.main()
            with patch.object(runner, 'matrix', return_value=rows()):
                self.assertEqual(run('good', 'generate', '--count', '1'), 0)
            mismatch = rows()
            mismatch[-1]['stdout'] = '8\n'
            with patch.object(runner, 'matrix', return_value=mismatch):
                self.assertEqual(run('bad', 'replay', '--run', str(base / 'good')), 1)
                bundle, = (base / 'bad/failures').glob('*/case.json')
                self.assertIn('--filter', json.loads(bundle.read_text())['replay'])
                self.assertEqual(run('repeat', 'replay', '--run', str(base / 'bad')), 1)
                mismatch[-1]['phase'] = 'timeout'
                self.assertEqual(run('missing', 'replay', '--run', str(base / 'good')), 2)
            (base / 'bad/manifest.jsonl').write_text('{}')
            with self.assertRaises(SystemExit) as failure, patch('sys.stderr'):
                run('corrupt', 'replay', '--run', str(base / 'bad'))
            self.assertEqual(failure.exception.code, 2)

    def test_paired_change_fails_even_when_backends_agree(self):
        def observe(case, files, timeout):
            result = rows()
            if 'equivalent_to' in case:
                for row in result:
                    row['stdout'] = '8\n'
            return result
        with tempfile.TemporaryDirectory() as temp, patch.object(runner, 'tools', return_value=({}, {})), \
                patch.object(runner, 'matrix', side_effect=observe), \
                patch('sys.argv', ['runner', 'expand', '--filter', 'rename', '--output', temp+'/run']):
            self.assertEqual(runner.main(), 1)
            diff = json.loads((Path(temp)/'run/differences.json').read_text())
            self.assertEqual(len(diff['rename/b/1']), 8)
