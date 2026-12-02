#!/usr/bin/env python3
"""Share the checked thread's read-only input with table encoder lanes."""
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--reject-lane', type=int, choices=range(4))
args = parser.parse_args()
value = args.source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


replace('''    first_PacketWriter out;
} first_PackLane;''',
        '''    first_PacketWriter out;
    void *checkout;
    int failure;
} first_PackLane;

static void *first_encoder_checkout(void);
static void *first_pack_lane_entry(void *opaque);''')
replace('    bool parallel_tags = sharded && p->P_jobs >= first_PACK_LANES + 2',
        '    void *encoder_checkout = first_encoder_checkout();\n'
        '    bool parallel_tags = !encoder_checkout && sharded && p->P_jobs >= first_PACK_LANES + 2')
replace('    first_async_index_tails = first_publish_index_tails && p->P_jobs > 2',
        '    first_async_index_tails = !encoder_checkout && first_publish_index_tails && p->P_jobs > 2')
replace('''            lanes[lane] = (first_PackLane){p_ref, c_ref, lane,
                {.cursor = lane * stride, .limit = (lane + 1) * stride}};''',
        '''            lanes[lane] = (first_PackLane){
                .p = p_ref, .c = c_ref, .lane = lane,
                .out = {.cursor = lane * stride, .limit = (lane + 1) * stride},
                .checkout = encoder_checkout,
            };''')
replace('pthread_create(&lane_threads[lane], NULL, first_pack_lane_tables, &lanes[lane])',
        'pthread_create(&lane_threads[lane], NULL, first_pack_lane_entry, &lanes[lane])')
replace('if (!launched[lane]) first_pack_lane_tables(&lanes[lane]);',
        'if (!launched[lane]) first_pack_lane_entry(&lanes[lane]);')
replace('        first_pack_lane_tables(&lanes[first_PACK_LANES - 1]);',
        '        first_pack_lane_entry(&lanes[first_PACK_LANES - 1]);')
replace('''        first_packet_writer = &rest;
        fprintf(stderr, "LIVE_COMPLETE_PACK_SHARDS''',
        '''        for (size_t lane = 0; lane < first_PACK_LANES; ++lane)
            if (lanes[lane].failure) first_checkout_reject(lanes[lane].failure);
        first_packet_writer = &rest;
        if (encoder_checkout) fputs("LIVE_CHECKOUT_PACK_SHARDS\\n", stderr);
        fprintf(stderr, "LIVE_COMPLETE_PACK_SHARDS''')
replace('''                           !combined_first_getenv("GOOSE_NATIVE_COMPLETE_PACK_SHARDS") &&''',
        '''                           (!combined_first_getenv("GOOSE_NATIVE_COMPLETE_PACK_SHARDS") ||
                            combined_first_getenv("GOOSE_COMPILE_PRIVATE_SHARDS")) &&''')

anchor = "/* Reserve the snapshot's storage from a recorded layout."
replace(anchor, '''static void *first_encoder_checkout(void) {
    return first_running_checkout;
}

static void *first_pack_lane_entry(void *opaque) {
    first_PackLane *lane = opaque;
    first_Checkout *task = lane->checkout;
    if (!task) return first_pack_lane_tables(opaque);

    /* Each lane can reject its own reads. The checking thread joins all
     * lanes before abandoning the packet or releasing the checkout. */
    first_Checkout *previous = first_running_checkout;
    sigjmp_buf *previous_failure = first_checkout_failure;
    first_SparseBefore (*previous_before)[first_DELTA_TABLES] = first_sparse_thread_before;
    int previous_child = first_delta_child;
    sigjmp_buf failure;
    first_running_checkout = task;
    first_sparse_thread_before = &task->tables;
    first_checkout_failure = &failure;
    first_delta_child = 1;
    lane->failure = sigsetjmp(failure, 1);
    if (!lane->failure) first_pack_lane_tables(opaque);
    first_packet_writer = NULL;
    first_delta_child = previous_child;
    first_checkout_failure = previous_failure;
    first_sparse_thread_before = previous_before;
    first_running_checkout = previous;
    return NULL;
}

''' + anchor)
if args.reject_lane is not None:
    replace('    if (!lane->failure) first_pack_lane_tables(opaque);',
            f'''    if (!lane->failure && lane->lane == {args.reject_lane})
        first_checkout_reject(96);
    if (!lane->failure) first_pack_lane_tables(opaque);''')
args.output.write_text(value)
