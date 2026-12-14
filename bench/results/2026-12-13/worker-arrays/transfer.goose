// Pass a command-line argument for 16 MiB per worker, or none for 64 bytes.
extern fn arg_count() -> i64 = "gs_os_arg_count";
thread_fn sum(values: i64[>..], expected: i64, ticket: i64) {
    var total: i64 = 0;
    for value in values { total += value; }
    assert(total == expected);
    values[0] = -1;
    qput(total + ticket);
}

fn transfer(count: i64, runs: i64) {
    var values: i64[>..] = [];
    values.resize(count, 0);
    var expected: i64 = 0;
    for i in count {
        values[i] = i % 127;
        expected += values[i];
    }
    var answer: i64 = 0;
    for i in runs {
        let handle = thread_spawn(sum, values, expected, i);
        values[0] = -2;
        thread_wait(handle);
        assert(values[0] == -2);
        values[0] = 0;
        answer += qget<i64>();
    }
    assert(answer == expected * runs + runs * (runs - 1) / 2);
    print(answer);
}

fn main() {
    if arg_count() > 1 { transfer(2097152, 8); }
    else { transfer(8, 160); }
}
