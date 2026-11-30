/* Scratch adopter for the frozen sibling call. The planner receives only
 * launch, worker and ordered-input state. No ordered body check runs here. */
#include <sys/stat.h>

static void relocation_note_call(GRef p, GRef c, int64_t node, int64_t target) {
    const char *dir = getenv("GOOSE_RELOCATION_CAPTURE");
    if (!dir || !peer_exchange || !delta_child) return;
    static int noted;
    if (noted) return;
    DeltaProgram *program = (DeltaProgram *)g_address(p);
    DeltaChecker *checker = (DeltaChecker *)g_address(c);
    GArray nodes;
    memcpy(&nodes, g_address(program->f4), sizeof nodes);
    if (target < 0 || target >= nodes.len || node < 0 || node >= nodes.len ||
        nodes.region->width != sizeof(g_t17)) abort();
    g_t17 callee, call;
    memcpy(&callee, nodes.data + (size_t)target * sizeof callee, sizeof callee);
    if (callee.f3 != peer_exchange->token) return;
    memcpy(&call, nodes.data + (size_t)node * sizeof call, sizeof call);
    GArray edges;
    memcpy(&edges, g_address(checker->f53), sizeof edges);
    char path[4096];
    int n = snprintf(path, sizeof path, "%s/edge.txt", dir);
    if (n < 0 || (size_t)n >= sizeof path) abort();
    FILE *f = fopen(path, "w");
    if (!f) abort();
    if (fprintf(f, "%" PRId64 " %" PRId64 " %" PRId32 " %" PRId64 "\n",
                edges.len, target, call.f3, checker->f54) < 0 || fclose(f) != 0) abort();
    noted = 1;
}

typedef struct {
    const unsigned char *cursor, *end;
} RelocationRead;

static const unsigned char *relocation_take(RelocationRead *read, size_t bytes) {
    if (bytes > (size_t)(read->end - read->cursor)) abort();
    const unsigned char *data = read->cursor;
    read->cursor += bytes;
    return data;
}

static size_t relocation_patch(GRef program, GRef checker, const char *file, int apply) {
    int fd = open(file, O_RDONLY | O_CLOEXEC);
    struct stat stat;
    if (fd < 0 || fstat(fd, &stat) != 0 || stat.st_size < 0 || stat.st_size > (32 << 20)) abort();
    size_t size = (size_t)stat.st_size;
    const unsigned char *data = mmap(NULL, size, PROT_READ, MAP_PRIVATE, fd, 0);
    close(fd);
    if (data == MAP_FAILED) abort();
    RelocationRead read = {data, data + size};
    uint64_t header[4];
    memcpy(header, relocation_take(&read, sizeof header), sizeof header);
    if (header[0] != UINT64_C(0x31474f4c445255) || header[1] > DELTA_TABLES ||
        header[2] != sizeof(DeltaProgram) || header[3] != sizeof(DeltaChecker)) abort();
    const void *p_image = relocation_take(&read, sizeof(DeltaProgram));
    const void *c_image = relocation_take(&read, sizeof(DeltaChecker));
    void *p = g_address(program);
    void *c = g_address(checker);
    for (size_t index = 0; index < DELTA_TABLES; ++index)
        if (delta_ref(p, c, index) != delta_ref(p_image, c_image, index)) abort();
    uint64_t next_table = 0;
    for (size_t entry = 0; entry < header[1]; ++entry) {
        uint64_t row[5];
        memcpy(row, relocation_take(&read, sizeof row), sizeof row);
        uint64_t index = row[0], before = row[1], after = row[2], width = row[3], runs = row[4];
        if (index < next_table || index >= DELTA_TABLES || width == 0 ||
            width > 4096 || after > INT64_MAX / width) abort();
        next_table = index + 1;
        GRef ref = delta_ref(p, c, index);
        GArray array;
        memcpy(&array, g_address(ref), sizeof array);
        if (before != (uint64_t)array.len || !array.region ||
            (before != 0 && width != (uint64_t)array.region->width)) abort();
        if (apply && after > before) {
            g_reserve(ref, 3, -1, 0, (int64_t)width, (int64_t)after);
            memcpy(&array, g_address(ref), sizeof array);
        }
        uint64_t last = 0;
        for (uint64_t n = 0; n < runs; ++n) {
            uint64_t span[2];
            memcpy(span, relocation_take(&read, sizeof span), sizeof span);
            if (span[0] < last || span[0] >= span[1] || span[1] > after ||
                (span[0] > before && last != span[0])) abort();
            size_t bytes = (size_t)((span[1] - span[0]) * width);
            const void *patch = relocation_take(&read, bytes);
            if (apply) memcpy(array.data + (size_t)(span[0] * width), patch, bytes);
            last = span[1];
        }
        if (after > before && last != after) abort();
        if (apply) g_set_len(ref, 3, -1, 0, (int64_t)after);
    }
    if (read.cursor != read.end) abort();
    if (apply) {
        memcpy(p, p_image, sizeof(DeltaProgram));
        memcpy(c, c_image, sizeof(DeltaChecker));
    }
    munmap((void *)data, size);
    return size;
}

static int relocation_adopt(GRef p, GRef c) {
    const char *script = getenv("GOOSE_RELOCATION_ADOPT");
    if (!script) return 0;
    const char *dir = getenv("GOOSE_RELOCATION_CAPTURE");
    const char *layout = getenv("GOOSE_RELOCATION_LAYOUT");
    const char *sources = getenv("GOOSE_RELOCATION_SOURCES");
    if (!dir || !layout || !sources || !peer_exchange || peer_exchange->applied != 437 ||
        peer_exchange->early.reason || !peer_exchange->early.count) abort();
    char patch[4096], report[4096];
    int n = snprintf(patch, sizeof patch, "%s/adopt.patch", dir);
    int m = snprintf(report, sizeof report, "%s/adopt.json", dir);
    if (n < 0 || (size_t)n >= sizeof patch || m < 0 || (size_t)m >= sizeof report) abort();
    relocation_capture("ordered-in", p, c);
    uint64_t started = delta_ns();
    pid_t child = fork();
    if (child < 0) abort();
    if (!child) {
        execlp("python3", "python3", script, "--images", dir, "--layout", layout, "--sources",
               sources, "--patch", patch, "--out", report, (char *)NULL);
        _exit(125);
    }
    int status;
    pid_t got;
    do { got = waitpid(child, &status, 0); } while (got < 0 && errno == EINTR);
    if (got != child || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
    uint64_t planned = delta_ns();
    relocation_patch(p, c, patch, 0);
    size_t bytes = relocation_patch(p, c, patch, 1);
    fprintf(stderr, "RELOCATION_ADOPT %zu %" PRIu64 " %" PRIu64 "\n",
            bytes, planned - started, delta_ns() - planned);
    return 1;
}
