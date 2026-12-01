#!/usr/bin/env python3
"""Restore writable coordinator PTEs in batches after the worker releases them."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('''    uint64_t launch, launched, demand, returned;
    EngineTape tape[2];''', '''    uint64_t launch, launched, demand, returned;
    unsigned node_copy_ready;
    EngineTape tape[2];''')
replace('''static uint8_t *engine_node_flags;''', '''static uint8_t *engine_node_flags;
static uint8_t *engine_node_parent_writes;
static unsigned engine_node_poll;''')
replace('''    SPARSE_REQUIRE(fgetc(file) == EOF && fclose(file) == 0);
}

static void engine_node_parent(void) {''', '''    SPARSE_REQUIRE(fgetc(file) == EOF && fclose(file) == 0);
    const char *writes = getenv("GOOSE_ENGINE_NODE_PREFAULT");
    if (!writes) return;
    SPARSE_REQUIRE(engine_node_mode == NODE_COPY);
    engine_node_parent_writes = malloc(engine_node_count);
    SPARSE_REQUIRE(engine_node_parent_writes);
    file = fopen(writes, "re");
    SPARSE_REQUIRE(file && fread(engine_node_parent_writes, 1, engine_node_count, file) == engine_node_count);
    SPARSE_REQUIRE(fgetc(file) == EOF && fclose(file) == 0);
}

static void engine_node_parent(void) {''')
replace('''    SPARSE_REQUIRE(mremap(copy, bytes, bytes, MREMAP_MAYMOVE | MREMAP_FIXED, target) == target);
    fprintf(stderr,''', '''    SPARSE_REQUIRE(mremap(copy, bytes, bytes, MREMAP_MAYMOVE | MREMAP_FIXED, target) == target);
    __atomic_store_n(&engine_join->node_copy_ready, 1, __ATOMIC_RELEASE);
    fprintf(stderr,''')
anchor = 'static void engine_node_child(void) {'
replace(anchor, Path(__file__).with_name('prefault.c').read_text() + '\n' + anchor)
replace('''    if (!engine_join || engine_done || fn < 0) return false;
    bool demand''', '''    if (!engine_join || engine_done || fn < 0) return false;
    if (engine_node_parent_writes && !engine_side) engine_node_prefault();
    bool demand''')
target.write_text(text)
