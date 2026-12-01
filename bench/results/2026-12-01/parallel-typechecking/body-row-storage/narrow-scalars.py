#!/usr/bin/env python3
"""Limit scalar hooks to refs derived from 64-byte elements in generated C."""
import argparse
from collections import defaultdict, deque
from pathlib import Path
import re

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('source', type=Path)
cli.add_argument('output', type=Path)
args = cli.parse_args()
source = args.source.read_text()

decl = re.compile(r'^G_L\d+\s+[^\n]+\s+g_fn(\d+)\(([^\n]*)\) \{$', re.M)
identifier = r'g_[sv]\d+'
seed = re.compile(
    r'\b(' + identifier + r')\s*=\s*g_element(?:_at|_unchecked)?(?:_nn)?'
    r'\([^,\n]+,[^,\n]+,[^,\n]+,[^,\n]+,64,')
alias = re.compile(
    r'\b(' + identifier + r')\s*=\s*(?:g_offset\()?(' + identifier + r')'
    r'(?=\s*(?:[;,)]|\+\(uintptr_t\)))')
call = re.compile(r'\bg_fn(\d+)\(([^\n()]*)\);?')
scalar = re.compile(r'\b(g_(?:load|store)(?:_nn)?_[45])\((' + identifier + r')(?=[,)])')

funcs = {}
graph = defaultdict(list)
seen = set()
todo = deque()
for match in decl.finditer(source):
    number = int(match[1])
    end = source.index('\n#endif', match.end())
    body = source[match.end():end]
    if not (seed.search(body) or alias.search(body) or scalar.search(body)):
        continue
    formals = [part.strip().rsplit(' ', 1)[-1].lstrip('*') for part in match[2].split(',')]
    funcs[number] = (match.end(), end, formals)
    for hit in seed.finditer(body):
        mark = (number, hit[1])
        if mark not in seen:
            seen.add(mark)
            todo.append(mark)
    for hit in alias.finditer(body):
        graph[number, hit[2]].append((number, hit[1]))
    for hit in call.finditer(body):
        dest = int(hit[1])
        for slot, arg in enumerate(hit[2].split(',')):
            name = arg.strip()
            if re.fullmatch(identifier, name):
                graph[number, name].append((dest, slot))

while todo:
    mark = todo.popleft()
    for number, target in graph.get(mark, ()):
        if isinstance(target, int):
            dest = funcs.get(number)
            if dest is None or target >= len(dest[2]):
                continue
            target = dest[2][target]
            if not re.fullmatch(identifier, target):
                continue
        follow = (number, target)
        if follow not in seen:
            seen.add(follow)
            todo.append(follow)

parts = []
end = 0
total = 0
for number, (first, last, _) in funcs.items():
    parts.append(source[end:first])
    body = source[first:last]

    def rename(match):
        global total
        if (number, match[2]) not in seen:
            return match[0]
        total += 1
        return 'node_' + match[0]

    body = scalar.sub(rename, body)
    parts.append(body)
    end = last
parts.append(source[end:])
source = ''.join(parts)

for kind in (4, 5):
    for operation in ('load', 'store'):
        for suffix, raw in (('', 'g_address'), ('_nn', 'g_ptr')):
            name = f'g_{operation}{suffix}_{kind}'
            match = re.search(r'^static GS_INLINE [^\n]+\b' + name + r'\([^\n]+\}$', source, re.M)
            if match is None:
                raise ValueError(name)
            trusted = match[0]
            ref = 'p' if suffix else 'g_ref(g_address(p))'
            hook = 'node_overlay_read' if operation == 'load' else 'node_write_ptr'
            checked = f'{hook}({ref})'
            if checked not in trusted:
                raise ValueError(f'{name} has no row access hook')
            raw_body = trusted.replace(checked, raw + '(p)')
            specialized = trusted.replace(name + '(', 'node_' + name + '(', 1)
            fixed = raw_body + '\n' + specialized
            source = source[:match.start()] + fixed + source[match.end():]

# When no load hook is needed, keep the direct scalar loads unchanged.
defined = set(re.findall(r'^static GS_INLINE [^\n]+\b(node_g_load(?:_nn)?_[45])\(', source, re.M))
for kind in (4, 5):
    for suffix in ('', '_nn'):
        name = f'node_g_load{suffix}_{kind}'
        if name not in defined:
            source = source.replace(name + '(', name.removeprefix('node_') + '(')

print(f'{total} scalar sites with {len(seen)} derived refs')
args.output.write_text(source)
