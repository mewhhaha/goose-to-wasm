#!/usr/bin/env python3
"""Publish late ordered declarations separately to complete and prepare."""
import argparse
from pathlib import Path


cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace_once(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new)


replace_once(
    'static FrontierReceipt *frontier_receipts;',
    '''static FrontierReceipt *frontier_receipts;
static size_t frontier_consumers;
static FrontierReceipt *frontier_consumer_receipts(void) {
    return frontier_receipts + (stream_target == 1028544 && frontier_consumers > 1 ? FRONTIER_COUNT : 0);
}''',
)
replace_once(
    '''    frontier_receipts = stream_mapping(FRONTIER_COUNT * sizeof *frontier_receipts);
    for (size_t i = 0; i < FRONTIER_COUNT; ++i)
        SPARSE_REQUIRE(sem_init(&frontier_receipts[i].ready, 1, 0) == 0);''',
    '''    frontier_consumers = getenv("GOOSE_NATIVE_THREE_CHECKPOINTS") &&
                         getenv("GOOSE_DISPATCH_PREPARE_FRONTIER") ? 2 : 1;
    const size_t count = frontier_consumers * FRONTIER_COUNT;
    frontier_receipts = stream_mapping(count * sizeof *frontier_receipts);
    for (size_t i = 0; i < count; ++i)
        SPARSE_REQUIRE(sem_init(&frontier_receipts[i].ready, 1, 0) == 0);''',
)
replace_once(
    '''    record->sealed = true;
    SPARSE_REQUIRE(sem_post(&record->ready) == 0);
    fprintf(stderr, "LIVE_FRONTIER_READY''',
    '''    record->sealed = true;
    if (frontier_consumers == 2) {
        FrontierReceipt *prepare = record + FRONTIER_COUNT;
        const size_t payload = offsetof(FrontierReceipt, sealed);
        memcpy((uint8_t *)prepare + payload, (const uint8_t *)record + payload, sizeof *record - payload);
        SPARSE_REQUIRE(sem_post(&prepare->ready) == 0);
        fprintf(stderr, "LIVE_FRONTIER_OFFER_PREPARE %" PRId64 " %d\\n", fn, prepare->valid);
    }
    SPARSE_REQUIRE(sem_post(&record->ready) == 0);
    fprintf(stderr, "LIVE_FRONTIER_READY''',
)
replace_once(
    '''    if (!frontier_receipts || !delta_child || stream_stage != 1) return false;
    const int index = frontier_index(fn);
    if (index < 0) return false;
    FrontierReceipt *record = &frontier_receipts[index];''',
    '''    if (!frontier_receipts || !delta_child || stream_stage != 1) return false;
    const int index = frontier_index(fn);
    if (index < 0) return false;
    FrontierReceipt *record = &frontier_consumer_receipts()[index];
    if (stream_target == 1028544 && frontier_consumers == 2)
        fprintf(stderr, "LIVE_FRONTIER_USE_PREPARE %" PRId64 "\\n", fn);''',
)
replace_once(
    '            const FrontierList *list = &frontier_receipts[n].lists[kind];',
    '            const FrontierList *list = &frontier_consumer_receipts()[n].lists[kind];',
)
args.output.write_text(source)
