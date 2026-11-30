"""Use the saved page directly when the changed row fits inside it."""
from pathlib import Path

p = Path("sparse.c")
source = p.read_text()
old = "static int native_signals[2], compact_nodes;"
assert source.count(old) == 1
source = source.replace(old, "static int native_signals[2], compact_nodes, direct_saved_row;")
old = '    compact_nodes = getenv("GOOSE_NATIVE_WHOLE_NODES") == NULL;'
assert source.count(old) == 1
source = source.replace(old, old + '\n    direct_saved_row = getenv("GOOSE_NATIVE_COPY_ROWS") == NULL;')
old = """            if (!before->pages[(page - before->first) / native_page]) continue;
            uintptr_t begin = (uintptr_t)array.data;"""
new = """            uint32_t saved = before->pages[(page - before->first) / native_page];
            if (!saved) continue;
            const uint8_t *saved_page = sparse_saved + (size_t)(saved - 1) * native_page;
            uintptr_t begin = (uintptr_t)array.data;"""
assert source.count(old) == 1
source = source.replace(old, new)
old = """                uint8_t original[SPARSE_WIDTH];
                sparse_row(before, current, original);"""
new = """                uintptr_t at = (uintptr_t)current;
                uint8_t copy[SPARSE_WIDTH];
                const uint8_t *original;
                if (direct_saved_row && at >= page && at + width <= page + native_page) {
                    original = saved_page + (at - page);
                } else {
                    sparse_row(before, current, copy);
                    original = copy;
                }"""
assert source.count(old) == 1
p.write_text(source.replace(old, new))
