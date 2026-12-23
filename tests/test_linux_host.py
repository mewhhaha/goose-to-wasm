#!/usr/bin/env python3
"""The Linux host in host/linux, linked by wtime-aot into standalone programs."""
import mmap
import os
from pathlib import Path
import platform
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOSE = Path(os.environ.get("GOOSE", ROOT / "build/bin/goosew"))
sys.path.insert(0, str(ROOT / "tests"))
from test_wtime_host import WTIME_AOT

HOST = ["--library", "--target", "wasm-direct", "--wasm-memory64", "--wasm-fixed-regions",
        "--wasm-max-pages", "32", "--wasm-outline", "-O2"]
EXPECTED = """true a=b false
-2
hello 2
0 8192
peer
true
4294967280 4294967280 7 7 9
-5
-22 -9
0
8 2
4
-90 0
0 0 -9
"""
NET_BEFORE = """24 1
12 20
true
0 0 -22
0 -92 0 0
-11 0 -11
0 true
16 {udp}
4 {web}
"""
NET_AFTER = """2
ping 16 2 127
4
64 4
0
-11
5
hey
0 -22 -9
"""


def links_hosts():
    if WTIME_AOT is None or sys.platform != "linux" or not GOOSE.exists():
        return False
    usage = subprocess.run([WTIME_AOT, "--help"], capture_output=True, text=True)
    return "--host" in usage.stdout + usage.stderr


@unittest.skipUnless(links_hosts(), "needs goosew and a wtime-aot with --host on Linux")
class LinuxHost(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="goose-linux-host-")
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)

    def run_checked(self, *command):
        result = subprocess.run([str(c) for c in command], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)

    def build(self, fixture, arch, backend, level):
        shutil.copy(ROOT / f"tests/fixtures/{fixture}.goose", self.tmp / "app.goose")
        shutil.copy(ROOT / "host/linux/linux.goose", self.tmp)
        self.run_checked(GOOSE, ROOT / f"host/linux/{arch}.goose", *HOST, "-o", self.tmp / "host.wasm")
        self.run_checked(GOOSE, self.tmp / "app.goose", "--target", "wasm-direct", "--wasm-memory64", level,
                         "-o", self.tmp / "app.wasm")
        self.run_checked(WTIME_AOT, self.tmp / "app.wasm", "--backend", backend, "--host", self.tmp / "host.wasm",
                         "-o", self.tmp / "app")

    def check(self, arch, backend, runner, level):
        self.build("linux_host", arch, backend, level)
        env = dict(os.environ, GOOSE_HOST_TEST="a=b")
        name = f"goose-linux-host-{os.getpid()}-{arch}{level}"
        shared = os.memfd_create("shared")
        self.addCleanup(os.close, shared)
        os.ftruncate(shared, 8192)
        with (mmap.mmap(shared, 8192) as memory, socket.socket(socket.AF_UNIX) as listener,
              tempfile.TemporaryFile() as other):
            memory[100:104] = b"peer"
            listener.bind("\0" + name)
            listener.listen(1)
            listener.settimeout(30)
            with subprocess.Popen([*runner, self.tmp / "app", name], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env) as child:
                try:
                    peer, _ = listener.accept()
                    with peer:
                        peer.settimeout(30)
                        # The second is a pipe end nobody writes to.
                        quiet, writer = os.pipe()
                        socket.send_fds(peer, [b"hello"], [shared, quiet])
                        data, fds, _, _ = socket.recv_fds(peer, 16, 4)
                        self.assertEqual((data, len(fds)), (b"done", 1))
                        self.assertEqual(os.pread(fds[0], 10, 0), b"from goose")
                        socket.send_fds(peer, [b"x"], [other.fileno(), other.fileno()])
                        out, err = child.communicate(timeout=30)
                        for fd in (*fds, quiet, writer):
                            os.close(fd)
                finally:
                    child.kill()
            self.assertEqual(out, EXPECTED, err)
            if arch == "x64":
                self.assertIn("assert", err)
            self.assertNotEqual(child.returncode, 0)
            self.assertEqual(struct.unpack_from("<I", memory, 104), (50000,))
            self.assertEqual(memory[8096:8100], b"last")

    def check_net(self, arch, backend, runner, level):
        self.build("linux_net", arch, backend, level)
        with (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp,
              subprocess.Popen([*runner, self.tmp / "app"], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True) as child):
            try:
                udp.settimeout(30)
                before = "".join(child.stdout.readline() for _ in range(9))
                ports = [int(line.split()[-1]) for line in before.splitlines()[7:]]
                self.assertEqual(before, NET_BEFORE.format(udp=ports[0], web=ports[1]))
                udp.connect(("127.0.0.1", ports[0]))
                udp.send(b"ping")
                self.assertEqual(udp.recv(16), b"pong")
                udp.send(b"x" * 100)
                udp.send(b"")
                with socket.create_connection(("127.0.0.1", ports[1]), timeout=30) as web:
                    self.assertEqual(web.recv(16), b"hello")
                    web.sendall(b"hey")
                    out, err = child.communicate(timeout=30)
            finally:
                child.kill()
        self.assertEqual((out, child.returncode), (NET_AFTER, 0), err)

    def test_x64(self):
        if platform.machine() != "x86_64":
            self.skipTest("needs an x64 machine")
        for level in ("-O0", "-O2"):
            with self.subTest(level):
                self.check("x64", "x64", [], level)
                self.check_net("x64", "x64", [], level)

    def test_arm64(self):
        runner = []
        if platform.machine() != "aarch64":
            runner = [shutil.which("qemu-aarch64")]
            if runner == [None]:
                self.skipTest("needs an arm64 machine or qemu-aarch64")
        self.check("arm64", "aarch64", runner, "-O2")
        self.check_net("arm64", "aarch64", runner, "-O2")


if __name__ == "__main__":
    unittest.main()
