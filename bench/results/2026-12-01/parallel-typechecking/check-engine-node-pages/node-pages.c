/* Guard only complete inherited pages. The partially filled last page
   stays available for appends and accesses that span the old end. */
enum EngineNodeMode { NODE_BASE, NODE_TRACK, NODE_DETACH, NODE_DONTFORK };
static enum EngineNodeMode engine_node_mode;
static uintptr_t engine_node_first;
static size_t engine_node_page_size, engine_node_count;
static bool engine_node_armed;
static struct sigaction engine_node_old_action;
static uint8_t *engine_node_flags;

enum { NODE_READ = 1, NODE_WRITE = 2 };

static _Noreturn void engine_node_miss(size_t page) {
    char message[96] = "LIVE_ENGINE_LANE_NODE_MISS ";
    const size_t prefix = sizeof("LIVE_ENGINE_LANE_NODE_MISS ") - 1;
    char digits[24];
    size_t count = 0;
    do { digits[count++] = '0' + page % 10; page /= 10; } while (page);
    for (size_t i = 0; i < count; ++i) message[prefix+i] = digits[count-1-i];
    message[prefix+count] = '\n';
    if (write(STDERR_FILENO, message, prefix+count+1) < 0) _exit(92);
    _exit(89);
}

static void engine_node_fault(int signal, siginfo_t *info, void *context) {
    const uintptr_t address = (uintptr_t)info->si_addr;
    if (address >= engine_node_first && (address-engine_node_first)/engine_node_page_size < engine_node_count) {
        const size_t page = (address-engine_node_first)/engine_node_page_size;
        if (engine_node_mode != NODE_TRACK) engine_node_miss(page);
        const ucontext_t *machine = context;
        const bool write_access = !!(machine->uc_mcontext.gregs[REG_ERR] & 2);
        const uint8_t flag = write_access ? NODE_READ | NODE_WRITE : NODE_READ;
        if ((engine_node_flags[page] & flag) != flag) {
            engine_node_flags[page] |= flag;
            const int protection = write_access ? PROT_READ | PROT_WRITE : PROT_READ;
            if (mprotect((void *)(engine_node_first + page*engine_node_page_size),
                         engine_node_page_size, protection)) _exit(90);
            return;
        }
    }
    if (engine_node_old_action.sa_handler == SIG_DFL || engine_node_old_action.sa_handler == SIG_IGN) {
        if (sigaction(signal, &engine_node_old_action, NULL)) _exit(91);
        return;
    }
    if (engine_node_old_action.sa_flags & SA_SIGINFO)
        engine_node_old_action.sa_sigaction(signal, info, context);
    else
        engine_node_old_action.sa_handler(signal);
}

static void engine_node_arm(void) {
    const struct sigaction action = {.sa_flags = SA_SIGINFO, .sa_sigaction = engine_node_fault};
    SPARSE_REQUIRE(sigaction(SIGSEGV, &action, &engine_node_old_action) == 0);
    engine_node_armed = true;
}

static void engine_node_configure(GRef p, GRef c) {
    const char *path = getenv("GOOSE_ENGINE_NODE_PLAN");
    if (getenv("GOOSE_ENGINE_NODE_TRACK")) engine_node_mode = NODE_TRACK;
    else if (path) engine_node_mode = getenv("GOOSE_ENGINE_NODE_DONTFORK") ? NODE_DONTFORK : NODE_DETACH;
    else return;
    const OwnerRows nodes = owner_table(p, c, T_P_nodes);
    const uintptr_t begin = (uintptr_t)nodes.data;
    const size_t page = (size_t)sysconf(_SC_PAGESIZE);
    SPARSE_REQUIRE(page && !(page & (page - 1)) && nodes.width == 64 && nodes.len > 0);
    engine_node_page_size = page;
    engine_node_first = (begin + page - 1) & ~(page - 1);
    const uintptr_t end = (begin + (size_t)nodes.len * nodes.width) & ~(page - 1);
    SPARSE_REQUIRE(end > engine_node_first);
    engine_node_count = (end - engine_node_first)/page;
    engine_node_flags = calloc(engine_node_count, 1);
    SPARSE_REQUIRE(engine_node_flags);
    if (engine_node_mode == NODE_TRACK) return;
    FILE *file = fopen(path, "re");
    SPARSE_REQUIRE(file && fread(engine_node_flags, 1, engine_node_count, file) == engine_node_count);
    SPARSE_REQUIRE(fgetc(file) == EOF && fclose(file) == 0);
}

static void engine_node_parent(void) {
    if (engine_node_mode != NODE_TRACK) return;
    /* A parent page is already readable. Its first write is the event. */
    memset(engine_node_flags, NODE_READ, engine_node_count);
    engine_node_arm();
    SPARSE_REQUIRE(mprotect((void *)engine_node_first, engine_node_count*engine_node_page_size, PROT_READ) == 0);
}

static void engine_node_range(size_t first, size_t count, int action) {
    void *start = (void *)(engine_node_first + first*engine_node_page_size);
    const size_t bytes = count*engine_node_page_size;
    if (action < 0) {
        SPARSE_REQUIRE(mmap(start, bytes, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == start);
        return;
    }
    SPARSE_REQUIRE(madvise(start, bytes, action) == 0);
}

static void engine_node_omit(int action) {
    const uint64_t start = delta_ns();
    size_t omitted = 0, ranges = 0;
    for (size_t i = 0; i < engine_node_count;) {
        if (engine_node_flags[i]) { ++i; continue; }
        const size_t first = i++;
        while (i < engine_node_count && !engine_node_flags[i]) ++i;
        engine_node_range(first, i-first, action);
        omitted += i-first;
        ++ranges;
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_NODE_MAP %d %d %zu %zu %" PRIu64 "\n",
            engine_side, action, omitted, ranges, delta_ns()-start);
}

static void engine_node_fork_advice(int advice) {
    if (engine_node_mode == NODE_DONTFORK) engine_node_omit(advice);
}

static void engine_node_child(void) {
    if (engine_node_mode == NODE_BASE) return;
    engine_node_arm();
    if (engine_node_mode == NODE_TRACK)
        SPARSE_REQUIRE(mprotect((void *)engine_node_first, engine_node_count*engine_node_page_size, PROT_NONE) == 0);
    else
        engine_node_omit(-1);
}

static void engine_node_dump(const char *phase, bool finish) {
    if (engine_node_mode != NODE_TRACK || !engine_node_armed) return;
    if (finish) {
        SPARSE_REQUIRE(mprotect((void *)engine_node_first, engine_node_count*engine_node_page_size,
                                PROT_READ | PROT_WRITE) == 0);
        SPARSE_REQUIRE(sigaction(SIGSEGV, &engine_node_old_action, NULL) == 0);
        engine_node_armed = false;
    }
    fprintf(stderr, "LIVE_ENGINE_LANE_NODE_SPAN %s %zu %zu\n", phase, engine_node_page_size, engine_node_count);
    for (size_t i = 0; i < engine_node_count;) {
        uint8_t flags = engine_node_flags[i];
        const size_t first = i++;
        while (i < engine_node_count && engine_node_flags[i] == flags) ++i;
        if ((!engine_side && flags == NODE_READ) || !flags) continue;
        fprintf(stderr, "LIVE_ENGINE_LANE_NODE_RANGE %s %zu %zu %u\n", phase, first, i, flags);
    }
}
