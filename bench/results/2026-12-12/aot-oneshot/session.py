"""Check that the ordinary export still retains compiled functions for repeated builds."""

import ctypes as c
import os
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

os.environ["WTIME_AOT_TIMINGS"] = "1"
lib = c.CDLL(sys.argv[1])
wasm = Path(sys.argv[2]).read_bytes()
lib.goose_wtime_session_new.restype = c.c_void_p
lib.goose_wtime_session_free.argtypes = [c.c_void_p]
emit = lib.goose_wtime_emit_elf
emit.argtypes = [c.c_void_p, c.c_int32, c.c_int32, c.c_int32] + [
    c.c_char_p,
    c.c_size_t,
] * 4
with tempfile.TemporaryDirectory() as work:
    session = lib.goose_wtime_session_new()
    try:
        for i in range(2):
            target = Path(work) / f"result-{i}"
            path = os.fsencode(target)
            err = c.create_string_buffer(1024)
            rc = emit(
                session,
                0,
                2,
                7,
                None,
                0,
                wasm,
                len(wasm),
                path,
                len(path),
                err,
                len(err),
            )
            if rc:
                raise RuntimeError(err.value)
            digest = sha256(target.read_bytes()).hexdigest()
            print(digest, flush=True)
            if digest != sys.argv[3]:
                raise RuntimeError("Unexpected executable")
    finally:
        lib.goose_wtime_session_free(session)
