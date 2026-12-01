#!/usr/bin/env python3
"""Prefault the first two immutable packets while the prepare worker runs."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("!independent_complete || prelude_only || three_checkpoints || !second",
        "!independent_complete || prelude_only || !second")
replace("""    AdoptionPrep *prepared = &adoption_prep[stream_stage == 1];
    join_adoption_prep(prepared, false);
    if (prepared->view) {
        append_parent_view = prepared->view;
        prepared->view = NULL;
        if (freeze_appends && stream_stage == 1) remap_append_patches();
        return true;
    }""", """    // The second slot belongs to complete, which shares its stream
    // stage with prepare. Prepare owns a separate append file.
    if (!three_checkpoints || stream_target != 1028544) {
        AdoptionPrep *prepared = &adoption_prep[stream_stage == 1];
        join_adoption_prep(prepared, false);
        if (prepared->view) {
            append_parent_view = prepared->view;
            prepared->view = NULL;
            if (freeze_appends && stream_stage == 1) remap_append_patches();
            return true;
        }
    }""")
output.write_text(text)
