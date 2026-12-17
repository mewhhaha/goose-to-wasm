#define _GNU_SOURCE
#include <time.h>
#include <stdio.h>
#include <pthread.h>
#include <dlfcn.h>
#include <stdint.h>
static int (*real_wait)(pthread_cond_t*,pthread_mutex_t*);
static pthread_t caller;
static uint64_t stamp(clockid_t which) {
    struct timespec t;
    clock_gettime(which,&t);
    return 1000000000ull*t.tv_sec+t.tv_nsec;
}
__attribute__((constructor)) static void init(void) {
    caller=pthread_self();
    real_wait=dlsym(RTLD_NEXT, "pthread_cond_wait");
}
int pthread_cond_wait(pthread_cond_t*c,pthread_mutex_t*m){
    if (!pthread_equal(caller,pthread_self())) return real_wait(c,m);
    uint64_t cpu=stamp(CLOCK_THREAD_CPUTIME_ID),a=stamp(CLOCK_MONOTONIC);
    int rc=real_wait(c,m);
    uint64_t b=stamp(CLOCK_MONOTONIC);
    Dl_info info;
    void *pc=__builtin_return_address(0);
    if(dladdr(pc,&info))dprintf(2,"%lx %.3f %.3f\n",(uintptr_t)pc-(uintptr_t)info.dli_fbase,cpu*1e-6,(b-a)*1e-6);
    return rc;
}
