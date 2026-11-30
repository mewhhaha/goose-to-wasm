"""Install a planned publication without an ordered body check."""
from pathlib import Path

base = Path("lookahead-compiler.c").read_text()
capture = Path("capture.c").read_text()
old = Path("adopt.c").read_text()
reader = old[old.index("typedef struct {"):old.index("static int relocation_adopt(")]
adopt = """
static void adopt_projected_state(GRef p, GRef c) {
    const char *script = getenv("GOOSE_RELOCATION_ADOPT");
    const char *dir = getenv("GOOSE_RELOCATION_CAPTURE");
    const char *layout = getenv("GOOSE_RELOCATION_LAYOUT");
    const char *sources = getenv("GOOSE_RELOCATION_SOURCES");
    const char *prior = getenv("GOOSE_RELOCATION_PRIOR");
    const char *log = getenv("GOOSE_OWNER_LOG");
    if (!script || !dir || !layout || !sources || !prior || !log) abort();
    char patch[4096], report[4096];
    int n = snprintf(patch, sizeof patch, "%s/adopt.patch", dir);
    int m = snprintf(report, sizeof report, "%s/adopt.json", dir);
    if (n < 0 || (size_t)n >= sizeof patch || m < 0 || (size_t)m >= sizeof report) abort();
    relocation_capture("ordered-in", p, c);
    uint64_t started = delta_ns();
    pid_t child = fork();
    if (child < 0) abort();
    if (!child) {
        execlp("python3", "python3", script, "--images", dir, "--trace", log, "--layout", layout,
               "--sources", sources, "--prior-scripts", prior, "--patch", patch,
               "--out", report, (char *)NULL);
        _exit(125);
    }
    int status;
    pid_t got;
    do { got = waitpid(child, &status, 0); } while (got < 0 && errno == EINTR);
    if (got != child || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
    uint64_t planned = delta_ns();
    relocation_patch(p, c, patch, 0);
    size_t size = relocation_patch(p, c, patch, 1);
    fprintf(stderr, "PROJECTED_INSTALL %zu %" PRIu64 " %" PRIu64 "\\n",
            size, planned - started, delta_ns() - planned);
    if (getenv("GOOSE_RELOCATION_VERIFY")) relocation_capture("adopted", p, c);
}
"""


def replace(old, new):
    global base
    assert base.count(old) == 1, old
    base = base.replace(old,new)


replace("static int owner_tracking;", """static int owner_tracking;
static int owner_fd = STDERR_FILENO;""")
replace('    owner_tracking = getenv("GOOSE_OWNER_TRACE") ? stage : 0;',
        '''    owner_tracking = getenv("GOOSE_OWNER_TRACE") ? stage : 0;
    const char *path = getenv("GOOSE_OWNER_LOG");
    if (owner_tracking && path && owner_fd == STDERR_FILENO) {
        owner_fd = open(path,O_WRONLY|O_CREAT|O_APPEND|O_CLOEXEC,0600);
        if (owner_fd < 0) abort();
    }''')
assert base.count('write(STDERR_FILENO, row, (size_t)n)') == 2
base = base.replace('write(STDERR_FILENO, row, (size_t)n)','write(owner_fd, row, (size_t)n)')
replace("/* A child evaluates a real future callee",
        "#include <sys/stat.h>\n" + capture + reader + adopt + "\n/* A child evaluates a real future callee")
replace("        look_state.result = memory;","""        look_state.result = memory;
        relocation_capture("fork", p, c);""")
replace("            look_check(base, p, c, look_state.callee, check, look_state.result);",
        """            look_check(base, p, c, look_state.callee, check, look_state.result);
            relocation_capture("worker", p, c);""")
replace("        owner_enter('S');",
        """        if (getenv("GOOSE_RELOCATION_ADOPT")) {
            int status;
            pid_t got;
            do { got = waitpid(look_state.pid, &status, 0); } while (got < 0 && errno == EINTR);
            if (got != look_state.pid || !WIFEXITED(status) || WEXITSTATUS(status) != 0) abort();
            owner_stop();
            adopt_projected_state(p, c);
            peer_complete();
            munmap(look_state.result, sizeof(LookWork));
            look_state.enabled = 0;
            return -1;
        }
        relocation_capture("ordered-in", p, c);
        owner_enter('S');""")
replace("        owner_stop();\n        int status;",
        '        owner_stop();\n        relocation_capture("ordered-out", p, c);\n        int status;')
Path("install-compiler.c").write_text(base)
