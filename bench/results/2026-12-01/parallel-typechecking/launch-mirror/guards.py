#!/usr/bin/env python3
"""Share guarded launch views and test unread private pages as preimages."""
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


replace("static bool launch_mirror_file_page(uint64_t entry)", "static bool launch_mirror_original_page(uint64_t entry)")
replace("""    return (entry & (file_page | present)) == (file_page | present);""",
        """    const uint64_t swapped = UINT64_C(1) << 62;
    uint64_t state = entry & (file_page | present | swapped);
    return state == 0 || state == (file_page | present);""")
replace("""    /* A private write replaces the original file page with an anonymous
       page. Unmapped and swapped entries take the byte comparison path. */""",
        """    /* The canonical address is still a private mapping of this file
       range. An unread page faults in its original bytes. A private write
       leaves an anonymous present or swapped page. */""")
replace("launch_mirror_file_page(page_flags[index])", "launch_mirror_original_page(page_flags[index])")
replace("    size_t mirror_offset;\n    bool hidden", "    size_t mirror_offset;\n    uint8_t *guard_view;\n    bool hidden")
replace("static void *copy_replica_parts(", Path(__file__).with_name("guards.c").read_text() + "\nstatic void *copy_replica_parts(")
replace("static void reset_inherited_holes(void) {", """static void discard_guard_views(void);

static void reset_inherited_holes(void) {
    discard_guard_views();""")
replace("""            if (h->image && mprotect(h->image, h->bytes, PROT_READ) != 0) return false;
        }
    }
    fprintf(stderr, "LIVE_INHERIT_HOLES""",
        """            if (h->image && mprotect(h->image, h->bytes, PROT_READ) != 0) return false;
        }
        replica_early_guard = prepare_guard_views();
    }
    fprintf(stderr, "LIVE_INHERIT_HOLES""")
replace("""            if (launch_mirror_fd >= 0 && h->image)
                mapped = mmap""",
        """            if (h->guard_view)
                mapped = mremap(h->guard_view, h->bytes, h->bytes,
                                MREMAP_MAYMOVE | MREMAP_FIXED, h->address);
            else if (launch_mirror_fd >= 0 && h->image)
                mapped = mmap""")
args.output.write_text(source)
