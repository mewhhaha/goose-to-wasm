/* Completion timestamps are shared online. The full semantic keys are
   collected after each check so the offline analysis can examine instances. */
#include <stdatomic.h>

enum { STREAM_WORKER, STREAM_PREDECESSOR, STREAM_ORDERED, STREAM_ROLES };
enum { STREAM_EVENTS = 16384, STREAM_DEPTH = 512 };

typedef struct {
    int64_t function, site;
    uint64_t start, end;
    uint32_t ready;
    int32_t parent, token;
} StreamEvent;

typedef struct {
    StreamEvent events[STREAM_EVENTS];
    int32_t stack[STREAM_DEPTH];
    int32_t size, depth;
    BodyKey keys[MAX_BODY_KEYS];
    size_t key_count;
} StreamTape;

typedef struct {
    uint64_t launch, demand;
    int64_t base[O_COUNT];
    StreamTape tapes[STREAM_ROLES];
    _Atomic uint32_t prefix_events[];
} Stream;

static Stream *stream;
static int stream_role;
static size_t stream_size;
static int64_t stream_site_node = -1, stream_site_target = -1;
static bool stream_serial;

static void stream_site(int64_t node, int64_t target) {
    if (!stream || stream_role == STREAM_WORKER) return;
    stream_site_node = node;
    stream_site_target = target;
}


static void stream_open(GRef p, GRef c) {
    const char *mode = getenv("GOOSE_CHECK_READY_TRACE");
    if (!mode) return;
    stream_serial = !strcmp(mode, "serial");
    assert(!owned && !getenv("GOOSE_NATIVE_OWNERSHIP") && !getenv("GOOSE_NATIVE_PUBLICATION"));
    int64_t base[O_COUNT];
    owner_lengths(p, c, base);
    stream_size = sizeof *stream + sizeof stream->prefix_events[0] * (size_t)base[O_NODES];
    stream = mmap(NULL, stream_size, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    assert(stream != MAP_FAILED && atomic_is_lock_free(stream->prefix_events));
    memcpy(stream->base, base, sizeof base);
    stream->launch = delta_ns();
}

static bool stream_frame(int64_t tag, int64_t fn) {
    if (!stream) return false;
    if (tag != 1 && tag != 2) return true;
    StreamTape *tape = &stream->tapes[stream_role];
    bool prefix = fn >= 0 && fn < stream->base[O_NODES];
    if (tag == 1) {
        assert(tape->size < STREAM_EVENTS && tape->depth < STREAM_DEPTH);
        int32_t index = tape->size++;
        uint32_t ready = 0;
        if (prefix && stream_role != STREAM_WORKER) {
            ready = atomic_load_explicit(&stream->prefix_events[fn], memory_order_acquire);
        }
        tape->events[index] = (StreamEvent){
            .function = fn, .start = delta_ns(), .ready = ready,
            .site = stream_site_target == fn ? stream_site_node : -1,
            .parent = tape->depth ? tape->stack[tape->depth - 1] : -1,
        };
        tape->stack[tape->depth++] = index;
        stream_site_node = -1;
        stream_site_target = -1;
    } else {
        assert(tape->depth > 0);
        int32_t index = tape->stack[--tape->depth];
        StreamEvent *event = &tape->events[index];
        assert(event->function == fn);
        event->end = delta_ns();
        if (prefix && stream_role == STREAM_WORKER)
            atomic_store_explicit(&stream->prefix_events[fn], (uint32_t)index + 1,
                                  memory_order_release);
    }
    return true;
}

static void stream_keys(GRef p, GRef c, int side) {
    if (!stream) return;
    StreamTape *tape = &stream->tapes[side];
    OwnerView view = {
        owner_table(p, c, own_table[O_NODES]), owner_table(p, c, own_table[O_TYPES]),
        owner_table(p, c, own_table[O_SYMBOLS]), owner_table(p, c, own_table[O_SPECS]),
        owner_table(p, c, own_table[O_BINDINGS]), owner_table(p, c, own_table[O_OPERATIONS]),
    };
    tape->key_count = owner_keys(&view, stream->base, tape->keys);
    for (int i = 0; i < tape->size; ++i) {
        StreamEvent *event = &tape->events[i];
        event->token = cell32(owner_row(view.nodes, event->function, 64), 20);
    }

}

static void stream_report(void) {
    fprintf(stderr, "READY_WINDOW %" PRIu64 " %" PRIu64 " %" PRId64 "\n",
            stream->launch, stream->demand, stream->base[O_NODES]);
    for (int side = 0; side < STREAM_ROLES; side++) {
        StreamTape *tape = &stream->tapes[side];
        assert(tape->depth == 0);
        for (int32_t i = 0; i < tape->size; ++i) {
            const StreamEvent *event = &tape->events[i];
            fprintf(stderr, "READY_BODY %d %d %" PRId64 " %" PRIu64 " %" PRIu64 " %d %u",
                    side, i, event->function, event->start, event->end, event->parent, event->ready);
            fprintf(stderr, " %" PRId64 " %d", event->site, event->token);
            if (event->function >= stream->base[O_NODES]) {
                const OwnerKey *key = find_owner_key(tape->keys, tape->key_count, event->function);
                if (key)
                    for (size_t k = 0; k < key->count; ++k)
                        fprintf(stderr, " %" PRId64, key->word[k]);
            }
            fputc('\n', stderr);
        }
    }
    munmap(stream, stream_size);
    stream = NULL;
}
