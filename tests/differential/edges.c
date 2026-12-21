// The compiler runs with one job. Each edge contributes at most one ID.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static uint32_t *first, *last;

void __sanitizer_cov_trace_pc_guard_init(uint32_t *start, uint32_t *stop) {
    first = start;
    last = stop;
    for (uint32_t *p = first; p < last; ++p) *p = 1;
}

void __sanitizer_cov_trace_pc_guard(uint32_t *guard) {
    *guard = 0;
}

__attribute__((destructor)) static void save_edges(void) {
    const char *path = getenv("GOOSE_EDGE_FILE");
    if (!path || !first) return;
    FILE *f = fopen(path, "wb");
    if (!f) return;
    for (uint32_t *p = first; p < last; ++p) {
        if (!*p) {
            uint32_t index = (uint32_t)(p - first);
            fwrite(&index, sizeof index, 1, f);
        }
    }
    fclose(f);
}

// Goose deliberately bypasses atexit. Flush counters only in the probe binary.
extern int __llvm_profile_write_file(void);
extern _Noreturn void __real__Exit(int);
_Noreturn void __wrap__Exit(int code) {
    save_edges();
    __llvm_profile_write_file();
    __real__Exit(code);
}
