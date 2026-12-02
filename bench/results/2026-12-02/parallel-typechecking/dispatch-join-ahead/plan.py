#!/usr/bin/env python3
"""Move matching of immutable worker tapes ahead of the ordered prepare join."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path)
parser.add_argument("implementation", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.input.read_text()


def replace(original, edited):
    global source
    assert source.count(original) == 1, original
    source = source.replace(original, edited)


start = 'static bool native_owner_demand(GRef p, GRef c) {'
replace(start, args.implementation.read_text() + '\n' + start)
replace(
    """    ChoiceList choices = {0};
    size_t count;
    if (reuse_join_choices) {
        choices = new_choices(&owned->side[WORKER], owned->base[O_NODES]);""",
    """    const OwnedTape *sealed_worker = &owned->side[WORKER];
    DispatchChoicePlan early = take_dispatch_choices(sealed_worker);
    ChoiceList choices = {0};
    size_t count;
    if (reuse_join_choices) {
        choices = early.choices.rows ? early.choices : new_choices(sealed_worker, owned->base[O_NODES]);""",
)
replace(
    """        first_pairs = malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *first_pairs);""",
    """        first_pairs = early.open_pairs ? early.open_pairs :
            malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *first_pairs);""",
)
replace(
    """            first_count = match_choices(first_pairs, choices, accepted_open_choices);""",
    """            first_count = early.open_pairs ? early.open_count :
                match_choices(first_pairs, choices, accepted_open_choices);""",
)
replace(
    """        complete_pairs = malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *complete_pairs);""",
    """        complete_pairs = early.complete_pairs ? early.complete_pairs :
            malloc(((size_t)owned->side[WORKER].count + 1) * sizeof *complete_pairs);""",
)
replace(
    """            complete_count = match_choices(complete_pairs, choices, accepted_complete_choices);""",
    """            complete_count = early.complete_pairs ? early.complete_count :
                match_choices(complete_pairs, choices, accepted_complete_choices);""",
)
replace(
    """        combined_pairs = malloc(((size_t)worker->count + 1) * sizeof *combined_pairs);
        assert(combined_pairs != NULL);
        combined_compile_count = match_tapes(combined_pairs, worker, combined_compile_tape,
                                             owned->base[O_NODES]);""",
    """        combined_pairs = early.compile_pairs ? early.compile_pairs :
            malloc(((size_t)worker->count + 1) * sizeof *combined_pairs);
        assert(combined_pairs != NULL);
        combined_compile_count = early.compile_pairs ? early.compile_count :
            match_tapes(combined_pairs, worker, combined_compile_tape, owned->base[O_NODES]);""",
)
replace(
    """    select_prepare_worker();
    stream_next(PREDECESSOR);
    if (getenv("GOOSE_NATIVE_THREE_AUDIT_PREPARE")) install_mode = 1;""",
    """    select_prepare_worker();
    stream_next(PREDECESSOR);
    begin_dispatch_choices();
    if (getenv("GOOSE_NATIVE_THREE_AUDIT_PREPARE")) install_mode = 1;""",
)
replace(
    """static void stream_forget_map(void) {
    free(accepted_open_choices.rows);""",
    """static void stream_forget_map(void) {
    discard_dispatch_choices();
    free(accepted_open_choices.rows);""",
)
replace(
    """static void native_owner_close(void) {

    for (int i = 0; i < O_COUNT; i++) {""",
    """static void native_owner_close(void) {
    discard_dispatch_choices();
    for (int i = 0; i < O_COUNT; i++) {""",
)
args.output.write_text(source)
