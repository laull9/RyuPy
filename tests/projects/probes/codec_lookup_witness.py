"""只读解释历史失败：不改写旧门禁、源码、运行时或其通过状态。

以 CPython 3.12.13 运行，参数依次为 16654520517.zip、锁定的 Click 源归档、CPython 3.9.25。
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ENTRY = Path(__file__).resolve().parents[1] / "entries/click_sample.py"
HASH = "45eb4737f57cd49ca9959e76f2daa2cb26cd28e4d59b57b282f75ff8c7be5231"
ERROR = "1468e7addd52b42b924e17673fa6cc7925107646df69e680ba001a55464e35a6"
ANSWER = "dce030fec84918a0e07d8e99e89faf7fceb1961f46974095fe3630869ff9332e"
HERE = ("_compat.py", 249, "_force_correct_text_stream")
NESTED = ("_compat.py", 250, "_force_correct_text_stream")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def observe(source, output, version, errors):
    import codecs
    require(sys.implementation.name == "cpython" and sys.version.split()[0] == version, "interpreter")
    require((sys.stdout.encoding, sys.stdout.errors) == ("utf-8", errors), "stdout mode")
    sys.path.insert(0, str(source))
    compat = source / "click/_compat.py"
    stack, events, help_calls = [], [], []

    def profile(frame, event, value):
        if frame.f_code.co_name == "cleandoc" and event == "return":
            require(frame.f_code is sys.modules["inspect"].cleandoc.__code__, "cleandoc identity")
            help_calls.append(value)
        if frame.f_code.co_filename != str(compat):
            return
        if frame.f_lineno == 39 and event in ("c_call", "c_return"):
            require(frame.f_locals["encoding"] == "utf-8" and value is codecs.lookup, "lookup identity")
            events.append(event)
            if event == "c_call":
                while frame:
                    path = Path(frame.f_code.co_filename)
                    if path.parent == compat.parent or path == ENTRY:
                        stack.append((path.name, frame.f_lineno, frame.f_code.co_name))
                    if path == ENTRY and frame.f_code.co_name == "<module>":
                        break
                    frame = frame.f_back
        elif event == "return" and frame.f_code.co_name == "is_ascii_encoding":
            require(value is False, "wrong lookup result")
            events.append("not-ascii")
        elif event == "return" and frame.f_code.co_name == "_force_correct_text_stream":
            require(value is sys.stdout and frame.f_lineno == 252, "stdout identity")
            events.append("original-stdout")

    sys.setprofile(profile)
    try:
        runpy.run_path(str(ENTRY), run_name="__main__")
    finally:
        sys.setprofile(None)
    require(help_calls == ["Show this message and exit."] * 2, help_calls)
    require(events == ["c_call", "c_return", "not-ascii", "original-stdout"], events)
    output.write_text(json.dumps({"stack": stack[::-1], "events": events}))


def artifact(path):
    require(digest(path) == HASH, "wrong historical ZIP")
    with ZipFile(path) as z:
        for arm in ("B/cp", "B/onefile/evidence/cp", "B/jit", "B/onefile/evidence/native"):
            meta = json.loads(z.read(arm + ".json"))
            ok = arm.endswith("/cp")
            require(meta["exit"] == (0 if ok else 1) and meta["failure"] is None
                    and meta["raw_streams_complete"], arm)
            out = z.read(arm + ".stdout")
            err = z.read(arm + ".stderr")
            if ok:
                require(sha256(out).hexdigest() == ANSWER and not err, arm)
            else:
                require(not out and sha256(err).hexdigest() == ERROR, arm)
        require(err == z.read("B/jit.stderr"), "different native/JIT error")
        require(err.endswith(b"AttributeError: module 'codecs' has no attribute 'lookup'\n"), "not lookup")
        stack = [(name, int(line), fn) for name, line, fn in re.findall(
            r'^  File "([^"]+)", line (\d+), in (.+)$', err.decode(), re.MULTILINE)]
        require(len(stack) == 12 and stack[9] == HERE, stack)
        projection = [f"{Path(name).stem}:{n}" for name, n, _ in stack
                      if name in ("core.py", "_compat.py", "types.py")]
        for version in ("3.9.25", "3.12.13"):
            prior = json.loads(z.read(f"B/trace-{version}.json"))["later"]
            require(projection not in prior and projection[:6] + ["_compat:250"] + projection[7:] in prior,
                    "not the stated prior mismatch")
        return stack


def check(zip_path, sdist, cp39):
    require(digest(ENTRY) == "24188f49ee6c51fc3fec0e9e0eb295ba5163005fcb9c46f61d9df6bea1667eb9", "entry")
    require(digest(sdist) == "ca9853ad459e787e2192211578cc907e7594e294c7ccc834310722b41b9ca6de", "sdist")
    original = artifact(zip_path)
    with TemporaryDirectory() as directory:
        root = Path(directory)
        with tarfile.open(sdist) as tar:
            tar.extractall(root, filter="data")
        source = root / "click-8.1.7/src"
        compat = source / "click/_compat.py"
        require(digest(compat) == "e77d7c6a04296ede24ae82ac6ea0ce6294d25b32ff6026555108934f4e325e67", "source")
        for version, python in (("3.9.25", cp39.resolve()), ("3.12.13", Path(sys.executable))):
            for mode in ("surrogateescape", "strict"):
                env = {"PATH": "", "LC_ALL": "C.UTF-8", "HOME": directory}
                if mode == "strict":
                    env["PYTHONIOENCODING"] = "utf-8:strict"
                dst = root / f"{version}-{mode}.json"
                run = subprocess.run([python, "-sBS", Path(__file__).resolve(), "observe", source, dst, version, mode],
                                     cwd=root, capture_output=True, check=True, timeout=30, env=env)
                require(not run.stderr and sha256(run.stdout).hexdigest() == ANSWER, "CP streams")
                report = json.loads(dst.read_text())
                observed = list(map(tuple, report["stack"]))
                require(observed == original[:9] + [NESTED] + original[10:], observed)
                print(version, mode, report["events"], "CP answer:", ANSWER)
    print("Historical B still failed. Only frame 10 differs:", HERE, "vs", NESTED)


if __name__ == "__main__":
    if sys.argv[1] == "observe":
        observe(Path(sys.argv[2]), Path(sys.argv[3]), *sys.argv[4:])
    else:
        check(*map(Path, sys.argv[1:]))
