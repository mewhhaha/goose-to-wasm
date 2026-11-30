/* One immutable map for every child. Open addressing avoids a million-row
   dense array for sparse parser IDs. */
enum { SNAPSHOT_INTERFACES = 65536 };
struct snapshot_interface { int64_t node, signature, result; };
static struct snapshot_interface interface_rows[SNAPSHOT_INTERFACES];
static int interface_count;

static unsigned interface_bucket(int64_t node) {
    return (unsigned)((uint64_t)node * UINT64_C(11400714819323198485) >> 48);
}

void gt_snapshot_register(int64_t node, int64_t signature, int64_t result) {
    if (interface_count >= SNAPSHOT_INTERFACES / 2) return;
    unsigned bucket = interface_bucket(node);
    for (;;) {
        struct snapshot_interface *row = &interface_rows[bucket];
        if (row->node == 0) {
            *row = (struct snapshot_interface){ node + 1, signature, result };
            ++interface_count;
            return;
        }
        if (row->node == node + 1) return;
        bucket = (bucket + 1) % SNAPSHOT_INTERFACES;
    }
}

int64_t gt_snapshot_defer_callee(int64_t node, int64_t signature, int64_t result) {
    unsigned bucket = interface_bucket(node);
    for (;;) {
        const struct snapshot_interface *row = &interface_rows[bucket];
        if (row->node == 0) return 0;
        if (row->node == node + 1) {
            if (row->signature != signature || row->result != result) return 0;
            ++deferred_calls;
            return 1;
        }
        bucket = (bucket + 1) % SNAPSHOT_INTERFACES;
    }
}
