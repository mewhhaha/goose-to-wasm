#!/usr/bin/env python3
"""Measure the deadline with an optimistic but validated prepare root list."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('source', type=Path)
p.add_argument('output', type=Path)
args = p.parse_args()
source = args.source.read_text()


def replace(needle, replacement):
    global source
    count = source.count(needle)
    if count != 1:
        raise ValueError(f'expected one match, found {count}: {needle}')
    source = source.replace(needle, replacement)


replace('static bool deferred_prepare_prefix, installed_prepare_prefix;', '''static bool deferred_prepare_prefix, installed_prepare_prefix;
static bool predict_prepare_prefix;
static int32_t predicted_prepare_roots[PREFIX_LENGTH];''')
replace('''    record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                              &prepare_inputs->prefix_published);
    SPARSE_REQUIRE(prepare_root_head(c, value) == prepare_symbol_base);''', '''    if (predict_prepare_prefix) {
        SPARSE_REQUIRE(sizeof prefix_roots == sizeof predicted_prepare_roots);
        memcpy(predicted_prepare_roots, prefix_roots, sizeof predicted_prepare_roots);
        if (getenv("GOOSE_NATIVE_PREPARE_PREDICTION_MISS")) {
            int32_t last = predicted_prepare_roots[PREFIX_LENGTH - 1];
            predicted_prepare_roots[PREFIX_LENGTH - 1] = predicted_prepare_roots[PREFIX_LENGTH - 2];
            predicted_prepare_roots[PREFIX_LENGTH - 2] = last;
        }
        fprintf(stderr, "LIVE_PREP_PREDICT %llu\\n", (unsigned long long)delta_ns());
    } else {
        record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                                  &prepare_inputs->prefix_published);
    }
    const int32_t *prefix = predict_prepare_prefix ? predicted_prepare_roots : prepare_inputs->prefix;
    SPARSE_REQUIRE(prepare_root_head(c, value) == prepare_symbol_base);''')
replace('''        const int32_t root = prepare_inputs->prefix[i];''', '''        const int32_t root = prefix[i];''')
replace('''    three_checkpoints = getenv("GOOSE_NATIVE_THREE_CHECKPOINTS") != NULL;''', '''    three_checkpoints = getenv("GOOSE_NATIVE_THREE_CHECKPOINTS") != NULL;
    predict_prepare_prefix = getenv("GOOSE_NATIVE_PREDICT_PREPARE_PREFIX") != NULL;
    SPARSE_REQUIRE(!predict_prepare_prefix || (three_checkpoints && deferred_prepare_prefix));''')
replace('''    if (three_checkpoints && checking_prepare) {
        SPARSE_REQUIRE(installed_prepare_prefix);''', '''    if (three_checkpoints && checking_prepare) {
        SPARSE_REQUIRE(installed_prepare_prefix);
        if (predict_prepare_prefix) {
            record_prepare_input_wait("prefix", &prepare_inputs->prefix_ready,
                                      &prepare_inputs->prefix_published);
            if (memcmp(prepare_inputs->prefix, predicted_prepare_roots, sizeof predicted_prepare_roots)) {
                fputs("LIVE_PREP_PREDICTION_REJECT\\n", stderr);
                _exit(84);
            }
            fputs("LIVE_PREP_PREDICTION_VALIDATED\\n", stderr);
        }''')
args.output.write_text(source)
