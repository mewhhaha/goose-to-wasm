#!/usr/bin/env python3
"""One program, linked with the host for each platform, behaves the same.

macOS programs are linked on Linux and run on a Mac. `--build DIR` links them
all, and GOOSE_HOST_PROGRAMS=DIR runs the one for this machine."""
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GOOSE = Path(os.environ.get("GOOSE", ROOT / "build/bin/goosew"))
sys.path.insert(0, str(ROOT / "tests"))
from test_linux_host import HOST
from test_wtime_host import WTIME_AOT

HOSTS = {"x64": "linux/x64", "aarch64": "linux/arm64", "aarch64-macos": "macos/arm64"}
BEFORE = """true a=b false
-2 -36
hello 4
0 8192
peer
4294967280 4294967280 7 7 9
-5
-22 -9
0 2
4
-90 0
0
-32
-32 -32
0 0 -11
4 1 4
0 0 -9
true true
28 10 0
0 0 0 0 -22
0 0 -92 0 0
-11 0 -11
0 true
16 {udp}
4 {web}
"""
AFTER = """2
ping 16 2 0 127
4
64 4
0
-11
5
hey
0 -9 -88
0
"""


def build(directory, backends):
    def run(*command):
        subprocess.run([str(c) for c in command], check=True, timeout=120)
    shutil.copy(ROOT / "tests/fixtures/portable_host.goose", directory / "app.goose")
    shutil.copy(ROOT / "host/linux/linux.goose", directory)
    run(GOOSE, directory / "app.goose", "--target", "wasm-direct", "--wasm-memory64", "-O2", "-o", directory / "app.wasm")
    for backend in backends:
        host = directory / f"{backend}.wasm"
        run(GOOSE, ROOT / f"host/{HOSTS[backend]}.goose", *HOST, "-o", host)
        # The default is the CPU of this machine, and the program may run on an older one.
        cpu = ["--target-cpu", "x86-64-v3"] if backend == "x64" else []
        run(WTIME_AOT, directory / "app.wasm", "--backend", backend, *cpu, "--host", host, "-o", directory / backend)


class PortableHost(unittest.TestCase):
    def accept(self, listener, child):
        """Waits for the program to connect, and says why if it ends first."""
        listener.settimeout(0.5)
        for _ in range(60):
            try:
                return listener.accept()[0]
            except TimeoutError:
                if child.poll() is not None:
                    out, err = child.communicate()
                    self.fail(f"the program ended with {child.returncode} before it connected\n{out}{err}")
        self.fail("the program did not connect within 30 seconds")

    def check(self, command):
        with (tempfile.TemporaryDirectory(prefix="goose-host-") as directory,
              tempfile.TemporaryFile() as shared, tempfile.TemporaryFile() as other,
              socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp):
            shared.write(bytes(100) + b"peer" + bytes(8088))
            shared.flush()
            path = directory + "/s"
            listener.bind(path)
            listener.listen(1)
            udp.settimeout(30)
            env = dict(os.environ, GOOSE_HOST_TEST="a=b")
            with subprocess.Popen([*command, path], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True, env=env) as child:
                try:
                    with self.accept(listener, child) as peer:
                        peer.settimeout(30)
                        # The second is a pipe end nobody writes to.
                        quiet, writer = os.pipe()
                        later, far = socket.socketpair()
                        closed, gone = socket.socketpair()
                        gone.close()
                        socket.send_fds(peer, [b"hello"], [shared.fileno(), quiet, later.fileno(), closed.fileno()])
                        data, fds, _, _ = socket.recv_fds(peer, 16, 4)
                        self.assertEqual((data, len(fds)), (b"done", 1))
                        self.assertEqual(os.pread(fds[0], 10, 0), b"from goose")
                        for end in (later, far, closed):
                            end.close()
                        socket.send_fds(peer, [b"x"], [other.fileno(), other.fileno()])
                    before = "".join(child.stdout.readline() for _ in BEFORE.splitlines())
                    ports = [line.split()[-1] for line in before.splitlines()[-2:]]
                    self.assertEqual(before, BEFORE.format(udp=ports[0], web=ports[1]))
                    udp.connect(("127.0.0.1", int(ports[0])))
                    udp.send(b"ping")
                    self.assertEqual(udp.recv(16), b"pong")
                    udp.send(b"x" * 100)
                    udp.send(b"")
                    with socket.create_connection(("127.0.0.1", int(ports[1])), timeout=30) as web:
                        self.assertEqual(web.recv(16), b"hello")
                        web.sendall(b"hey")
                        out, err = child.communicate(timeout=30)
                    for fd in (*fds, quiet, writer):
                        os.close(fd)
                finally:
                    child.kill()
            self.assertEqual(out, AFTER, err)
            self.assertNotEqual(child.returncode, 0)
            shared.seek(104)
            self.assertEqual(int.from_bytes(shared.read(4), "little"), 50000)
            shared.seek(8096)
            self.assertEqual(shared.read(4), b"last")

    def test_host(self):
        machine = {"x86_64": "x64", "arm64": "aarch64"}.get(platform.machine(), platform.machine())
        backend = machine + ("-macos" if sys.platform == "darwin" else "")
        if backend not in HOSTS:
            self.skipTest("no host for this platform")
        programs = os.environ.get("GOOSE_HOST_PROGRAMS")
        if programs:
            self.check([Path(programs) / backend])
            return
        if WTIME_AOT is None or not GOOSE.exists() or b"--host" not in subprocess.run(
                [WTIME_AOT, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout:
            self.skipTest("needs goosew and a wtime-aot with --host")
        with tempfile.TemporaryDirectory(prefix="goose-host-build-") as directory:
            build(Path(directory), [backend])
            self.check([Path(directory) / backend])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--build"]:
        directory = Path(sys.argv[2])
        directory.mkdir(parents=True, exist_ok=True)
        build(directory, HOSTS)
    else:
        unittest.main()
