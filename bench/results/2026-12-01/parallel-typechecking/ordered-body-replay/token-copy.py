#!/usr/bin/env python3
"""Stage newly interned text and scope name references in receiver order."""
from pathlib import Path
import sys


source, output = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(f"expected exactly one occurrence of {old!r}")
    text = text.replace(old, new)


replace("""        for (int64_t i = 0; i < count; i++) {
            uint8_t *row = replay_staged->bytes + cursor;
            if (table->domain == O_SPECS) {""",
        """        if (table->table == T_P_text) {
            memcpy(replay_staged->bytes + cursor, sender->bytes + sender->at[t], (size_t)count);
            cursor += (size_t)count;
            continue;
        }
        for (int64_t i = 0; i < count; i++) {
            uint8_t *row = replay_staged->bytes + cursor;
            if (table->domain == O_SPECS) {""")
replace("""        for (size_t field = 62; field < 78; field += 4) row_i32(row, field, O_SYMBOLS);
    } else if (table == T_C_need_frames""",
        """        for (size_t field = 62; field < 78; field += 4) {
            if (ordered_replay && cell32(row, field) >= 0) {
                size_t hash_field = field + 16;
                int32_t hash = cell32(row, hash_field);
                if (hash < 0)
                    state_put32(row, hash_field, -1 - live_node_id(O_TOKENS, -(int64_t)hash - 1));
            }
            row_i32(row, field, O_SYMBOLS);
        }
    } else if (table == T_C_need_frames""")
output.write_text(text)
