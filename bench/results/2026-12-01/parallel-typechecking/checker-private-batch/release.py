#!/usr/bin/env python3
"""Release the worker's private mappings immediately after it publishes."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('''    bool trace, primed, unprimed_live;''', '''    bool trace, primed, unprimed_live, released;''')
replace('''    if (task->fd >= 0) SPARSE_REQUIRE(close(task->fd) == 0);
    memset(task, 0, sizeof *task);
}''', '''    if (task->fd >= 0) SPARSE_REQUIRE(close(task->fd) == 0);
}''')
replace('''    gs_native_stack_free();
    return NULL;
}

static bool late_start''', '''    gs_native_stack_free();
    if (!task->trace && getenv("GOOSE_ENGINE_THREAD_ASYNC_RELEASE")) {
        const uint64_t began = delta_ns();
        late_dispose(task);
        task->released = true;
        fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_ASYNC_RELEASE %" PRIu64 "\\n", delta_ns()-began);
    }
    return NULL;
}

static bool late_start''')
replace('''    late_dispose(&late_image);
    fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_RELEASE''', '''    if (!late_image.released) late_dispose(&late_image);
    fprintf(stderr, "LIVE_ENGINE_LANE_THREAD_RELEASE''')
target.write_text(text)
