/* Private bridge for the Linux benchmark binary only. */
#include <dirent.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
static void (*probe_batch)(size_t,size_t,const uint8_t *,size_t);
static pid_t probe_child;
static int probe_fd, probe_trace, probe_stream;
static double probe_started;
static double probe_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return 1000.*t.tv_sec + t.tv_nsec/1.e6;
}
static void probe_mark(const char *msg) {
    if (probe_trace) fprintf(stderr, "probe %s %.3f\n", msg, probe_now()-probe_started);
}
static int probe_allow(void) {
    char c;
    probe_mark("ready");
    ssize_t n;
    do { n=read(probe_fd,&c,1); } while (n<0 && errno==EINTR);
    return n==1 && c=='Y';
}
static int64_t g_probe(int64_t op, int64_t opt, int64_t jobs, GSlice cache,
                       GSlice bytes, GSlice dest) {
    if (op>=0) {
        probe_mark("aot");
        return g_wtime_aot_emit(op,opt,jobs,cache,bytes,dest);
    }
    if (op==-4) {
        if (probe_stream) {
            void (*start)(size_t,size_t) = dlsym(g_wtime_aot_handle,"probe_begin");
            probe_batch=dlsym(g_wtime_aot_handle,"probe_batch");
            if (start && probe_batch) { probe_mark("pack"); start(opt,jobs); }
            else probe_batch=NULL;
        }
        return 0;
    }
    if (op==-5) {
        if (probe_batch) probe_batch(opt,jobs,g_address(bytes.base),bytes.len);
        return 0;
    }
    if (op==-2) _exit(opt==0 ? 0 : 1);
    if (op==-3) {
        probe_mark("checked");
        if (opt) {
            while (send(probe_fd,"Y",1,MSG_NOSIGNAL)<0 && errno==EINTR) {}
        }
        close(probe_fd);
        int status=0;
        pid_t pid;
        do { pid=waitpid(probe_child,&status,0); } while (pid<0 && errno==EINTR);
        int used=opt && pid==probe_child && WIFEXITED(status) && WEXITSTATUS(status)==0;
        probe_mark(used?"used":"discarded");
        return used;
    }
    const char *mode=getenv("GOOSE_PROBE");
    if (!mode || getenv("WTIME_AOT_BIN")) return 0;
    probe_trace = getenv("PROBE_TRACE")!=NULL;
    probe_started=probe_now();
    probe_stream = !strcmp(mode,"stream") || !strcmp(mode,"both");
    g_wtime_aot_load();
    if (g_wtime_aot_state!=1) return 0;
    if (strcmp(mode,"both") && strcmp(mode,"overlap")) return 0;
    void (*gate)(int (*)(void))=dlsym(g_wtime_aot_handle,"probe_gate");
    if (!gate) return 0;
    /* Never fork a multithreaded compiler. Check actual process state after
       stopping any pool left from a parallel parse. */
    g_cpool_shutdown();
    /* Goose's detached threads report completion before OS teardown.
       Bound the wait and revert to the checked path on uncertainty. */
    for (int attempt=0;;attempt++) {
        DIR *dir=opendir("/proc/self/task");
        if (!dir) return 0;
        int count=0;
        struct dirent *entry;
        errno=0;
        while ((entry=readdir(dir))) if (entry->d_name[0]!='.') count++;
        int failed=errno;
        closedir(dir);
        if (failed) return 0;
        if (count==1) break;
        if (attempt==40) return 0;
        usleep(100);
    }
    int pair[2];
    if (socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair)) return 0;
    int n = getenv("PROBE_CHECK_JOBS") ? atoi(getenv("PROBE_CHECK_JOBS")) : 2;
    if (n<1 || n>=jobs) n=2;
    probe_child=fork();
    if (probe_child<0) {close(pair[0]); close(pair[1]); return 0;}
    if (!probe_child) {
        close(pair[0]);
        probe_fd=pair[1];
        if (!probe_trace) { int fd=open("/dev/null",O_WRONLY); if(fd<0) _exit(1); dup2(fd,2); close(fd); }
        gate(probe_allow);
        probe_mark("child");
        return n-jobs;
    }
    close(pair[1]);
    probe_fd=pair[0];
    probe_mark("parent");
    return n;
}
