#!/usr/bin/env python3
"""Build a separate checked-attribute call graph for the first Blot2 worker."""
from collections import defaultdict, deque
from pathlib import Path
import re
import sys


source, target = map(Path, sys.argv[1:])
here = Path(__file__).parent
value = source.read_text()


def replace(old, new):
    global value
    assert value.count(old) == 1, old
    value = value.replace(old, new)


runtime = '/* Linux-only measurement of publishing an ordinary ordered checker closure. */'
head, implementation = value.split(runtime)
header = re.compile(r'^G_L\d+\s+[^\n]+\s+g_fn(\d+)\([^\n]*\) \{$', re.M)
reference = re.compile(r'\bg_fn(\d+)\b')
entry, = set(re.findall(r'=lease_begin_native\([^;]+,g_fn(\d+)\);', head))
functions = {}
for match in header.finditer(head):
    end = head.index('\n#endif', match.end())
    body = head[match.start():end]
    assert re.search(r'\n\}(?:\n#undef [^\n]+)*$', body.rstrip()), match[1]
    functions[match[1]] = body
assert entry in functions

reachable = {entry}
pending = deque([entry])
parents = defaultdict(set)
while pending:
    caller = pending.popleft()
    for child in reference.findall(functions[caller].split(' {', 1)[1]):
        if child not in functions:
            continue
        parents[child].add(caller)
        if child not in reachable:
            reachable.add(child)
            pending.append(child)

slots = {1: ('g_t5', 8, 'flags'), 10: ('g_t4', 48, 'type'),
         11: ('g_t4', 52, 'symbol'), 12: ('g_t4', 56, 'scope')}
access = re.compile(r'\(\((const )?g_t17\*\)(g_ptr|g_address)\((g_[sv]\d+)\)\)->f(1[012]|1)\b')
memory = re.compile(r'\b(g_(?:load|store)(?:_nn)?_(?:4|5|17))\(')


def dense_field(match):
    qualifier, resolve, ref, index = match.groups()
    width, offset, attribute = slots[int(index)]
    return (f'(*({qualifier or ""}{width}*)dense_field({resolve}({ref}),{offset},'
            f'offsetof(DenseAttributes, {attribute})))')


changed = {}
fields = reads = 0
for number in reachable:
    body, hits = access.subn(dense_field, functions[number])
    fields += hits
    body, hits = memory.subn(r'dense_\1(', body)
    reads += hits
    if body != functions[number]:
        changed[number] = body

cloned = set(changed)
pending = deque(changed)
while pending:
    for caller in parents[pending.popleft()]:
        if caller not in cloned:
            cloned.add(caller)
            pending.append(caller)
assert entry in cloned and fields > 900 and reads > 1000, (len(cloned), fields, reads)


def dense_ref(match):
    return 'dense_' + match[0] if match[1] in cloned else match[0]


prototypes, bodies = [], []
for number, original in functions.items():
    if number not in cloned:
        continue
    body = reference.sub(dense_ref, changed.get(number, original))
    body = re.sub(r'^G_L\d+ ', 'static ', body, count=1)
    prototypes.append(body.split(' {', 1)[0] + ';')
    bodies.append(body)

helpers = []
for width, type_name in ((4, 'g_t4'), (5, 'g_t5'), (17, 'g_t17')):
    for suffix, resolve in (('', 'g_address'), ('_nn', 'g_ptr')):
        load = f'dense_g_load{suffix}_{width}'
        store = f'dense_g_store{suffix}_{width}'
        if width == 17:
            get = f'return dense_node_read({resolve}(p));'
            put = f'dense_node_write({resolve}(p), v);'
        else:
            get = f'{type_name} v; dense_scalar_read(&v, {resolve}(p), sizeof v); return v;'
            put = f'dense_scalar_write({resolve}(p), &v, sizeof v);'
        helpers += [f'static GS_INLINE {type_name} {load}(GRef p) {{ {get} }}',
                    f'static GS_INLINE void {store}(GRef p, {type_name} v) {{ {put} }}']

injected = '\n'.join([(here / 'attributes.c').read_text(), *helpers, *prototypes, *bodies])
value = head + injected + '\n' + runtime + implementation
anchor = 'static bool first_brief_look;'
replace(anchor, anchor + '\nstatic void first_dense_begin(void);\nstatic void first_dense_materialize(void);')
replace('''    first_look_lengths(program, checker, work->before);
    work->began = first_delta_ns();
    check(base, p, c, target);
    work->ended = first_delta_ns();''', f'''    first_look_lengths(program, checker, work->before);
    bool dense = first_owned_side == first_WORKER && first_compile_predecessor &&
                 check == g_fn{entry} && combined_first_getenv("GOOSE_NATIVE_DENSE_FIELDS");
    if (dense) first_dense_begin();
    work->began = first_delta_ns();
    if (dense) dense_g_fn{entry}(base, p, c, target);
    else check(base, p, c, target);
    work->ended = first_delta_ns();
    if (dense) first_dense_materialize();''')
anchor = 'static int64_t first_lookahead(int64_t base,'
replace(anchor, (here / 'materialize.c').read_text() + '\n' + anchor)
print(f'Generated {len(cloned)} alternate functions, including {fields} direct attribute accesses and {reads} load/store sites')
target.write_text(value)
