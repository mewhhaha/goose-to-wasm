"""Add state capture to the callee exchange prototype."""
from pathlib import Path

original = Path("lookahead-compiler.c").read_text()


def substitute(old, new):
    global original
    assert original.count(old) == 1, old
    original = original.replace(old, new)


anchor = "/* A child evaluates a real future callee"
substitute(anchor, Path("capture.c").read_text() + "\n" + anchor)
anchor = "        look_state.result = memory;\n        peer_create"
substitute(anchor, '        look_state.result = memory;\n        relocation_capture("fork", p, c);\n        peer_create')
anchor = "            look_check(base, p, c, look_state.callee, check, look_state.result);"
substitute(anchor, anchor + '\n            relocation_capture("worker", p, c);')
anchor = "        look_check(base, p, c, target, check, &look_state.serial);"
substitute(anchor, '        relocation_capture("ordered-in", p, c);\n' + anchor +
           '\n        relocation_capture("ordered-out", p, c);')
substitute(anchor, """        if (getenv("GOOSE_RELOCATION_ADOPT")) {
            int status;
            pid_t got;
            do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
            if (got != look_state.pid || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
            if (!relocation_adopt(p, c)) abort();
            relocation_capture("adopted", p, c);
            peer_complete();
            munmap(look_state.result, sizeof(LookWork));
            look_state.enabled = 0;
            return -1;
        }
""" + anchor)
point = "/* A child evaluates a real future callee"
substitute(point, Path("adopt.c").read_text() + "\n" + point)
point = "    if (lease_active || delta_child) return 0;"
substitute(point, "    relocation_note_call(p, c, node, target);\n" + point)
Path("capture-compiler.c").write_text(original)
