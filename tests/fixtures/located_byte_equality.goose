import std;

// std's own comparison of two byte slices is a library function, so its
// synthesized equality takes the caller's line after the two operands.
fn main() {
    let words: const u8[:][3] = ["alpha", "beta", "alphabetical"];
    print(words[..].contains("beta"), words[..].contains("bet"), words[..].contains("alphabetical"));
}
