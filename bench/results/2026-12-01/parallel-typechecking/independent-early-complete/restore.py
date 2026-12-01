"""Repair the coordinator's huge-page layout after both independent workers exit."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()
before = '''        if (three_checkpoints && target == 1028544 && install_mode == 2)
            restore_prepare_pages(p, c);'''
after = '''        if (install_mode == 2 && ((three_checkpoints && target == 1028544) ||
                                 (payload_root && independent_complete && stream_stage == 1)))
            restore_prepare_pages(p, c);'''
assert code.count(before) == 1
destination.write_text(code.replace(before, after))
