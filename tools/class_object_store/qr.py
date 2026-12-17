"""Unscored exact-output prescreen, no product adapters, no timing."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CONTROL = """from qrcodegen import QrCode, QrSegment
segments = [QrSegment.make_bytes(b"Exact matrix controls 0123456789")]
qr = QrCode.encode_segments(segments, QrCode.Ecc.MEDIUM, 5, 5, MASK, False)
size = qr.get_size()
print(size, qr.get_mask())
for y in range(size):
    row = ""
    for x in range(size):
        row += "1" if qr.get_module(x, y) else "0"
    print(row)
"""
EXPECTED = {
    "demo": "f1e7bf797eba02aea2d81c4577e439f43389372a8056ab11b1fafb04989b8f48",
    "fixed": "3e966e7966086c98b4e52f2bcd00b8c39eef664d455e366f8edc251ebe65fcaf",
    "auto": "0c3f0b7433172fcb1a4dce28b8b88864a97294212ab733b5c85a31334f098aaf",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    _, cli, control, folder = sys.argv
    src = Path(folder)
    module = (src / "qrcodegen.py").read_bytes()
    demo = (src / "qrcodegen-demo.py").read_bytes()
    assert digest(module) == "b089855caf16185c61421ea4927c1b213cf9468940d71fa8ab11ef83662dcc84"
    assert digest(demo) == "1ca1912b89aabea333092ddf7626ea5c179ed20d73ac850180b17270a916affa"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "RYUPY_"))}
    env.update(LC_ALL="C.UTF-8", NO_COLOR="1")
    for exe, ver in [(control, "3.9.25"), (sys.executable, "3.12.13")]:
        assert subprocess.check_output([exe, "-IBS", "-c",
            "import sys; assert sys.implementation.name=='cpython'; print(sys.version.split()[0])"],
            env=env).strip() == ver.encode()
    failed = []
    for label, raw in [("demo", demo), ("fixed", CONTROL.replace("MASK", "4").encode()),
                       ("auto", CONTROL.replace("MASK", "-1").encode())]:
        with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as td:
            work = Path(td)
            entry = work / ("qrcodegen-demo.py" if label == "demo" else "entry.py")
            lib = work / "qrcodegen.py"
            entry.write_bytes(raw)
            lib.write_bytes(module)
            expected = None
            for name, cmd in [("cp39", [control, "-EBS"]), ("cp312", [sys.executable, "-EBS"]),
                              ("native-cli", [cli, "--native", "run"])]:
                try:
                    p = subprocess.run([*cmd, entry], cwd=work, env=env, stdin=subprocess.DEVNULL,
                                       capture_output=True, timeout=180)
                except subprocess.TimeoutExpired:
                    if name != "native-cli":
                        raise
                    print(label, name, "timeout", flush=True)
                    failed.append(label)
                    continue
                assert entry.read_bytes() == raw and lib.read_bytes() == module
                print(label, name, "entry", digest(raw), "exit", p.returncode, "stdout",
                      len(p.stdout), digest(p.stdout), "stderr", p.stderr[:3500].decode(errors="replace"), flush=True)
                if name == "cp39":
                    assert (p.returncode, digest(p.stdout), p.stderr) == (0, EXPECTED[label], b"")
                    expected = p.stdout
                if (p.returncode, p.stdout, p.stderr) != (0, expected, b""):
                    if name != "native-cli":
                        raise AssertionError((label, name))
                    print(label, "stdout prefix", repr(p.stdout[:240]), flush=True)
                    failed.append(label)
    if failed:
        raise SystemExit("Native CLI coverage blocked: " + ", ".join(failed))
    print("Exact CLI output controls passed. No AOT, attribution or performance claim.")


if __name__ == "__main__":
    main()
