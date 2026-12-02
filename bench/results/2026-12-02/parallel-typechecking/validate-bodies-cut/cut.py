#!/usr/bin/env python3
"""Allow the live two-worker experiment at the earlier validation call."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
value = source.read_text()
old = 'SPARSE_REQUIRE(node == 9721 &&'
new = 'SPARSE_REQUIRE((node == 9721 || (node == 635492 && target == 189882)) &&'
assert value.count(old) == 2
output.write_text(value.replace(old, new))
