#!/usr/bin/env python3
"""The clean-up pass over finished Wasm bodies (selfhost/tidy.goose) keeps what programs do and shortens them."""
from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

import tidy_fuzz


class TidyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.work = Path(cls.directory.name)
        cls.tidy = tidy_fuzz.build(cls.work)

    @classmethod
    def tearDownClass(cls):
        cls.directory.cleanup()

    def check(self, count, steps, functions, size):
        report = tidy_fuzz.compare(self.tidy, self.work, range(count), steps, functions)
        self.assertEqual(report['different'], [])
        self.assertEqual(report['modules'], count)
        self.assertLess(report['after'], report['before'] * size)

    def test_random_modules(self):
        self.check(200, [20, 60, 160], 12, .87)

    def test_random_short_functions(self):
        self.check(800, [10, 16, 24], 2, .87)


if __name__ == '__main__':
    unittest.main()
