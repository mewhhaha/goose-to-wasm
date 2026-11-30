#!/usr/bin/env python3
"""Check whether independently appended node extras have the same relocated value."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new, 1)


replace(
    "    if (checkpoint_stop >= 0) checkpoint_alias_extras();",
    """    if (checkpoint_stop >= 0 ||
        (ordered_prelude_mode && getenv("GOOSE_NATIVE_DIRECT_EXTRA_ALIASES")))
        checkpoint_alias_extras();""",
)
replace(
    """            SPARSE_REQUIRE(!cell32(dest.data, (size_t)key * 4));
            state_put32(dest.data, (size_t)key * 4, i + 1);""",
    """            int32_t prior = cell32(dest.data, (size_t)key * 4);
            if (prior) {
                const uint8_t *ordered = extras.data + (size_t)(prior - 1) * 32;
                const uint8_t *row = extras.data + (size_t)i * 32;
                fprintf(stderr, "LIVE_EXTRA_DUPLICATE %" PRId64 " %d %" PRId64,
                        key, prior - 1, i);
                for (size_t b = 0; b < 32; ++b)
                    if (ordered[b] != row[b]) fprintf(stderr, " %zu:%u:%u", b, ordered[b], row[b]);
                fputc('\\n', stderr);
            }
            SPARSE_REQUIRE(!prior);
            state_put32(dest.data, (size_t)key * 4, i + 1);""",
)
args.output.write_text(source)
