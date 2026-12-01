#!/usr/bin/env python3
"""Check the body boundary before capturing and publish each receipt once."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("static bool batch_activate(int64_t fn);",
        "static bool batch_activate(int64_t fn, const int64_t *lengths);")
replace("&& batch_activate(fn)) {", "&& batch_activate(fn, lengths)) {")
replace("static bool batch_activate(int64_t fn) {",
        "static bool batch_activate(int64_t fn, const int64_t *lengths) {")
replace("""        if (fn != (role ? plan->receiver : plan->source) || !batch_enabled[i]) continue;""",
        """        if (fn != (role ? plan->receiver : plan->source) || !batch_enabled[i]) continue;
        if (ordered_replay) {
            const int64_t *expected = role ? plan->receiver_length : plan->sender_length;
            if (memcmp(lengths, expected, sizeof plan->sender_length)) continue;
            if (role == 0 && batch_slices &&
                __atomic_load_n(&batch_slices[2 * i].ready, __ATOMIC_ACQUIRE)) continue;
        }""")
replace("static bool replay_capture_slice(void);", """static bool replay_capture_slice(void);
static bool replay_publishable(void);""")
replace("""    publish_types = old_types;
    s->used = used;""",
        """    publish_types = old_types;
    if (ordered_replay && role == 0 && !replay_publishable()) return;
    s->used = used;""")
replace("""static bool replay_capture_slice(void) {
    return replay_packet != NULL;
}""",
        """static bool replay_capture_slice(void) {
    return replay_packet != NULL;
}

static bool replay_publishable(void) {
    return replay_packet && replay_packet->valid;
}""")
output.write_text(text)
