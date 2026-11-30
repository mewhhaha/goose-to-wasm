/* Native disjoint append ownership for independently resolved identity pairs. */
#include <assert.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    const int64_t *pos,*end;
} Input;
typedef struct {
    int64_t first,wlen,plen;
    int64_t *map;
    bool *seen;
    const int64_t *reference;
} Table;
typedef struct {
    const int64_t *data;
    int64_t count,width,ntables;
} Events;
typedef struct {
    Events worker,prior;
    const int64_t *pairs;
    size_t count;
    Table *tables;
    size_t ntables;
} Planner;
typedef struct {
    const Events *events;
    int64_t at,end,child;
    size_t table;
    bool valid;
} Span;

static const int64_t *read_words(Input *in,size_t n) {
    assert(n<=(size_t)(in->end-in->pos));
    const int64_t *r=in->pos;
    in->pos+=n;
    return r;
}
static const int64_t *event(const Events *e,int64_t id) {
    assert(id>=0 && id<e->count);
    return e->data+id*e->width;
}
static Span begin(const Events *e,int64_t id,size_t t) {
    const int64_t *r=event(e,id);
    return (Span){e,r[2+t],r[2+e->ntables+t],r[0],t,true};
}
static bool next(Span *s,int64_t *first,int64_t *end) {
    while(s->valid) {
        *first=s->at;
        if(s->child>=0) {
            const int64_t *c=event(s->events,s->child);
            *end=c[2+s->table];
            s->at=c[2+s->events->ntables+s->table];
            s->child=c[1];
        } else {
            *end=s->end;
            s->valid=false;
        }
        if(*first>*end) return false;
        if(*first<*end) return true;
    }
    return false;
}
static int64_t length(Span s,int64_t base,int64_t limit) {
    int64_t at=0,end=0,count=0,previous=base;
    // The input can contain temporarily popped lists. Reject a negative
    // interval (even an empty interval list following it).
    while(next(&s,&at,&end)) {
        if(at<previous || end>limit) return -1;
        count+=end-at;
        previous=end;
    }
    return s.valid || at>end ? -1 : count;
}
static bool pair_span(Table *m,Span w,Span p,int64_t expected,bool write) {
    int64_t wl=0,we=0,pl=0,pe=0;
    for(int64_t i=0;i<expected;i++) {
        if(wl==we) assert(next(&w,&wl,&we));
        if(pl==pe) assert(next(&p,&pl,&pe));
        int64_t local=wl++-m->first,prior=pl++-m->first;
        if(m->map[local]>=0 || m->seen[prior]) return false;
        if(write) {
            m->map[local]=prior+m->first;
            m->seen[prior]=true;
        }
    }
    return true;
}
static void make_maps(Planner *plan) {
    for(size_t t=0;t<plan->ntables;t++) {
        Table *m=&plan->tables[t];
        for(int64_t i=0;i<m->wlen-m->first;i++) m->map[i]=-1;
        memset(m->seen,0,(size_t)(m->plen-m->first)*sizeof(bool));
        for(size_t k=0;k<plan->count;k++) {
            Span w=begin(&plan->worker,plan->pairs[k*2],t);
            Span p=begin(&plan->prior,plan->pairs[k*2+1],t);
            int64_t n=length(w,m->first,m->wlen);
            if(n<=0 || n!=length(p,m->first,m->plen)) continue;
            if(pair_span(m,w,p,n,false)) assert(pair_span(m,w,p,n,true));
        }
    }
}
static uint64_t now(void) {
    struct timespec t;
    assert(clock_gettime(CLOCK_MONOTONIC_RAW,&t)==0);
    return (uint64_t)t.tv_sec*1000000000+(uint64_t)t.tv_nsec;
}
static Planner decode(Input in) {
    const int64_t *header=read_words(&in,5);
    assert(header[0]==INT64_C(0x474f4f5345435552));
    Planner p={.ntables=(size_t)header[1],.count=(size_t)header[4]};
    p.tables=calloc(p.ntables,sizeof *p.tables);
    assert(p.tables);
    for(size_t t=0;t<p.ntables;t++) {
        const int64_t *sizes=read_words(&in,3);
        Table *m=&p.tables[t];
        m->first=sizes[0];m->wlen=sizes[1];m->plen=sizes[2];
        assert(m->first<=m->wlen && m->first<=m->plen);
        m->map=malloc(((size_t)(m->wlen-m->first)+1)*sizeof *m->map);
        m->seen=malloc(((size_t)(m->plen-m->first)+1)*sizeof *m->seen);
        assert(m->map && m->seen);
    }
    int64_t stride=2+2*header[1];
    p.worker=(Events){read_words(&in,stride*header[2]),header[2],stride,header[1]};
    p.prior=(Events){read_words(&in,stride*header[3]),header[3],stride,header[1]};
    p.pairs=read_words(&in,2*p.count);
    for(size_t t=0;t<p.ntables;t++) {
        Table *m=&p.tables[t];
        m->reference=read_words(&in,m->wlen-m->first);
    }
    assert(in.pos==in.end);
    return p;
}

int main(int argc,char **argv) {
    assert(argc==3);
    int fd=open(argv[1],O_RDONLY|O_CLOEXEC);
    struct stat size;
    assert(fd>=0 && fstat(fd,&size)==0 && size.st_size>0 && size.st_size%8==0);
    const int64_t *file=mmap(NULL,(size_t)size.st_size,PROT_READ,MAP_PRIVATE,fd,0);
    assert(file!=MAP_FAILED && close(fd)==0);
    Planner p=decode((Input){file,file+size.st_size/8});
    size_t rounds=strtoull(argv[2],NULL,10);
    for(size_t i=0;i<=rounds;i++) {
        uint64_t then=now();
        make_maps(&p);
        uint64_t ns=now()-then;
        size_t count=0;
        for(size_t t=0;t<p.ntables;t++) {
            Table *m=&p.tables[t];
            for(int64_t n=0;n<m->wlen-m->first;n++) {
                if(m->map[n]!=m->reference[n]) {
                    fprintf(stderr,"table %zu row %" PRId64 " differs (%" PRId64 " vs %" PRId64 ")\n",
                            t,n,m->map[n],m->reference[n]);
                    abort();
                }
                count+=m->map[n]>=0;
            }
        }
        printf("%zu %" PRIu64 " %zu\n",i,ns,count);
    }
    for(size_t t=0;t<p.ntables;t++) {free(p.tables[t].map);free(p.tables[t].seen);}
    free(p.tables);
    return 0;
}
