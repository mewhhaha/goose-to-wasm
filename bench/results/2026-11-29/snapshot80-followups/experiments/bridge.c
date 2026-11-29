extern char *__real_getenv(const char *);
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdlib.h>
char *__wrap_getenv(const char *key) {
    static char rev[2];
    if (strcmp(key, "GOOSE_EXPERIMENT_BRANCH") || !__real_getenv("GOOSE_PREFIX_EXPERIMENT")) return __real_getenv(key);
    if (rev[0]) return rev;
    g_cpool_shutdown();
    char c;
    if (write(2, "CHECKPOINT\n", 11) < 0) _exit(4);
    while (read(0, &c, 1) == 1) {
        if (c < '0' || c > '9') continue;
        pid_t pid = fork();
        if (pid < 0) _exit(5);
        if (!pid) { rev[0] = c; return rev; }
        int status;
        if (waitpid(pid, &status, 0) != pid || status) _exit(6);
        if (write(2, "COMPLETE\n", 9) < 0) _exit(7);
    }
    _exit(0);
}
