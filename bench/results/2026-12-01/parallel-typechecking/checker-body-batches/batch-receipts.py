#!/usr/bin/env python3
"""Install the late batch's two recorded bodies through ordered transfer guards."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()
anchor = '    transfer_install = getenv("GOOSE_ENGINE_TRANSFER_INSTALL") != NULL;\n    transfer_stop = getenv("GOOSE_ENGINE_TRANSFER_STOP") != NULL;'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + r'''
    if (getenv("GOOSE_ENGINE_BATCH_RECEIPTS")) {
        const int64_t selected[] = {969825, 1005099};
        transfer_remaining = sizeof selected / sizeof selected[0];
        for (size_t i = 0; i < transfer_remaining; ++i) {
            TransferState *state = &transfer_states[i];
            state->fn = selected[i];
            char *name = NULL;
            SPARSE_REQUIRE(asprintf(&name, "%s.%" PRId64, path, state->fn) >= 0);
            transfer_open(state, name);
            free(name);
        }
        return;
    }''')
target.write_text(text)
