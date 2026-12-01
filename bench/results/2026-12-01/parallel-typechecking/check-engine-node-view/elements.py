#!/usr/bin/env python3
"""Resolve addressable node elements before a generic field reference escapes."""
from pathlib import Path
import sys


source, target = map(Path, sys.argv[1:])
text = source.read_text()


def replace(old, new):
    global text
    assert text.count(old) == 1, old
    text = text.replace(old, new)


anchor = 'static GS_INLINE GRef g_moving(GRef root,int64_t offset) {'
replace(anchor, '''static GS_INLINE GRef g_checked_element(GRef ref, int64_t width) {
    const uintptr_t offset = (uintptr_t)ref - g_checked_origin;
    if (width == 64 && __builtin_expect(offset < g_checked_bytes, 0)) {
        if (g_checked_live[offset >> g_checked_shift]) return g_ref(g_checked_data + offset);
        return g_ref(g_checked_materialize(offset));
    }
    return ref;
}
''' + anchor)
replace('''        return (GRef)(uintptr_t)(base+(uint64_t)index*(uint64_t)width);
    }
    if(kind==5) { GRef base; memcpy(&base,p+offsetof(GSlice,base),sizeof base); return base+(uintptr_t)((uint64_t)index*(uint64_t)width); }''', '''        return g_checked_element(g_ref(base+(uint64_t)index*(uint64_t)width), width);
    }
    if(kind==5) { GRef base; memcpy(&base,p+offsetof(GSlice,base),sizeof base); return g_checked_element(base+(uintptr_t)((uint64_t)index*(uint64_t)width), width); }''')
replace('''        return (GRef)(uintptr_t)(data+(uint64_t)index*(uint64_t)width);
    }
    if(kind==5)''', '''        return g_checked_element(g_ref(data+(uint64_t)index*(uint64_t)width), width);
    }
    if(kind==5)''')
replace('''        return base+(uintptr_t)((uint64_t)index*(uint64_t)width);
    }
    if(kind==0)''', '''        return g_checked_element(base+(uintptr_t)((uint64_t)index*(uint64_t)width), width);
    }
    if(kind==0)''')
target.write_text(text)
