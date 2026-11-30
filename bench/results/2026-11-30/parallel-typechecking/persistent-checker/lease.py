"""Add a native worker at the call boundary in the ordered-delta compiler."""
from pathlib import Path
import re

path = Path("linked.c")
source = path.read_text()


def once(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


def wrapper(operation):
    match = re.search(
        rf"^(G_L\d+ g_t\d+ (g_fn\d+)\([^\n]+\)) \{{[^\n]*\n"
        rf"(?:return )?delta_{operation}_native\(", source, re.M
    )
    assert match, operation
    return match[2]


begin, end = wrapper("begin"), wrapper("end")
begin_call = re.search(rf"^g_v\d+={begin}\((.+)\);$", source, re.M)
assert begin_call
end_call = re.search(rf"^{end}\((.+)\);$", source[begin_call.end():], re.M)
assert end_call
body = source[begin_call.end():begin_call.end() + end_call.start()]
calls = re.findall(r"^(g_fn\d+)\((g_base\+\d+|g_base),g_v\d+,g_v\d+,g_v\d+\);$", body, re.M)
assert len(calls) == 1, calls
fn, base = calls[0]
assert base == begin_call[1].split(",")[0], (base, begin_call[1])

anchor = "static int64_t delta_begin_native(void *, void *, int64_t, int64_t);"
once(anchor, """typedef void (*LeaseCheck)(int64_t, GRef, GRef, int64_t);
static int64_t lease_begin_native(int64_t, GRef, GRef, int64_t, int64_t, LeaseCheck);
""" + anchor)
once(begin_call[0], re.sub(rf"={begin}\((.+)\);", rf"=lease_begin_native(\1,{fn});", begin_call[0]))
once("G_SHARED GS_TLS GRegion g_fixed_region;", """G_SHARED GS_TLS GRegion g_fixed_region_local;
G_SHARED GS_TLS GRegion *g_lease_fixed_pointer;
#define g_fixed_region (*(g_lease_fixed_pointer ? g_lease_fixed_pointer : &g_fixed_region_local))
""")
Path("leased.c").write_text(source + "\n" + Path("lease.c").read_text())
