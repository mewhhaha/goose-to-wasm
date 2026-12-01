/* The file contains the exact dense default (first=-1, last=-1, count=0).
   Memory addresses and ordinary growable-array bounds stay unchanged. */
static int template_head_fd = -1;
static size_t template_head_size, template_head_page, template_head_mapped;
static uint64_t template_head_hits;

static void template_head_open(void) {
    const char *path = getenv("GOOSE_ENGINE_TEMPLATE_HEADS");
    if (!path) return;
    template_head_fd = open(path, O_RDONLY | O_CLOEXEC);
    if (template_head_fd < 0) g_panic("head template open");
    struct stat status;
    if (fstat(template_head_fd, &status) || status.st_size <= 0) g_panic("head template stat");
    template_head_size = (size_t)status.st_size;
    template_head_page = (size_t)sysconf(_SC_PAGESIZE);
    if (!template_head_page || (template_head_page & (template_head_page-1)))
        g_panic("head template page size");
}

static bool template_head_extend(GRef ref, int64_t count) {
    if (template_head_fd < 0 || count <= 0 || (uint64_t)count > SIZE_MAX / 20) return false;
    const int64_t old = g_len_nn(ref, 3, -1, 0);
    if (count - old < 32768) return false;
    const size_t page = template_head_page;
    const size_t first = ((size_t)old * 20 + page - 1) & ~(page - 1);
    const size_t end = ((size_t)count * 20) & ~(page - 1);
    if (end <= first || end > template_head_size) return false;
    g_reserve(ref, 3, -1, 0, 20, count);
    GArray array;
    memcpy(&array, g_address(ref), sizeof array);
    if ((uintptr_t)array.data & (page - 1)) return false;
    void *start = array.data + first;
    if (mmap(start, end - first, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_FIXED,
             template_head_fd, (off_t)first) != start) g_panic("head template mapping");
    static const uint8_t head[20] = {
        255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,255,0,0,0,0
    };
    for (size_t at = (size_t)old * 20; at < first; at += 20)
        memcpy(array.data + at, head, sizeof head);
    for (size_t at = (end / 20) * 20; at < (size_t)count * 20; at += 20)
        memcpy(array.data + at, head, sizeof head);
    g_set_len(ref, 3, -1, 0, count);
    template_head_mapped += end - first;
    ++template_head_hits;
    return true;
}
