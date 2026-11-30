"""Capture the source token of generated operations rather than their minted name."""
from pathlib import Path

path = Path("lookahead.c")
source = path.read_text()
old = "    int32_t body_tokens[LOOK_MAX_BODIES];"
new = old + "\n    int32_t body_origins[LOOK_MAX_BODIES], body_operators[LOOK_MAX_BODIES];"
assert source.count(old) == 1
source = source.replace(old, new)
old = "        work->body_tokens[i] = look_node(program, function).f3;"
new = """        g_t17 body = look_node(program, function);
        work->body_tokens[i] = body.f3;
        work->body_origins[i] = body.f3;
        work->body_operators[i] = -1;
        if ((body.f1 & 17179869184LL) && body.f8 >= 0) {
            work->body_origins[i] = look_node(program, body.f8).f3;
            work->body_operators[i] = body.f13;
        }"""
assert source.count(old) == 1
source = source.replace(old, new)
old = '    putc(\'\\n\', stderr);\n}\n\nstatic int64_t lookahead'
new = """    putc('\\n', stderr);
    fprintf(stderr, "LOOK_ORIGINS %s", name);
    for (int64_t i=0; i<work->growth[6]; i++)
        fprintf(stderr, " %" PRId32 ":%" PRId32, work->body_origins[i], work->body_operators[i]);
    putc('\\n', stderr);
}

static int64_t lookahead"""
assert source.count(old) == 1
path.write_text(source.replace(old, new))
