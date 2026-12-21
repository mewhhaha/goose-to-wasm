/* Count runtime allocation separately from program data-stack growth. */
#include <stdlib.h>
#include <assert.h>
static int calls;
static void *count_malloc(size_t n) { calls++; return malloc(n); }
static void *count_calloc(size_t n,size_t width) { calls++; return calloc(n,width); }
static void *count_realloc(void *old,size_t n) { calls++; return realloc(old,n); }
#define malloc count_malloc
#define calloc count_calloc
#define realloc count_realloc
#define GS_NEED_THREADS 1
#define GS_STACK_RESERVE (64u << 20)
#include "../runtime/runtime.h"
#include "../runtime/runtime_impl.h"
#include "../runtime/runtime_threads.h"
#include "../storage.h"
#include "../storage_runtime.h"
#include "../threads.h"

int main(int argc,char **argv) {
    g_runtime_start(argc,argv,2,0);
    GArray a=g_mapped_array(0),b=g_mapped_array(1);
    uint8_t *base=a.data;
    int before=calls;
    for(int64_t i=0;i<65536;i++) {
        g_push(g_ref(&a),3,-1,0,8,&i);
        g_push(g_ref(&b),3,-1,0,8,&i);
    }
    assert(calls==before && a.data==base && a.region!=b.region);
    assert(a.region->stack.top==base+8*65536 && b.region->stack.top==b.data+8*65536);
    int64_t last;
    memcpy(&last,base+8*65535,sizeof last);
    assert(last==65535);
    gs_queue q=GS_QUEUE_INIT;
    gs_qinit(&q);
    before=calls;
    assert(gs_qput(&q,base,8));
    assert(calls==before+1);
    gs_qfree(&q);
    puts("stack and queue allocation ok");
    return 0;
}
