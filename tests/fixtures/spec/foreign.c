#include <stdint.h>
#include <assert.h>
#include <string.h>
#include "goose.h"

#pragma pack(push,1)
typedef struct { uint8_t n, data[4096]; } Big;
typedef struct { uint8_t flag; uint32_t v; int16_t bias; } Small;
#pragma pack(pop)
typedef struct { uint16_t *data; int64_t len; } Words;

void poison(void *p) {
    uint8_t *raw=p;
    assert(raw[0]==7 && raw[4]==42);
    memset(raw+1,0xa5,3);
}

Big swap_big(Big b) {
    assert(b.n==3 && b.data[0]==4 && b.data[4095]==4);
    b.n=9;
    b.data[4095]=42;
    return b;
}

Small inspect(Small s, Words w, uint8_t *ref) {
    const uint8_t packed[]={1,4,3,2,1,254,255};
    assert(sizeof s==sizeof packed && !memcmp(&s,packed,sizeof packed));
    assert(w.len==2 && w.data[0]==1 && w.data[1]==257 && *ref==8);
    w.data[1]=19;
    *ref=7;
    return (Small){0,45,-8};
}

void build(gs_rref out) {
    assert(out.stk->top==out.hdr->base+out.hdr->len);
    gs_bld_append(out,"fix",3);
}

int64_t tick(void) {
    static int64_t n;
    return ++n;
}
