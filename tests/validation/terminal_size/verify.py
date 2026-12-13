"""Linux x64 CP vs private implementation. Descriptor 0 and 1 have unrelated dimensions."""
import fcntl
import hashlib
import os
from pathlib import Path
import platform
import pty
import struct
import subprocess
import sys
import termios

HERE = Path(__file__).resolve().parent
PTY = (137, 43)
STDIN = (81, 19)
PIPE = None


def matrix():
    for dims in (PIPE, PTY):
        for mode in ("raw", "natural", "absent", "default", "fallback", "stdin", "missing", "none", "closed",
                     "oserror", "trap", "bad", "huge", "negative", "env-partial", "env-value",
                     "env-error", "env-type", "env-rebind", "short", "long", "invalid", "zero",
                     "stream", "nonint"):
            yield dims, mode, {}
        for cols, lines in (("72", None), (None, "38"), ("oops", "37"), ("0", "0"),
                            ("-21", "ignored"), ("  +1_0_2", "２３"), ("١٢٣٤", "-1"),
                            ("20000000000000000000000", "6"), ("-3", "+12"), ("", "   ")):
            yield dims, "fallback", {k: v for k, v in [("COLUMNS", cols), ("LINES", lines)] if v is not None}
        for mode in ("trap", "invalid", "stream"):
            yield dims, mode, {"COLUMNS": "19", "LINES": "98"}
    for dims in ((0, 0), (0, 17), (140, 0), (43, 137), (65535, 512)):
        for mode in ("raw", "fallback", "invalid", "stream"):
            yield dims, mode, {}
        yield dims, "fallback", {"LINES": "7"}


def terminal(dims):
    master, slave = pty.openpty()
    columns, rows = dims
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
    return master, slave


def execute(cmd, dims, overrides):
    env = {"LC_ALL": "C.UTF-8", "PATH": "", "DOTNET_CLI_TELEMETRY_OPTOUT": "1", **overrides}
    inp = terminal(STDIN)
    out = terminal(dims) if dims is not None else ()
    try:
        proc = subprocess.run(cmd, env=env, cwd=HERE, stdin=inp[1],
                              stdout=out[1] if out else subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=8)
    finally:
        for fd in inp + out:
            os.close(fd)
    if proc.returncode or proc.stdout or not proc.stderr or proc.stderr.count(b"\n") != 1:
        raise ValueError((cmd, proc.returncode, proc.stdout, proc.stderr[-600:]))
    return proc.stderr.decode().rstrip("\n")


def main():
    if not __debug__ or platform.machine() != "x86_64" or sys.platform != "linux":
        raise ValueError("requires Linux x64")
    py39, py312, dotnet = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    dll = (HERE / "bin/Release/net10.0/Probe.dll").resolve(strict=True)
    failures = []
    for python, version in ((py39, "39"), (py312, "312")):
        lines = []
        for dims, mode, env in matrix():
            args = [mode, version]
            cp = execute([python, "-EBS", HERE / "reference.py", *args], dims, env)
            actual = execute([dotnet, dll, *args], dims, env)
            lines.append(f"{dims} {mode} {env} {cp}\n")
            if cp != actual:
                failures.append((version, dims, mode, env, cp, actual))
        digest = hashlib.sha256("".join(lines).encode()).hexdigest()
        print(version, len(lines), digest, flush=True)
    if failures:
        raise ValueError(failures)


if __name__ == "__main__":
    main()
