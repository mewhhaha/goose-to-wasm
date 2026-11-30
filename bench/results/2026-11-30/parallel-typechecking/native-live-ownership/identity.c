/* Native semantic keys for currently resolved checker allocation events. */
#include <limits.h>
#include <stddef.h>

enum { KEY_WORDS = 128, MAX_BODY_KEYS = 8192 };
enum { STABLE_DECLARE, STABLE_INSTANCE, STABLE_OPERATOR };
typedef struct {
    uint16_t count;
    bool valid;
    int64_t word[KEY_WORDS];
} OwnerKey;
typedef struct {
    int64_t function;
    OwnerKey key;
} BodyKey;
typedef struct {
    const uint8_t *data;
    int64_t len, width;
} OwnerRows;
typedef struct {
    OwnerRows nodes, types, symbols, specializations, bindings, operations;
} OwnerView;

static OwnerRows owner_rows(GRef ref) {
    GArray a;
    memcpy(&a, g_address(ref), sizeof a);
    return (OwnerRows){a.data, a.len, a.region ? a.region->width : 0};
}
static const uint8_t *owner_row(OwnerRows r, int64_t i, int64_t width) {
    assert(r.width == width && i >= 0 && i < r.len);
    return r.data + (size_t)i * (size_t)width;
}
static int64_t cell64(const uint8_t *row, size_t at) {
    int64_t value;
    memcpy(&value, row + at, sizeof value);
    return value;
}
static int32_t cell32(const uint8_t *row, size_t at) {
    int32_t value;
    memcpy(&value, row + at, sizeof value);
    return value;
}
static void key_add(OwnerKey *key, int64_t word) {
    if (key->count == KEY_WORDS) {
        key->valid = false;
        return;
    }
    key->word[key->count++] = word;
}
static void type_identity(OwnerKey *key, const OwnerView *view, const int64_t *prefix, int64_t id,
                          int depth, bool operation) {
    if (!key->valid)
        return;
    if (id < 0 && !operation) {
        key_add(key, -1);
        return;
    }
    if (id < 0 || depth >= (operation ? 15 : 16)) {
        key->valid = false;
        return;
    }
    const uint8_t *t = owner_row(view->types, id, 173);
    int64_t kind = cell64(t, 0), pool = cell64(t, 104), index = cell64(t, 112);
    if (pool >= (operation                             ? 0
                 : prefix[O_TYPES] < prefix[O_SYMBOLS] ? prefix[O_TYPES]
                                                       : prefix[O_SYMBOLS]) ||
        index >= prefix[O_TYPES]) {
        key->valid = false;
        return;
    }
    key_add(key, kind);
    key_add(key, cell64(t, 40)); /* flags */
    key_add(key, cell64(t, 80)); /* storage */
    key_add(key, cell64(t, 88)); /* length storage */
    key_add(key, pool);
    key_add(key, index);
    if (kind == 3 || kind == 4) {
        key_add(key, cell64(t, 16));
    } else if (kind == 8 || kind == 9 || kind == 11) {
        int64_t decl = cell64(t, 24);
        if (decl < 0 || decl >= prefix[O_NODES])
            key->valid = false;
        else
            key_add(key, decl);
    } else if (kind == 5 || kind == 6 || kind == 7) {
        key_add(key, cell64(t, 16));
        key_add(key, cell64(t, 72));
        type_identity(key, view, prefix, cell64(t, 8), depth + 1, operation);
    } else if (!operation && (kind == 10 || kind == 13)) {
        int64_t decl = kind == 10 ? cell64(t, 24) : -1;
        if (decl >= prefix[O_NODES]) {
            key->valid = false;
            return;
        }
        key_add(key, decl);
        type_identity(key, view, prefix, cell64(t, 8), depth + 1, false);
        int64_t formal = cell64(t, 32);
        while (formal >= 0 && key->valid) {
            const uint8_t *slot = owner_row(view->nodes, formal, 64);
            type_identity(key, view, prefix, cell32(slot, 48), depth + 1, false);
            formal = cell32(slot, 32);
        }
        key_add(key, INT64_MIN);
    } else if (kind != 1 && kind != 2)
        key->valid = false;
}

static void set_body_key(BodyKey *entry, int64_t function, OwnerKey *key, size_t *size) {
    if (!key->valid)
        return;
    if (*size >= MAX_BODY_KEYS)
        abort();
    entry[*size] = (BodyKey){function, *key};
    ++*size;
}
static int body_compare(const void *x, const void *y) {
    int64_t a = ((const BodyKey *)x)->function, b = ((const BodyKey *)y)->function;
    return a < b ? -1 : a > b;
}
static size_t owner_keys(const OwnerView *v, const int64_t *base, BodyKey *result) {
    size_t used = 0;
    for (int64_t i = base[O_SPECS]; i < v->specializations.len; i++) {
        const uint8_t *r = owner_row(v->specializations, i, 56);
        int64_t orig = cell64(r, 0), sym = cell64(r, 8), first = cell64(r, 16),
                count = cell64(r, 24);
        if (orig < 0 || orig >= base[O_NODES])
            continue;
        int64_t function = cell64(owner_row(v->symbols, sym, 112), 16);
        OwnerKey key = {.valid = true};
        key_add(&key, STABLE_INSTANCE);
        key_add(&key, orig);
        for (int64_t b = 0; b < count && key.valid; b++) {
            const uint8_t *f = owner_row(v->bindings, first + b, 25);
            int64_t param = cell64(f, 0);
            if (param < 0 || param >= base[O_NODES]) {
                key.valid = false;
                break;
            }
            key_add(&key, param);
            type_identity(&key, v, base, cell64(f, 8), 0, false);
            key_add(&key, f[24] != 0);
        }
        key_add(&key, INT64_MIN);
        set_body_key(result, function, &key, &used);
    }
    size_t from = used;
    for (int64_t i = base[O_OPERATIONS]; i < v->operations.len; i++) {
        int64_t function = cell64(owner_row(v->operations, i, 8), 0);
        const uint8_t *n = owner_row(v->nodes, function, 64);
        OwnerKey key = {.valid = true};
        key_add(&key, STABLE_OPERATOR);
        key_add(&key, cell32(n, 60));
        int64_t formal = cell32(n, 24);
        if (formal < 0)
            continue;
        while (formal >= 0 && key.valid) {
            const uint8_t *param = owner_row(v->nodes, formal, 64);
            type_identity(&key, v, base, cell32(param, 48), 0, true);
            formal = cell32(param, 32);
        }
        key_add(&key, INT64_MIN);
        set_body_key(result, function, &key, &used);
    }
    /* Stable order within a function keeps the specialization descriptor
       ahead of an operation descriptor, as in the reference planner. */
    for (size_t i = from; i < used; i++) {
        for (size_t q = 0; q < from; q++)
            if (result[q].function == result[i].function) {
                result[i].function = INT64_MAX;
                break;
            }
    }
    qsort(result, used, sizeof(BodyKey), body_compare);
    return used;
}
static const OwnerKey *find_owner_key(const BodyKey *keys, size_t count, int64_t function) {
    size_t first = 0, end = count;
    while (first < end) {
        size_t mid = first + (end - first) / 2;
        if (keys[mid].function < function)
            first = mid + 1;
        else
            end = mid;
    }
    return first < count && keys[first].function == function ? &keys[first].key : NULL;
}
