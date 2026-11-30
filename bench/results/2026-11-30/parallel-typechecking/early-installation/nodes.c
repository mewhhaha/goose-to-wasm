/* Merge worker nodes using ordered ID maps. Run the output check after timing. */
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { NODE, TOKEN, TYPE, SYMBOL, SCOPE, DOMAINS };
enum {
    FIELD = 6, VARIANT = 8, NAME = 17, UNARY = 18, BINARY = 19,
    MEMBER = 21, RECORD = 26, LOOP = 30, ARM = 32, TYPE_NAME = 38,
    FUNCTION_VALUE = 43, BINDING = 48, SELF = 57,
};
enum { ENUM_TYPE = 9 };
enum { CHECKED = 256 };

typedef struct {
    int64_t integer, flags;
    int32_t kind, token, first, last, next, left, right, third, type, symbol, scope, aux;
} NodeRow;
_Static_assert(sizeof(NodeRow)==64,"native Node width");

typedef struct {
    const unsigned char *next, *end;
} Packet;
typedef struct {
    uint64_t first,count;
    const int64_t *slots;
} Map;
typedef struct {
    uint64_t prefix,worker_len,before_len,dirty_len,output_len;
    Map maps[DOMAINS];
    const uint8_t *type_kind;
    const uint32_t *dirty;
    const NodeRow *fork,*worker,*before;
} Join;

static const unsigned char *take(Packet *p,size_t len) {
    assert(len <= (size_t)(p->end-p->next));
    const unsigned char *out=p->next;
    p->next += len;
    return out;
}
static uint64_t u64(Packet *p) {
    uint64_t n;
    memcpy(&n,take(p,sizeof n),sizeof n);
    return n;
}
static const void *map_file(const char *path,size_t *size) {
    int fd=open(path,O_RDONLY|O_CLOEXEC);
    struct stat s;
    assert(fd>=0 && fstat(fd,&s)==0 && s.st_size>0);
    *size=(size_t)s.st_size;
    const void *ptr=mmap(NULL,*size,PROT_READ,MAP_PRIVATE,fd,0);
    assert(close(fd)==0 && ptr!=MAP_FAILED);
    return ptr;
}
static Join decode(Packet p) {
    assert(u64(&p)==UINT64_C(0x676f6f73656e6f64));
    Join j={0};
    j.prefix=u64(&p);j.worker_len=u64(&p);j.before_len=u64(&p);j.dirty_len=u64(&p);
    for(size_t i=0;i<DOMAINS;i++) {
        Map *m=&j.maps[i];
        m->first=u64(&p);m->count=u64(&p);
        m->slots=(const int64_t *)take(&p,sizeof(int64_t)*m->count);
    }
    assert(j.maps[NODE].count==j.worker_len && j.maps[NODE].first==j.prefix);
    j.type_kind=take(&p,j.maps[TYPE].count);
    take(&p,(-(uintptr_t)p.next)&7);
    j.dirty=(const uint32_t *)take(&p,j.dirty_len*sizeof(uint32_t));
    take(&p,(-(uintptr_t)p.next)&7);
    j.fork=(const NodeRow *)take(&p,j.prefix*sizeof(NodeRow));
    j.worker=(const NodeRow *)take(&p,j.worker_len*sizeof(NodeRow));
    j.before=(const NodeRow *)take(&p,j.before_len*sizeof(NodeRow));
    assert(p.next==p.end);
    j.output_len=j.before_len;
    for (size_t i=j.prefix;i<j.worker_len;i++) {
        size_t at=(size_t)j.maps[NODE].slots[i];
        if(at>=j.before_len) assert(at==j.output_len++);
    }
    return j;
}
static int64_t move_id(const Join *j,int domain,int64_t n) {
    const Map *m=&j->maps[domain];
    uint64_t idx=(uint64_t)n;
    return idx>=m->first && idx<m->count ? m->slots[idx] : n;
}
static bool symbol_is_node(const Join *j,const NodeRow *n) {
    if(n->symbol<0 || (uint64_t)n->symbol>=j->worker_len) return false;
    const NodeRow *to=&j->worker[n->symbol];
    if(to->kind==FIELD)
        return n->kind==MEMBER || n->kind==SELF || (n->kind==BINDING && n->scope<0);
    if(to->kind!=VARIANT) return false;
    if(n->kind==RECORD) return true;
    return n->kind==NAME && (n->flags&CHECKED) && n->integer==to->integer &&
           n->type>=0 && (uint64_t)n->type<j->maps[TYPE].count && j->type_kind[n->type]==ENUM_TYPE;
}
static NodeRow relocate(const Join *j,NodeRow n) {
    bool direct=symbol_is_node(j,&n);
    n.first=(int32_t)move_id(j,NODE,n.first);
    n.last=(int32_t)move_id(j,NODE,n.last);
    n.next=(int32_t)move_id(j,NODE,n.next);
    n.left=(int32_t)move_id(j,NODE,n.left);
    n.right=(int32_t)move_id(j,NODE,n.right);
    n.third=(int32_t)move_id(j,NODE,n.third);
    n.token=(int32_t)move_id(j,TOKEN,n.token);
    n.type=(int32_t)move_id(j,TYPE,n.type);
    n.scope=(int32_t)move_id(j,SCOPE,n.scope);
    n.symbol=(int32_t)move_id(j,NODE,n.symbol);
    if(!direct) n.symbol=(int32_t)move_id(j,SYMBOL,n.symbol);
    if((n.kind==NAME || n.kind==TYPE_NAME) && n.aux>=0)
        n.integer=move_id(j,TOKEN,n.integer);
    if(n.kind==UNARY || n.kind==BINARY || n.kind==LOOP || n.kind==ARM || n.kind==FUNCTION_VALUE)
        n.aux=(int32_t)move_id(j,TYPE,n.aux);
    n.aux=(int32_t)move_id(j,NODE,n.aux);
    return n;
}
static void apply_node(const Join *j,NodeRow *dst,size_t i) {
    const NodeRow *before=&j->fork[i],*worker=&j->worker[i];
    NodeRow *out=&dst[i];
    NodeRow moved=relocate(j,*worker);
#define FIELD_WRITE(name) \
    do { \
        if (before->name!=worker->name) { \
            if (out->name!=before->name && out->name!=moved.name) { \
                fprintf(stderr,"conflicting row %zu field %s\n",i,#name);abort(); \
            } \
            out->name=moved.name; \
        } \
    } while(0)
    FIELD_WRITE(integer); FIELD_WRITE(flags); FIELD_WRITE(kind);
    FIELD_WRITE(token); FIELD_WRITE(first); FIELD_WRITE(last);
    FIELD_WRITE(next); FIELD_WRITE(left); FIELD_WRITE(right); FIELD_WRITE(third);
    FIELD_WRITE(type); FIELD_WRITE(symbol); FIELD_WRITE(scope); FIELD_WRITE(aux);
#undef FIELD_WRITE
}
enum {
    F_INTEGER=0, F_FLAGS, F_KIND, F_TOKEN, F_FIRST, F_LAST, F_NEXT, F_LEFT,
    F_RIGHT, F_THIRD, F_TYPE, F_SYMBOL, F_SCOPE, F_AUX, FIELD_COUNT,
    CLASS_NODE_SYMBOL=1U<<14, CLASS_QUALIFIER=1U<<15
};
typedef struct {
    size_t width,at;
    int domain;
} Field;
#define FIELD(n,d) {sizeof(((NodeRow *)0)->n),offsetof(NodeRow,n),(d)}
static const Field fields[] = {
    FIELD(integer,-1), FIELD(flags,-1), FIELD(kind,-1), FIELD(token,TOKEN),
    FIELD(first,NODE), FIELD(last,NODE), FIELD(next,NODE), FIELD(left,NODE),
    FIELD(right,NODE), FIELD(third,NODE), FIELD(type,TYPE), FIELD(symbol,SYMBOL),
    FIELD(scope,SCOPE), FIELD(aux,NODE)
};
#undef FIELD
_Static_assert(sizeof fields/sizeof fields[0]==FIELD_COUNT,"Node schema");
static uint32_t dirty_id(const Join *j,size_t idx) {
    uint32_t pos;
    memcpy(&pos,(const unsigned char *)j->dirty+idx*sizeof pos,sizeof pos);
    assert(pos<j->prefix);
    return pos;
}

static size_t pack_nodes(const Join *j,unsigned char *out) {
    unsigned char *start=out;
    for(size_t i=0;i<j->dirty_len;i++) {
        uint32_t pos=dirty_id(j,i);
        const NodeRow *worker=&j->worker[pos], *old=&j->fork[pos];
        memcpy(out,&pos,sizeof pos);
        out+=sizeof pos;
        uint16_t mask=0;
        if(symbol_is_node(j,worker)) mask|=CLASS_NODE_SYMBOL;
        if((worker->kind==NAME||worker->kind==TYPE_NAME)&&worker->aux>=0) mask|=CLASS_QUALIFIER;
        unsigned char *mask_at=out;
        out+=sizeof mask;
        for(size_t f=0;f<FIELD_COUNT;f++) {
            const Field *d=&fields[f];
            const unsigned char *w=(const unsigned char *)worker+d->at;
            const unsigned char *base=(const unsigned char *)old+d->at;
            if(!memcmp(w,base,d->width)) continue;
            mask|=(uint16_t)(1U<<f);
            memcpy(out,base,d->width);
            memcpy(out+d->width,w,d->width);
            out+=2*d->width;
        }
        assert(mask&((1U<<FIELD_COUNT)-1));
        if(mask&(1U<<F_AUX)) {
            int kind=worker->kind;
            *out++=(unsigned char)(kind==UNARY||kind==BINARY||kind==LOOP||kind==ARM||kind==FUNCTION_VALUE);
        }
        memcpy(mask_at,&mask,sizeof mask);
    }
    return (size_t)(out-start);
}

static void apply_packed(const Join *j,NodeRow *dst,Packet stream) {
    for(size_t row=0;row<j->dirty_len;row++) {
        uint32_t pos;
        uint16_t mask;
        memcpy(&pos,take(&stream,sizeof pos),sizeof pos);
        memcpy(&mask,take(&stream,sizeof mask),sizeof mask);
        assert(pos<j->prefix && (mask&((1U<<FIELD_COUNT)-1)));
        unsigned char *row_out=(unsigned char *)&dst[pos];
        for(size_t f=0;f<FIELD_COUNT;f++) {
            if(!(mask&(1U<<f))) continue;
            const Field *d=&fields[f];
            const unsigned char *old=take(&stream,d->width);
            const unsigned char *raw=take(&stream,d->width);
            unsigned char changed[8];
            if(f==F_INTEGER&&(mask&CLASS_QUALIFIER)) {
                int64_t v;
                memcpy(&v,raw,sizeof v);
                v=move_id(j,TOKEN,v);
                memcpy(changed,&v,sizeof v);
            } else if(d->domain>=0) {
                int32_t v;
                memcpy(&v,raw,sizeof v);
                if(f==F_SYMBOL) {
                    v=(int32_t)move_id(j,NODE,v);
                    if(!(mask&CLASS_NODE_SYMBOL)) v=(int32_t)move_id(j,SYMBOL,v);
                } else {
                    if(f==F_AUX&&*take(&stream,1)!=0) v=(int32_t)move_id(j,TYPE,v);
                    v=(int32_t)move_id(j,d->domain,v);
                }
                memcpy(changed,&v,sizeof v);
            } else {
                memcpy(changed,raw,d->width);
            }
            unsigned char *to=row_out+d->at;
            if(memcmp(to,old,d->width)&&memcmp(to,changed,d->width)) {
                fprintf(stderr,"conflicting packed row %" PRIu32 " field %zu\n",pos,f);
                abort();
            }
            memcpy(to,changed,d->width);
        }
    }
    assert(stream.next==stream.end);
}

enum { SCAN, DIRTY, PACKED, MODES };
static void publish(const Join *j,NodeRow *dst,int mode,Packet packet) {
    if(mode==SCAN) {
        for(size_t i=0;i<j->prefix;i++)
            if(memcmp(&j->fork[i],&j->worker[i],sizeof(NodeRow)))
                apply_node(j,dst,i);
    } else if(mode==DIRTY) {
        for(size_t i=0;i<j->dirty_len;i++)
            apply_node(j,dst,dirty_id(j,i));
    } else {
        apply_packed(j,dst,packet);
    }
    for(size_t i=j->prefix;i<j->worker_len;i++) {
        uint64_t at=(uint64_t)j->maps[NODE].slots[i];
        if(at>=j->before_len) dst[at]=relocate(j,j->worker[i]);
    }
}
static uint64_t clock_ns(void) {
    struct timespec t;
    assert(clock_gettime(CLOCK_MONOTONIC_RAW,&t)==0);
    return (uint64_t)t.tv_sec*1000000000+(uint64_t)t.tv_nsec;
}
int main(int argc,char **argv) {
    assert(argc==4);
    size_t size,verified;
    const unsigned char *data=map_file(argv[1],&size);
    const unsigned char *reference=map_file(argv[2],&verified);
    Join j=decode((Packet){data,data+size});
    assert(verified == j.output_len*sizeof(NodeRow));
    NodeRow *output=malloc(verified);
    assert(output);
    size_t rounds=strtoull(argv[3],NULL,10);
    unsigned char *packed=malloc(j.dirty_len*(2*sizeof(NodeRow)+7));
    assert(packed);
    for(size_t i=0;i<=rounds;i++) {
        uint64_t packed_at=clock_ns();
        size_t packed_bytes=pack_nodes(&j,packed);
        printf("%zu pack %" PRIu64 " %zu\n",i,clock_ns()-packed_at,packed_bytes);
        const char *labels[]={"scan","dirty","packed"};
        for(size_t arm=0;arm<MODES;arm++) {
            int mode=(int)((i+arm)%MODES);
            memcpy(output,j.before,j.before_len*sizeof(NodeRow));
            uint64_t start=clock_ns();
            publish(&j,output,mode,(Packet){packed,packed+packed_bytes});
            uint64_t measured=clock_ns()-start;
            for(size_t k=0;k<j.output_len;k++)
                if(memcmp(&output[k],reference+k*sizeof(NodeRow),sizeof(NodeRow))) {
                    fprintf(stderr,"node %zu differs after %s\n",k,labels[mode]);
                    abort();
                }
            printf("%zu %s %" PRIu64 " %" PRIu64 "\n",i,labels[mode],measured,j.output_len);
        }
    }
    free(packed);
    free(output);
    return 0;
}
