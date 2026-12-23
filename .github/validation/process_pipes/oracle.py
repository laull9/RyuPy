"""每个解释器、每个输入都新起进程；只锁 CP 3.12.13 的跨界，不假设与 3.9 相同。"""
from hashlib import sha256
from pathlib import Path
import os, subprocess

MODES = ("raw", "boundary", "broken", "final")
CLOSED = ("broken", "final")
EPIPE = b"BrokenPipeError: [Errno 32] Broken pipe\n"


def summary(result):
    return [result[0], *[[len(data), sha256(data).hexdigest()] for data in result[1:]]]


def reference(python, source, mode):
    fd = subprocess.PIPE
    if mode in CLOSED:
        r, fd = os.pipe()
        os.close(r)
    try:
        p = subprocess.run([python, "-IBS", source, mode], input=b"", stdout=fd, stderr=subprocess.PIPE,
                           env={"LANG":"C.UTF-8","PATH":""}, timeout=15)
        return p.returncode, p.stdout or b"", p.stderr
    finally:
        if fd != subprocess.PIPE:
            os.close(fd)


def prepare(root, report):
    all_cases = {}
    for env, version in (("OLDER", "3.9.25"), ("CP", "3.12.13")):
        python = Path(os.environ[env])
        assert subprocess.check_output([python, "-IBS", "-c", "import sys;print(sys.version.split()[0])"]) == (version + "\n").encode()
        cases = {mode: reference(python, root/"guest.py", mode) for mode in MODES}
        report(dict(reference=version, exe=sha256(python.read_bytes()).hexdigest(),
                    samples={k:summary(v) for k,v in cases.items()}))
        assert cases["raw"] == (0, b"\x00\xc0\xfftext", b"\x80\x00owner\n")
        ahead = b"abcdef|\x00\xff" if version=="3.12.13" else b"|\x00\xffabcdef"
        assert cases["boundary"] == (0, b"x"*8190 + ahead, b"\x80\x00owner\n")
        assert cases["broken"] == (0, b"", b"BrokenPipeError 32 Broken pipe (32, 'Broken pipe')\n")
        rc, out, err = cases["final"]
        assert rc==120 and not out and err.startswith(b"saved") and err.endswith(EPIPE), cases["final"]
        report(dict(reference=version, final_stderr=repr(err)))
        all_cases[version] = cases
    return all_cases["3.12.13"]
