#!/usr/bin/env python3
"""Copy only the worker's kept node pages and release its entire inherited view."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


replace('NODE_BASE, NODE_TRACK, NODE_DETACH, NODE_DONTFORK',
        'NODE_BASE, NODE_TRACK, NODE_DETACH, NODE_DONTFORK, NODE_COPY')
replace('''    else if (path) engine_node_mode = getenv("GOOSE_ENGINE_NODE_DONTFORK") ? NODE_DONTFORK : NODE_DETACH;
    else return;''', '''    else if (!path) return;
    else if (getenv("GOOSE_ENGINE_NODE_DONTFORK")) engine_node_mode = NODE_DONTFORK;
    else if (getenv("GOOSE_ENGINE_NODE_COPY")) engine_node_mode = NODE_COPY;
    else engine_node_mode = NODE_DETACH;''')
anchor = 'static void engine_node_child(void) {'
replace(anchor, Path(__file__).with_name('copy.c').read_text() + '\n' + anchor)
replace('''    else
        engine_node_omit(-1);
}''', '''    else {
        if (engine_node_mode == NODE_COPY) engine_node_copy();
        engine_node_omit(-1);
    }
}''')
target.write_text(text)
