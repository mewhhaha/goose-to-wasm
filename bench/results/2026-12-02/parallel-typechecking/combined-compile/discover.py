#!/usr/bin/env python3
"""Find the private C names in the compile worker's generated trailer."""
from pathlib import Path
import subprocess
import sys

from clang import cindex


source = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2])
marker = b'/* Linux-only measurement of publishing an ordinary ordered checker closure. */'
offset = source.read_bytes().index(marker)
resource = subprocess.check_output(['clang-23', '-print-resource-dir'], text=True).strip()
index = cindex.Index.create()
unit = index.parse(str(source),
                   args=['-isystem', str(Path(resource) / 'include'), '-D_GNU_SOURCE',
                         '-std=gnu11', '-pthread', '-Wno-parentheses-equality'],
                   options=cindex.TranslationUnit.PARSE_SKIP_FUNCTION_BODIES)
errors = [diagnostic for diagnostic in unit.diagnostics if diagnostic.severity >= 3]
assert not errors, errors[:10]

type_or_value = {cindex.CursorKind.FUNCTION_DECL, cindex.CursorKind.VAR_DECL,
                 cindex.CursorKind.TYPEDEF_DECL, cindex.CursorKind.STRUCT_DECL,
                 cindex.CursorKind.UNION_DECL, cindex.CursorKind.ENUM_DECL}
names = set()
for declaration in unit.cursor.get_children():
    location = declaration.location
    if not location.file or location.file.name != str(source) or location.offset < offset:
        continue
    if declaration.kind in type_or_value and declaration.spelling:
        names.add(declaration.spelling)
    if declaration.kind == cindex.CursorKind.ENUM_DECL:
        names.update(child.spelling for child in declaration.get_children()
                     if child.kind == cindex.CursorKind.ENUM_CONSTANT_DECL)
names.difference_update({'enum', 'struct', 'union'})
output.write_text('\n'.join(sorted(names)) + '\n')
