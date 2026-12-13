import errno
import fcntl
import os
from pathlib import Path
import pty
import struct
import subprocess
import termios

HERE = Path(__file__).resolve().parent
MATRIX = (
    (None, {}),
    ((137, 43), {}),
    ((43, 137), {}),
    ((0, 0), {}),
    ((0, 31), {}),
    ((220, 0), {}),
    ((65535, 512), {}),
    ((135, 29), {"COLUMNS": "+1_23", "LINES": "invalid"}),
    (None, {"COLUMNS": "13", "LINES": "２９"}),
    ((9, 7), {"COLUMNS": "-5", "LINES": "59"}),
)


def pair(dims):
    master, slave = pty.openpty()
    width, height = dims
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0))
    return master, slave


def run(command, dims, env, cwd, timeout=12):
    inp = pair((81, 19))
    out = pair(dims) if dims else ()
    try:
        try:
            job = subprocess.run(command, cwd=cwd, stdin=inp[1], stdout=out[1] if out else subprocess.PIPE,
                                 stderr=subprocess.PIPE, env=env, timeout=timeout)
        finally:
            for fd in inp:
                os.close(fd)
            if out:
                os.close(out[1])
        if out:
            os.set_blocking(out[0], False)
            try:
                data = os.read(out[0], 16384)
            except OSError as err:
                if err.errno != errno.EIO:
                    raise
                data = b""
        else:
            data = job.stdout
        return job.returncode, data, job.stderr
    finally:
        if out:
            os.close(out[0])


def local():
    import hashlib
    import sys
    assert __debug__ and sys.version_info[:3] == (3, 12, 13)
    dotnet, dll = (Path(s).resolve(strict=True) for s in sys.argv[1:])
    digest = hashlib.sha256()
    for dims, override in MATRIX:
        env = {"LC_ALL": "C.UTF-8", "PATH": "", **override}
        oracle = run([sys.executable, "-EBS", HERE / "reference.py"], dims, env, HERE)
        result = run([dotnet, dll], dims, env, HERE)
        if oracle[:2] != (0, b"") or not oracle[2] or result != oracle:
            raise ValueError((dims, override, oracle, result))
        digest.update(oracle[2])
    print(len(MATRIX), digest.hexdigest())


if __name__ == "__main__":
    local()
