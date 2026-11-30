#!/usr/bin/env python3
"""Record host CPU pressure around each timing sample."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()

anchor = "rows = []\n"
assert source.count(anchor) == 1
source = source.replace(anchor, """def cpu_pressure_total_us():
    with Path('/proc/pressure/cpu').open() as stream:
        category, *fields = stream.readline().split()
    assert category == 'some'
    return int(next(field.split('=', 1)[1] for field in fields if field.startswith('total=')))


""" + anchor)
anchor = "        with (out.open('wb') if kind == 'ir' else open(os.devnull, 'wb')) as stdout:"
assert source.count(anchor) == 1
source = source.replace(anchor, "        pressure_before = cpu_pressure_total_us()\n" + anchor)
anchor = "        row = dict(arm=mode, jobs=jobs, kind=kind, round=index, wall_ns=wall,"
assert source.count(anchor) == 1
source = source.replace(anchor, anchor + "\n                   cpu_pressure_us=cpu_pressure_total_us() - pressure_before,")
args.output.write_text(source)
