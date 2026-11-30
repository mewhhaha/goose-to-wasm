/* Run the scratch compiler under a process-local Linux huge-page policy. */
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    if (!strcmp(argv[1], "off")) {
        if (prctl(PR_SET_THP_DISABLE, 1L, 0L, 0L, 0L) != 0 ||
            prctl(PR_GET_THP_DISABLE, 0L, 0L, 0L, 0L) != 1) {
            perror("disable transparent huge pages");
            return 3;
        }
    } else if (strcmp(argv[1], "default")) {
        return 2;
    }
    execv(argv[2], argv + 2);
    perror("exec compiler");
    return 4;
}
