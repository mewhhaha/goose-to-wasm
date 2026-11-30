#!/usr/bin/env python3
"""Materialize guarded checker windows in the worker after fork."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
parser.add_argument("output", type=Path)
args = parser.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


replace(
    """    const uint8_t *keep;
    bool hidden;
} InheritedHole;""",
    """    const uint8_t *keep;
    bool hidden, populated, installed;
} InheritedHole;""",
)
replace(
    "static bool inherit_sparse, hybrid_sparse;",
    "static bool inherit_sparse, hybrid_sparse, hybrid_worker;\nstatic int64_t hybrid_jobs;",
)
replace(
    "    inherit_sparse = hybrid_sparse = false;",
    "    inherit_sparse = hybrid_sparse = hybrid_worker = false;",
)
replace(
    """        const InheritedHole *h = &inherited_holes[index];
        if (!h->image) continue;
        size_t pages = h->bytes / native_page;""",
    """        InheritedHole *h = &inherited_holes[index];
        if (!h->populated) continue;
        if (hybrid_worker) {
            void *image = mmap(NULL, h->bytes, PROT_READ | PROT_WRITE,
                               MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
            if (image == MAP_FAILED) _exit(96);
            h->image = image;
        }
        size_t pages = h->bytes / native_page;""",
)
replace(
    """            first = end;
        }
    }
}

static bool stage_hybrid_windows""",
    """            first = end;
        }
        // The fork snapshot supplies the original bytes until this window
        // is detached. Its canonical address stays fixed in the child.
        if (hybrid_worker) {
            void *mapped = mremap(h->image, h->bytes, h->bytes,
                                  MREMAP_MAYMOVE | MREMAP_FIXED, h->address);
            if (mapped != h->address) _exit(96);
            h->image = NULL;
            h->installed = true;
        }
    }
}

static void copy_hybrid_windows(int64_t jobs) {
    hybrid_next = 0;
    pthread_t workers[replica_jobs - 1];
    size_t started = 0;
    while (started < replica_jobs - 1 && (int64_t)started + 1 < jobs &&
           started + 1 < inherited_hole_count &&
           pthread_create(&workers[started], NULL, copy_hybrid_spans, NULL) == 0)
        ++started;
    copy_hybrid_spans(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
}

static bool stage_hybrid_windows""",
)
replace(
    """                if (tail && (uintptr_t)tail->address + tail->bytes == address)
                    tail->bytes += extent * native_page;""",
    """                bool populated = memchr(r->keep + first, 1, extent) != NULL;
                bool adjacent = tail && (uintptr_t)tail->address + tail->bytes == address;
                bool batch = !hybrid_worker || (adjacent && !populated && !tail->populated);
                if (adjacent && batch) {
                    tail->bytes += extent * native_page;
                    tail->populated |= populated;
                }""",
)
replace(
    """                        .address = (void *)address, .bytes = extent * native_page, .keep = r->keep + first,
                    };""",
    """                        .address = (void *)address, .bytes = extent * native_page,
                        .keep = r->keep + first, .populated = populated,
                    };""",
)
replace(
    "        if (memchr(h->keep, 1, h->bytes / native_page)) {",
    """        if (hybrid_worker && h->populated) continue;
        if (h->populated) {""",
)
replace(
    """    hybrid_next = 0;
    pthread_t workers[replica_jobs - 1];
    size_t started = 0;
    while (started < replica_jobs - 1 && (int64_t)started + 1 < jobs &&
           started + 1 < inherited_hole_count &&
           pthread_create(&workers[started], NULL, copy_hybrid_spans, NULL) == 0)
        ++started;
    copy_hybrid_spans(NULL);
    for (size_t i = 0; i < started; ++i) SPARSE_REQUIRE(pthread_join(workers[i], NULL) == 0);
    fprintf(stderr, "LIVE_INHERIT_HOLES""",
    """    if (!hybrid_worker) copy_hybrid_windows(jobs);
    fprintf(stderr, "LIVE_INHERIT_HOLES""",
)
replace(
    """    hybrid_sparse = getenv("GOOSE_NATIVE_WORKER_HYBRID") != NULL;""",
    """    hybrid_sparse = getenv("GOOSE_NATIVE_WORKER_HYBRID") != NULL;
    hybrid_worker = hybrid_sparse && getenv("GOOSE_NATIVE_HYBRID_IN_WORKER");
    hybrid_jobs = jobs < 4 ? jobs : 4;""",
)
replace(
    """    if (inherit_sparse) {
        for (size_t i = 0; i < inherited_hole_count; ++i) {
            const InheritedHole *h = &inherited_holes[i];
            void *mapped""",
    """    if (inherit_sparse) {
        if (hybrid_worker) {
            uint64_t start = delta_ns();
            copy_hybrid_windows(hybrid_jobs);
            fprintf(stderr, "LIVE_HYBRID_WORKER_COPY %" PRIu64 "\\n", delta_ns() - start);
        }
        for (size_t i = 0; i < inherited_hole_count; ++i) {
            const InheritedHole *h = &inherited_holes[i];
            if (h->installed) continue;
            void *mapped""",
)
args.output.write_text(source)
