"""Bounded interactions and paired transformations with explicit safety conditions."""
import hashlib
from pathlib import Path
import random

REVISION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

# Each pair is constructed from a restricted expression, never by rewriting
# arbitrary user code. The generator supplies the facts about its operands.
REQUIRES = {
    'rename': {'fresh-name'},
    'reorder': {'pure', 'independent'},
    'extract': {'pure', 'single-evaluation', 'fixed-width'},
    'closure': {'immutable-capture', 'single-evaluation'},
    'append': {'distinct-owners', 'pure'},
    'roundtrip': {'serializable', 'no-references', 'no-mutation'},
}


def equivalent(kind, facts, original, transformed):
    if not REQUIRES[kind].issubset(facts):
        raise ValueError(f'Unsafe {kind} transformation')
    return (original, transformed)


def expanded(seed):
    rng = random.Random(seed)
    n = rng.randint(2, 200)
    k = rng.randint(2, 7)
    cases = []
    def add(name, source, tags, **extra):
        cases.append(dict(id=f'{name}/{seed}', family=name.split('/')[0], source=source+'\n',
                          tags=tags, seed=seed, revision=REVISION, stdin='', intent='run', **extra))

    add('generics', f'''fn id<T>(v:T) -> T {{ v }}
fn choose(x:i64) -> i64 {{ x+1 }}
fn choose(x:f64) -> f64 {{ x+0.5 }}
fn main() {{ let n:u8={n}; let k:i64=id(n); print(choose(k)," ",choose({k}.5)); }}''',
        ['generic', 'overload', 'widen'])
    add('enums', f'''struct Pair {{ cells:i64[2] }}
enum Entry {{ Empty, Some {{ pair:Pair }} }}
fn main() {{
    let e:Entry=Entry.Some {{ Pair {{ [{n},{k}] }} }};
    print(match e {{ Some s => s.pair.cells[1], Empty => 0 }});
}}''', ['enum', 'aggregate', 'match'])
    add('borrow', f'''fn bump(p:i64&) {{ p += {k}; }}
fn main() {{ var xs:i64[2]=[{n},0]; bump(xs[0]); print(xs); }}''',
        ['borrow', 'mutation', 'array'])
    add('loops', f'''fn main() {{
    let xs:i64[3] = [-2147483648, {n}, 2147483647];
    var sum=0;
    for i in xs.len {{ sum += xs[xs.len-1-i] * {k}; }}
    print(sum);
}}''', ['loop', 'bounds', 'signed-boundary'])
    add('package', f'''import helper from "./lib";
fn main() {{ print(twice({n})); }}''', ['package', 'import'],
        files={'lib/helper.goose': 'fn twice(v:i64) -> i64 { v+v }\n'})
    add('threads', f'''thread_fn work(n:i64) {{ qput(n+{k}); }}
fn main() {{
    let worker=thread_spawn(work,{n});
    let result=qget<i64>();
    thread_wait(worker);
    print(result);
}}''', ['thread', 'queue', 'join'])
    # An exactly representable square and the same C math binding as the
    # historical array_image_modes fixture keep host behavior deterministic.
    add('foreign', f'''extern fn root(x:f64)->f64="sqrt";
fn main() {{ print(root({n*n}.0)); }}''', ['extern', 'math'])

    def pair(name, facts, original, transformed):
        a,b = equivalent(name, facts, original, transformed)
        add(name+'/a', a, [name, 'equivalence'])
        add(name+'/b', b, [name, 'equivalence'], equivalent_to=cases[-1]['id'])

    pair('rename', {'fresh-name'},
         f'fn main() {{ let x={n}; print(x+{k}); }}',
         f'fn main() {{ let y={n}; print(y+{k}); }}')
    pair('reorder', {'pure', 'independent'},
         f'fn main() {{ let x={n}; let y={k}; print(x-y); }}',
         f'fn main() {{ let y={k}; let x={n}; print(x-y); }}')
    pair('extract', {'pure', 'single-evaluation', 'fixed-width'},
         f'fn main() {{ let x:i64={n}; print(x*{k}); }}',
         f'fn scale(x:i64)->i64 {{ x*{k} }} fn main() {{ print(scale({n})); }}')
    pair('closure', {'immutable-capture', 'single-evaluation'},
         f'fn add(a:i64,b:i64)->i64 {{ a+b }} fn main() {{ print(add({k},{n})); }}',
         f'fn main() {{ let a={k}; fn add(b:i64)->i64 {{ a+b }} print(add({n})); }}')
    header = f'fn make()->i64[>..] {{ return [{n},{k}]; }} fn main() {{ var xs:i64[>..]=[1]; '
    pair('append', {'distinct-owners', 'pure'},
         header+'xs.append(make()); print(xs); }',
         header+'let tmp=make(); xs.append(tmp); print(xs); }')
    header = f'fn main() {{ var xs:i64[>..]=[{n},{k}]; '
    pair('roundtrip', {'serializable', 'no-references', 'no-mutation'},
         header+'print(xs); }',
         header+'let ys,ok=from_bytes<i64[>..]>(xs.to_bytes()); assert(ok); print(ys); }')
    controls = Path(__file__).resolve().parents[1] / 'fixtures/spec/equivalence-controls.goose'
    add('controls', controls.read_text(), ['counterexample', 'mutation', 'alias'],
        expected_stdout='5 6\n-1 1\n3 2\n5 7\n1 2\n42 1\n')
    return cases
