"""Launch a command with transparent huge pages disabled for its processes."""
import ctypes
import os
import sys

libc = ctypes.CDLL(None, use_errno=True)
PR_SET_THP_DISABLE = 41
if libc.prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0) != 0:
    raise OSError(ctypes.get_errno(), "PR_SET_THP_DISABLE")
os.execvp(sys.argv[1], sys.argv[1:])
