/* Scratch capture of ordered and overlapping checker table images. */
static void relocation_write(FILE *out, const void *image, size_t size) {
    if (size && fwrite(image, 1, size, out) != size) abort();
}

static void relocation_capture(const char *stage, GRef program, GRef checker) {
    const char *dir = getenv("GOOSE_RELOCATION_CAPTURE");
    if (!dir) return;
    char name[4096];
    int n = snprintf(name, sizeof name, "%s/%s.bin", dir, stage);
    if (n < 0 || (size_t)n >= sizeof name) abort();
    FILE *out = fopen(name, "wb");
    if (!out) { perror(name); abort(); }
    void *p = g_address(program);
    void *c = g_address(checker);
    uint64_t header[] = {UINT64_C(0x31474f4c445255), DELTA_TABLES,
                         sizeof(DeltaProgram), sizeof(DeltaChecker)};
    relocation_write(out, header, sizeof header);
    relocation_write(out, p, sizeof(DeltaProgram));
    relocation_write(out, c, sizeof(DeltaChecker));
    for (size_t index = 0; index < DELTA_TABLES; ++index) {
        GArray array;
        memcpy(&array, g_address(delta_ref(p, c, index)), sizeof array);
        if (array.len < 0 || (array.len > 0 && (!array.region || array.region->width <= 0)))
            abort();
        uint64_t width = array.region ? (uint64_t)array.region->width : 0;
        if (width && (uint64_t)array.len > SIZE_MAX / width) abort();
        uint64_t table[] = {(uint64_t)array.len, width};
        relocation_write(out, table, sizeof table);
        relocation_write(out, array.data, (size_t)table[0] * (size_t)width);
    }
    if (fclose(out) != 0) abort();
}
