#!/usr/bin/env python3
"""Optionally reserve private coordinator pages at the earlier fork."""
import argparse
from pathlib import Path

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, (old, source.count(old))
    source = source.replace(old, new, 1)


replace('static void node_overlay_start(const SparseBefore *before) {\n    const char *mode',
        'static void node_overlay_start(const SparseBefore *before) {\n'
        '    if (node_overlay_bytes) return;\n    const char *mode')
replace('native_page == OVERLAY_PAGE && before->width == 64 && !peer_exchange',
        'gs_page_size == OVERLAY_PAGE && before->width == 64 && !peer_exchange')
replace('''    } else {
        close(owned_fd[1]);
        close(native_signals[1]);
    }
}

static int64_t split_parse_jobs''',
        '''    } else {
        close(owned_fd[1]);
        close(native_signals[1]);
        if (phase >= 2 && getenv("GOOSE_NATIVE_NODE_OVERLAY_EARLY")) {
            const DeltaProgram *p = (const DeltaProgram *)g_address(program);
            GArray nodes = sparse_array(p, NULL, T_P_nodes);
            SparseBefore before = {.array = nodes, .width = nodes.region->width, .watch = nodes.len};
            node_overlay_start(&before);
        }
    }
}

static int64_t split_parse_jobs''')
args.output.write_text(source)
