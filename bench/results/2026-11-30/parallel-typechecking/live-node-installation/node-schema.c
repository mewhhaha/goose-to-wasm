/* Metadata carried by the compact node packet. */
typedef struct {
    int64_t integer, flags;
    int32_t kind, token, first, last, next, left, right, third, type, symbol, scope, aux;
} LiveNode;
_Static_assert(sizeof(LiveNode) == 64, "node layout");

enum {
    LF_INTEGER,
    LF_FLAGS,
    LF_KIND,
    LF_TOKEN,
    LF_FIRST,
    LF_LAST,
    LF_NEXT,
    LF_LEFT,
    LF_RIGHT,
    LF_THIRD,
    LF_TYPE,
    LF_SYMBOL,
    LF_SCOPE,
    LF_AUX,
    LF_COUNT,
    LF_NODE_SYMBOL = 1U << 14,
    LF_QUALIFIER = 1U << 15,
};
enum {
    TAG_NODE_SYMBOL = 1,
    TAG_QUALIFIER = 2,
    TAG_TYPE_AUX = 4,
    NK_FIELD = 6,
    NK_VARIANT = 8,
    NK_NAME = 17,
    NK_UNARY = 18,
    NK_BINARY = 19,
    NK_MEMBER = 21,
    NK_RECORD = 26,
    NK_LOOP = 30,
    NK_ARM = 32,
    NK_TYPE_NAME = 38,
    NK_FUNCTION_VALUE = 43,
    NK_BINDING = 48,
    NK_SELF = 57,
};
static OwnerRows publish_nodes, publish_types;
static bool pack_live_nodes;

static uint8_t live_node_tags(const LiveNode *n) {
    uint8_t tag = 0;
    if ((n->kind == NK_NAME || n->kind == NK_TYPE_NAME) && n->aux >= 0)
        tag |= TAG_QUALIFIER;
    if (n->kind == NK_UNARY || n->kind == NK_BINARY || n->kind == NK_LOOP || n->kind == NK_ARM ||
        n->kind == NK_FUNCTION_VALUE)
        tag |= TAG_TYPE_AUX;
    if (n->symbol < 0 || n->symbol >= publish_nodes.len)
        return tag;
    if (n->kind != NK_MEMBER && n->kind != NK_SELF && n->kind != NK_BINDING &&
        n->kind != NK_RECORD && n->kind != NK_NAME)
        return tag;
    const uint8_t *target = owner_row(publish_nodes, n->symbol, sizeof *n);
    int32_t kind = cell32(target, offsetof(LiveNode, kind));
    if (kind == NK_FIELD &&
        (n->kind == NK_MEMBER || n->kind == NK_SELF || (n->kind == NK_BINDING && n->scope < 0)))
        return tag | TAG_NODE_SYMBOL;
    if (kind == NK_VARIANT &&
        (n->kind == NK_RECORD ||
         (n->kind == NK_NAME && (n->flags & 256) && n->integer == cell64(target, 0) &&
          n->type >= 0 && n->type < publish_types.len &&
          cell64(owner_row(publish_types, n->type, 173), 0) == 9)))
        return tag | TAG_NODE_SYMBOL;
    return tag;
}
