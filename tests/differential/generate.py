"""Small typed Goose productions with explicit ownership and lexical lifetimes."""
from contextlib import contextmanager
import hashlib
from pathlib import Path
import random

FAMILIES = ('arrays', 'control', 'storage', 'serialization')
REVISION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


class Scope:
    """Only locals in the current function can supply a typed expression."""
    def __init__(self, rng):
        self.rng = rng
        self.types = {}
        self.owners = set()
        self.borrows = {}

    def bind(self, name, ty, owner=False):
        assert name not in self.types
        self.types[name] = ty
        if owner:
            self.owners.add(name)

    @contextmanager
    def borrow(self, name, source, ty):
        assert source in self.owners
        self.bind(name, ty)
        self.borrows[name] = source
        try:
            yield name
        finally:
            del self.types[name], self.borrows[name]

    def destination(self, name):
        assert name in self.owners and name not in self.borrows.values()
        return name

    def integer(self, depth=2):
        names = [name for name, ty in self.types.items() if ty == 'i64']
        if not depth or self.rng.randrange(3) == 0:
            return self.rng.choice(names + [str(self.rng.randint(1, 200))])
        op = self.rng.choice(['+', '-', '*'])
        return f'({self.integer(depth-1)} {op} {self.rng.randint(1, 9)})'


def arrays(rng, n):
    scope = Scope(rng)
    scope.bind('xs', 'i64[>..]', owner=True)
    arg = Scope(rng)
    arg.bind('v', 'i64')
    items = ', '.join(arg.integer() for _ in range(rng.randint(1, 5)))
    kind = rng.choice(['>..', '>..<', '>..'])
    with scope.borrow('head', 'xs', 'const i64[:]') as view:
        read = f'    {{ let {view} = xs[..]; print({view}[0]); }}'
    dest = scope.destination('xs')
    index = rng.choice(['0', 'xs.len - 1'])
    return f'''fn make(v:i64) -> i64[{kind}] {{ return [{items}]; }}
fn main() {{
    var xs:i64[>..] = [{n}, {rng.randint(-10, 10)}];
{read}
    for i in {rng.randint(1, 5)} {{
        {dest}.append(if i % 2 == 0 {{ make(xs[{index}] + i) }} else {{ make(xs.len) }});
    }}
    print(xs);
''', 'xs.len', ['append', 'conditional', 'slice', kind], [2935, 5384]


def control(rng, n):
    scope = Scope(rng)
    scope.bind('v', 'i64')
    scope.bind('captured', 'i64')
    a, b = scope.integer(), scope.integer()
    return f'''fn outer(seed:i64) -> i64,i64 {{
    var captured = seed + {rng.randint(1, 100)};
    fn nested(v:i64) -> i64 {{
        defer {{ print("inner ", captured); }}
        if v % {rng.randint(2, 5)} == 0 {{ return {a}, {b} from outer; }}
        captured += v;
        return {b};
    }}
    defer {{ print("outer ", captured); }}
    let k = nested(seed);
    return k, captured;
}}
fn main() {{
    let a,b = outer({n});
    print(a, " ", b);
''', 'a', ['multi-result', 'closure', 'defer', 'nonlocal'], [3487, 5358, 5391]


def storage(rng, n):
    width = rng.choice(['u16', 'u32', 'u64'])
    scope = Scope(rng)
    scope.bind('state', 'State', owner=True)
    with scope.borrow('link', 'state', 'Node&?') as ref:
        access = f'    let {ref}=state.slots[0].next;\n    if {ref} {{ print({ref}.key, " ", state.count); }}'
    return f'''struct Node {{ key:i64 }}
struct Slot {{ next:Node&<{width} in pool>? }}
reusable var pool:Node[>..] = [];
root struct State {{ slots:Slot[>..], count:i64 }}
fn store(s:State&, value:i64) {{
    let index = pool.alloc_index(Node {{ value }});
    s.slots.push(Slot {{ next: pool[index] }});
    s.count += {rng.randint(1, 99)};
}}
fn main() {{
    var state = State {{ .. }};
    let old = pool.alloc_index(Node {{ {rng.randint(0, 1000)} }});
    pool.free(old);
    store({scope.destination('state')}, {n});
{access}
''', 'state.count', ['root', 'pool', 'relative', width], [5307, 5315]


def serialization(rng, n):
    flag = rng.choice(['true', 'false'])
    corrupt, data = rng.choice([('boolean', '2,0,2'), ('truncated', '1,128'),
                                ('overlong', '3,128,0,1'), ('prefix', '4,0,1')])
    count = rng.randint(1, 9)
    return f'''struct Item {{ value:varint, live:bool }}
fn main() {{
    var xs:Item[>..] = [];
    for i in {count} {{ xs.push(Item {{ {n} + i * {rng.randint(1, 90)}, {flag} }}); }}
    var bytes = xs.to_bytes();
    let back,ok = from_bytes<Item[>..]>(bytes);
    bytes[1] = 0;
    var total=0;
    for it in back {{ if it.live {{ total += it.value; }} else {{ total -= it.value; }} }}
    let malformed:u8[{len(data.split(','))}] = [{data}];
    let bad,accepted = from_bytes<Item[>..]>(malformed);
    print(ok, " ", back.len, " ", total, " ", accepted, " ", bad.len);
''', 'total', ['varint', 'roundtrip', corrupt], [4976]


def generate(count, seed):
    seen = set()
    cases = []
    for i in range(count):
        family = FAMILIES[i % len(FAMILIES)]
        number = i // len(FAMILIES)
        rng = random.Random(f'{seed}:{family}:{number}')
        make = (arrays, control, storage, serialization)[i % len(FAMILIES)]
        for _ in range(100):
            body, scalar, tags, groups = make(rng, rng.randint(-100000, 100000))
            intent = 'run'
            if number % 10 in (1, 6):
                intent = 'type-error'
                if number % 10 == 1:
                    body += f'    let wrong:bool = {scalar}; print(wrong);\n'
                else:
                    body += f'    let wrong:i64 = {scalar}; wrong++; print(wrong);\n'
            elif number % 10 == 2:
                intent = 'trap'
                body += f'    let pair:i64[2] = [{scalar}, 1]; var index = 2; print(pair[index]);\n'
            source = body + '}\n'
            if source not in seen:
                break
        else:
            raise ValueError('Generator exhausted')
        seen.add(source)
        cases.append(dict(id=f'{family}/{number:06}', source=source, stdin='', family=family,
                          seed=seed, revision=REVISION, tags=tags, groups=groups, intent=intent))
    return cases
