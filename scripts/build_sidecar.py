"""Read the C compilation settings from an upstream Goose .build sidecar."""
import ast
import re
import sys

TOKEN = re.compile(r'\s+|//[^\n]*|/\*.*?\*/|"(?:[^"\\\n]|\\.)*"|[a-zA-Z_][a-zA-Z_0-9]*|[][=;,]|.', re.S)
FIELDS = ("c_sources", "c_headers", "c_include", "c_defines", "c_flags_cc", "c_flags_msvc", "c_libs", "dylibs")
PLATFORMS = ("", "_windows", "_linux", "_macos")


def settings(path):
    text = path.read_text(encoding="utf-8")
    tokens = (m.group() for m in TOKEN.finditer(text)
              if not m.group().isspace() and not m.group().startswith(("//", "/*")))
    token = next(tokens, None)

    def take(expected=None):
        nonlocal token
        if token is None or expected is not None and token != expected:
            raise ValueError(f"{path}: expected {expected or 'value'}, got {token!r}")
        current, token = token, next(tokens, None)
        return current

    def string():
        value = take()
        if not value.startswith('"'):
            raise ValueError(f"{path}: expected a quoted string, got {value!r}")
        try:
            return ast.literal_eval(value)
        except (SyntaxError, ValueError) as exc:
            raise ValueError(f"{path}: invalid string {value!r}") from exc

    entries = {}
    while token is not None:
        key = take()
        if key == "main_thread_only" and key not in entries:
            take("=")
            value = take()
            if value not in ("true", "false"):
                raise ValueError(f"{path}: main_thread_only must be true or false")
            entries[key] = value == "true"
            take(";")
            continue
        if key in entries or key not in {base + plat for base in FIELDS for plat in PLATFORMS}:
            raise ValueError(f"{path}: duplicate or unsupported C build key {key!r}")
        take("=")
        values = []
        if token == "[":
            take("[")
            while token != "]":
                values.append(string())
                if token != ",":
                    break
                take(",")
            take("]")
        else:
            values.append(string())
        entries[key] = values
        take(";")
    suffix = "_windows" if sys.platform == "win32" else "_macos" if sys.platform == "darwin" else "_linux"
    result = {key: entries.get(key, []) + entries.get(key + suffix, []) for key in FIELDS}
    for key in ("c_sources", "c_headers", "c_include"):
        result[key] = [(path.parent / value).resolve(strict=True) for value in result[key]]
    return result


def bind_libraries(text, packages):
    """Apply .build mappings to the compiler's gs_dllib table, in sidecar order."""
    overrides = {}
    for package in packages:
        for entry in package["dylibs"]:
            name, sep, spelling = entry.partition("=")
            if not sep or not name or not spelling or "\0" in spelling:
                raise ValueError(f"expected a dylibs name=spelling, got {entry!r}")
            overrides[name] = spelling
    if not overrides:
        return text

    def replace(match):
        # cc_bytes emits C octal escapes for underscores and UTF-8 bytes.
        name = ast.literal_eval("b" + match[1]).decode("utf-8")
        if name not in overrides:
            return match[0]
        spelling = overrides.pop(name)
        escaped = "".join(f"\\{byte:03o}" for byte in spelling.encode("utf-8"))
        return "{" + match[1] + (',"' + escaped + '"') * 3 + "},"

    text = re.sub(r'^\{("(?:[^"\\\n]|\\.)*"),NULL,NULL,NULL\},$', replace, text, flags=re.M)
    if overrides:
        raise ValueError("unrecognized dylibs name: " + ", ".join(sorted(overrides)))
    return text
