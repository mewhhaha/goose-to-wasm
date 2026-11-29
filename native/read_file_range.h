static int64_t g_os_read_file_range(GSlice path, int64_t offset, int64_t limit, GRef out) {
    if (offset < 0 || limit < 0) return -1;
#ifdef _WIN32
    wchar_t name[4096];
    if (g_wpath(path, name) < 0) return -1;
    FILE *file = _wfopen(name, L"rb");
    int seek_ok = file && !_fseeki64(file, offset, SEEK_SET);
#else
    char name[4096];
    if (!g_path(path, name)) return -1;
    FILE *file = fopen(name, "rb");
    int seek_ok = file && (int64_t)(off_t)offset == offset && !fseeko(file, (off_t)offset, SEEK_SET);
#endif
    if (!file) return -1;
    if (!seek_ok) { fclose(file); return -1; }
    GArray a;
    memcpy(&a, g_address(out), sizeof a);
    unsigned char buf[16384];
    unsigned char *top = a.region ? a.region->stack.top : NULL;
    unsigned char *entry = a.region ? a.region->entry : NULL;
    int64_t capacity = a.region ? a.region->capacity : 0;
    int64_t width = a.region ? a.region->width : 0, got = 0;
    while (got < limit) {
        size_t want = limit - got < (int64_t)sizeof buf ? (size_t)(limit - got) : sizeof buf;
        size_t n = fread(buf, 1, want, file);
        if (!n) break;
        g_bytes(&a, buf, (int64_t)n);
        got += (int64_t)n;
    }
    if (ferror(file)) {
        if (a.region) {
            a.region->stack.top = top ? top : a.region->base;
            a.region->capacity = capacity;
            a.region->width = width;
            a.region->entry = entry;
        }
        got = -1;
    } else {
        memcpy(g_address(out), &a, sizeof a);
    }
    fclose(file);
    return got;
}
