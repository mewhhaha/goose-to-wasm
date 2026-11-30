"""Build the native sparse publication scratch compiler."""
from pathlib import Path
import re
import sys

sources = Path(sys.argv[1])
layout = Path("layout.h").read_text()
source = Path("lookahead-compiler.c").read_text()


def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)


def fields(name, module):
    block = re.search(rf"^struct {name} \{{(.*?)^\}}",
                      (sources / f"{module}.goose").read_text(), re.M | re.S)[1]
    body = re.sub(r"//[^\n]*", "", block)
    return re.findall(r"\b(\w+):\s*(\w+(?:\[>\.\.\]&)?)(?=[ ,\n=])", body)


names = re.findall(r"offsetof\(Delta(Program|Checker),f\d+\), /\* (\w+) \*/", layout)
prefixes = {"Program": "P", "Checker": "C"}
sizes = {"i64": 8, "bool": 1, "CheckList": 24}
header = ["/* Scratch compiler field indices derived from the Goose declarations. */"]
for i, (group, field) in enumerate(names):
    header.append(f"#define T_{prefixes[group]}_{field} {i}")
for group, module in (("Program", "model"), ("Checker", "checker")):
    prefix = prefixes[group]
    for i, (field, kind) in enumerate(fields(group, module)):
        header.append(f"#define {prefix}_{field} f{i}")
        if not kind.endswith("[>..]&"):
            header.append(f'_Static_assert(sizeof(((Delta{group} *)0)->f{i}) == {sizes[kind]}, "{group}.{field}");')

anchor = "/* A child evaluates a real future callee"
replace(anchor, "\n".join(header) + "\n" + Path("sparse.c").read_text() + "\n" +
        Path("merge.c").read_text() + "\n" + Path("capture.c").read_text() + "\n" + anchor)
anchor = "        peer_create(look_state.callee, target, look_len(((DeltaProgram *)g_address(p))->f11));"
replace(anchor, anchor + "\n        native_start(p, c);")
anchor = "            delta_child = 1;\n            look_check(base, p, c, look_state.callee, check, look_state.result);"
replace(anchor, "            delta_child = 1;\n            native_track();\n"
        "            if (native_shared) native_shared->work_start = delta_ns();\n"
        "            look_check(base, p, c, look_state.callee, check, look_state.result);\n"
        "            native_finish(p, c);")
anchor = "        look_check(base, p, c, target, check, &look_state.predecessor);"
replace(anchor, "        native_detach();\n" + anchor)
anchor = "        look_check(base, p, c, target, check, &look_state.serial);"
replace(anchor, """        if (native_shared) {
            native_shared->demand = delta_ns();
            native_ready();
            int status;
            pid_t got;
            if (getenv("GOOSE_NATIVE_WAIT_EXIT")) {
                do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
                if (got != look_state.pid || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
            }
            relocation_capture("ordered-in", p, c);
            native_publish(p, c);
            if (!getenv("GOOSE_NATIVE_WAIT_EXIT")) {
                do { got = waitpid(look_state.pid, &status, 0); } while(got < 0 && errno == EINTR);
                if (got != look_state.pid || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
            }
            relocation_capture("adopted", p, c);
            native_close();
            peer_complete();
            munmap(look_state.result, sizeof(LookWork));
            look_state.enabled = 0;
            return -1;
        }
""" + anchor)
anchor = "    if (lease_active || delta_child) return 0;"
replace(anchor, "    native_note_call(p, c, node, target);\n" + anchor)
Path("native-compiler.c").write_text(source)
