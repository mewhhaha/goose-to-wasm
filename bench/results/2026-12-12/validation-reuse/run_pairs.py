"""Use the existing comparison harness. The 'slim' column denotes reuse."""
import os
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'lifetime-ops'))
import compare

compare.BASE = 'b89e7f330d55c9962adb20c4772101b66575433a'
compare.HERE = here
os.environ['GOOSEW_DAEMON'] = '0'
step, directory, baseline, candidate, host, rounds, *modes = sys.argv[1:]
work, before, after, runner = map(lambda arg: Path(arg).resolve(), (directory, baseline, candidate, host))
if step == 'prepare':
    compare.prepare(work, before)
elif step == 'time':
    compare.compare(work, runner, before, after, modes, int(rounds))
else:
    raise ValueError(step)
