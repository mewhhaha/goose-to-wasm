"""Drop the launcher-only original mappings as their immutable copies finish."""
from pathlib import Path
import sys

source, destination = map(Path, sys.argv[1:])
code = source.read_text()


def replace(old, new):
    global code
    if code.count(old) != 1:
        raise ValueError(f'Expected unique compiler anchor: {old}')
    code = code.replace(old, new)


replace('static bool async_owns_originals;', '''static bool async_owns_originals, async_release_source;
static size_t async_released_pages;''')
replace('''static void copy_hybrid_range(const InheritedHole *h, size_t first, size_t pages) {
    while (first < pages) {''', '''static void release_async_pages(const InheritedHole *h, size_t first, size_t end) {
    if (!async_release_source) return;
    // The launcher has its own mm. The coordinator retains its original
    // mappings, and both workers use the guarded copy for these addresses.
    SPARSE_REQUIRE(h->hidden && end > first && end <= h->bytes / native_page);
    uint8_t *base = (uint8_t *)h->address + first * native_page;
    if (madvise(base, (end - first) * native_page, MADV_DONTNEED) == 0)
        __atomic_fetch_add(&async_released_pages, end - first, __ATOMIC_RELAXED);
}

static void copy_hybrid_range(const InheritedHole *h, size_t first, size_t pages) {
    const size_t start = first;
    while (first < pages) {''')
replace('''        first = end;
    }
}

static size_t hybrid_next;''', '''        first = end;
    }
    release_async_pages(h, start, pages);
}

static size_t hybrid_next;''')
replace('''        h->hidden = true;
    }
    if (!hybrid_worker) copy_hybrid_windows(jobs);''', '''        h->hidden = true;
        if (!h->populated) release_async_pages(h, 0, h->bytes / native_page);
    }
    if (!hybrid_worker) copy_hybrid_windows(jobs);''')
replace('''            dual_snapshot = stage_inherited_holes(stream_plan, program->P_jobs);
            if (!dual_snapshot) fputs("LIVE_STREAM_SNAPSHOT_UNAVAILABLE\\n", stderr);''', '''            int64_t jobs = program->P_jobs;
            if (async_owns_originals) {
                async_release_source = getenv("GOOSE_EARLY_ASYNC_RELEASE") != NULL;
                const char *lanes = getenv("GOOSE_EARLY_ASYNC_COPY_JOBS");
                if (lanes) {
                    char *end;
                    long limit = strtol(lanes, &end, 10);
                    SPARSE_REQUIRE(lanes != end && !*end && limit > 0);
                    if (jobs > limit) jobs = limit;
                }
                SPARSE_REQUIRE(!async_release_source ||
                               (getenv("GOOSE_NATIVE_LAUNCH_MIRROR") &&
                                !getenv("GOOSE_NATIVE_HYBRID_IN_WORKER")));
            }
            dual_snapshot = stage_inherited_holes(stream_plan, jobs);
            if (!dual_snapshot) {
                fputs("LIVE_STREAM_SNAPSHOT_UNAVAILABLE\\n", stderr);
                // The original bytes in this process are incomplete once
                // release starts. Only the coordinator can fall back.
                if (async_released_pages) _exit(80);
            }
            if (async_release_source)
                fprintf(stderr, "LIVE_ASYNC_SNAPSHOT_RELEASE %zu\\n", async_released_pages);''')
destination.write_text(code)
