# Returning a local beside another result

[Goose v2026.6 §7.3](https://github.com/aardappel/goose/blob/052dc6ff8d749decc0346ee1bb73dc2772385115/docs/goose_spec.md?plain=1#L2901-L2914)
requires a copy when another return can read or write the local. For example,
in [return-copy.goose](../tests/fixtures/spec/return-copy.goose), the local
starts as `ab`. Returning `xy` and then changing the local must leave `xy`
intact. The change reads the byte for `a` (97) before writing `Z`.

The Linux x86-64 upstream v2026.6 release produced the middle column at
both `-O0` and `-O2`. The right column follows from the initializers of the
locations read by the later operands. Only affected lines are shown.

| Fixture and input | Plain upstream | Required by §7.3 |
|---|---|---|
| [return-copy](../tests/fixtures/spec/return-copy.goose) | `Zy 120 ab 0` | `xy 97 ab 0` |
| [array_image_construction](../tests/fixtures/array_image_construction.goose) 0 | `2 2 7 7` | `2 2 7 1` |
| [enum_image_views](../tests/fixtures/enum_image_views.goose) | `68 51 1` | `17 1 34` |
| [packed_record_arrays](../tests/fixtures/packed_record_arrays.goose) 0 | `515 1286 3138462378 13124` | `0 0 0 0` |
| [packed_record_overlap](../tests/fixtures/packed_record_overlap.goose) 0 | `33752069 33752069 65536` | `0 0 0` |
| Same, −1 | `4294967295 4294967295 65536` | `0 0 0` |
| [packed_variant_overlap](../tests/fixtures/packed_variant_overlap.goose) 0 | `283686952306183 1 283686952306183`<br>`8 1543 33752069 1`<br>`50595078` | `0 72623859790382856 0`<br>`0 0 0 0`<br>`0` |
| Same, −1 | `72057594037927935 1 72057594037927935`<br>`255 65535 4294967295 255`<br>`-1` | Same as input 0 |

In the last example the reverse path retains `0x0102030405060708`.
The original [harvest case](../tests/fixtures/contracts/upstream-differential/harvest/packed_layout_boundaries/5e21f78e5a.goose)
read 0 upstream but 16909060 on Wasm32 at `098db1ec`. A four-byte pointer
changed the overlap. Its expected output stays 0 on every target.

To reproduce the reference run, replace the `extern fn bench_input() -> i64;`
declaration wherever present with `fn bench_input() -> i64 { return 0; }`
or the indicated negative input. Run `goose run FILE -O0` and repeat with
`-O2`. The release archive SHA-256 was
`76a4b32b72f8af6e2dbe117a7bcb39318a95781c1f0292e27bc946a83702640b`.
The original 24 Wasm rows are preserved in the
[previous manifest](https://github.com/mewhhaha/goose-to-wasm/blob/098db1ec/tests/conformance/cases.json).
