// Diagnostic probe for the native Linux x86-64 driver. Never linked into goosew.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <link.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

static int output = -1;
static uintptr_t base;
static int (*read_clock)(clockid_t, struct timespec *);
static int (*launch)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static int (*broadcast)(pthread_cond_t *);

static int executable(struct dl_phdr_info *info, size_t size, void *data) {
    base = info->dlpi_addr;
    return 1;
}

static uint64_t ns(struct timespec t) { return t.tv_sec * 1000000000ULL + t.tv_nsec; }

static uint64_t now(void) {
    struct timespec t;
    read_clock(CLOCK_MONOTONIC, &t);
    return ns(t);
}

// One fixed-size write per event, including from the signal handler.
// Keep signal samples free of allocation, stdio and symbol resolution.
static void record(char kind, uint64_t time, uintptr_t pc) {
    int saved = errno;
    uint64_t event[] = {kind, gettid(), time, pc, 0, 0};
    if (kind != 'S') {
        struct timespec cpu;
        struct rusage usage;
        read_clock(CLOCK_THREAD_CPUTIME_ID, &cpu);
        getrusage(RUSAGE_THREAD, &usage);
        event[4] = ns(cpu);
        event[5] = usage.ru_minflt;
    }
    if (write(output, event, sizeof event) != sizeof event)
        _exit(125);
    errno = saved;
}

static void sample(int sig, siginfo_t *info, void *context) {
    uintptr_t pc = ((ucontext_t *)context)->uc_mcontext.gregs[REG_RIP];
    record('S', now(), pc - base);
}

static timer_t start_timer(void) {
    struct sigevent target = {
        .sigev_notify = SIGEV_THREAD_ID, .sigev_signo = SIGPROF, ._sigev_un._tid = gettid()};
    struct itimerspec interval = {{0, 997000}, {0, 997000}};
    timer_t timer;
    if (timer_create(CLOCK_THREAD_CPUTIME_ID, &target, &timer) ||
        timer_settime(timer, 0, &interval, NULL))
        _exit(126);
    return timer;
}

__attribute__((constructor)) static void init(void) {
    read_clock = dlsym(RTLD_NEXT, "clock_gettime");
    launch = dlsym(RTLD_NEXT, "pthread_create");
    broadcast = dlsym(RTLD_NEXT, "pthread_cond_broadcast");
    const char *fd = getenv("GOOSE_PROBE_FD");
    if (!fd || !read_clock || !launch || !broadcast)
        _exit(124);
    output = atoi(fd);
    dl_iterate_phdr(executable, NULL);
    struct sigaction action = {.sa_flags = SA_SIGINFO | SA_RESTART, .sa_sigaction = sample};
    if (sigaction(SIGPROF, &action, NULL))
        _exit(126);
    record('M', now(), 0);
    start_timer();
}

int clock_gettime(clockid_t clock, struct timespec *t) {
    if (!read_clock)
        read_clock = dlsym(RTLD_NEXT, "clock_gettime");
    int rc = read_clock(clock, t);
    if (!rc && output >= 0 && clock == CLOCK_MONOTONIC)
        record('C', ns(*t), (uintptr_t)__builtin_return_address(0) - base);
    return rc;
}

struct job {
    void *(*fn)(void *);
    void *arg;
    uint64_t requested;
};

static void *run(void *arg) {
    struct job job = *(struct job *)arg;
    free(arg);
    record('T', now(), job.requested);
    timer_t timer = start_timer();
    void *result = job.fn(job.arg);
    timer_delete(timer);
    return result;
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attr, void *(*fn)(void *), void *arg) {
    struct job *job = malloc(sizeof *job);
    if (!job)
        return EAGAIN;
    *job = (struct job){fn, arg, now()};
    record('F', job->requested, 0);
    int rc = launch(thread, attr, run, job);
    if (rc)
        free(job);
    return rc;
}

int pthread_cond_broadcast(pthread_cond_t *cond) {
    record('B', now(), (uintptr_t)__builtin_return_address(0) - base);
    return broadcast(cond);
}
