import std;
import os;
import h264.encoder;
import scene;
fn main() {
    var e = h264::Encoder {};
    h264::start(e, h264::Settings { width: 960, height: 540, fps: 30, bitrate: 2500000, .. });
    var pixels: u8[>..] = [];
    var out: u8[>..] = [];
    var draw: i64 = 0; var encode: i64 = 0;
    for i in 300 {
        let a = clock_ns();
        draw_scene(pixels, 960, 540, i * 33);
        let b = clock_ns();
        out.clear();
        h264::encode(e, pixels, 960 * 4, i * 33333, out);
        draw += b - a; encode += clock_ns() - b;
    }
    print("draw ", draw / 300000, " us, encode ", encode / 300000, " us");
}
