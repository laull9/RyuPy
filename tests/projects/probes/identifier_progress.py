"""只读后验：用固定入口在真实 CP 上的后继栈排除 B 在原处二次报错。"""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys

PRIOR = ("core:2536", "core:2111", "core:2651")
CORE = {"core", "types", "_compat"}
HELP = "Show this message and exit."
OPTIONS = (
    ("core:1077", "core:943", "core:1404", "core:1315", "core:1257", "core:1303"),
    ("core:1077", "core:943", "core:1407", "core:1257", "core:1303"),
)


def trace(entry, source, output):
    # 只旁录 CP；不改动原入口、包、JIT 或单文件，也不代替默认 A。
    package = source / "click"
    sys.path.insert(0, str(source))
    before, after, calls = set(), set(), []

    # 不以单独调用 cleandoc 代替项目路径；记录原包两次真实调用与返回。
    clean, resumed = [], []

    def watch(frame, event, value):
        if (event in ("call", "return") and frame.f_code.co_name == "cleandoc"
                and frame.f_code is sys.modules["inspect"].cleandoc.__code__):
            parent = frame.f_back
            if (Path(parent.f_code.co_filename) != package / "core.py"
                    or parent.f_lineno != 2533 or frame.f_locals["doc"] != HELP
                    or (event == "return" and value != HELP)):
                raise ValueError("unexpected cleandoc call")
            clean.append((event, frame.f_locals["doc"], value))
        if event != "line":
            return watch
        here = Path(frame.f_code.co_filename)
        if here.parent != package or here.stem not in CORE:
            return watch
        trace = []
        cursor = frame
        while cursor:
            p = Path(cursor.f_code.co_filename)
            if p.parent == package and p.stem in CORE:
                trace.append(f"{p.stem}:{cursor.f_lineno}")
            cursor = cursor.f_back
        key = tuple(reversed(trace))
        if here.stem == "core" and frame.f_lineno == 2536 and frame.f_locals["help"] is not None:
            if frame.f_locals["help"] != HELP or len(clean) != 2 * (len(resumed) + 1):
                raise ValueError("missing help continuation")
            resumed.append(key)
        (after if resumed else before).add(key)
        if here.stem == "core" and frame.f_lineno in (2651, 2678):
            if not calls and key != PRIOR:
                raise ValueError(key)
            name = frame.f_locals["decl" if frame.f_lineno == 2651 else "name"]
            if type(name) is not str:
                raise ValueError("non-str receiver")
            calls.append((frame.f_lineno, name, name.isidentifier()))
        return watch

    sys.settrace(watch)
    try:
        runpy.run_path(str(entry), run_name="__main__")
    finally:
        sys.settrace(None)
    expected = [(2651, "--count", False), (2678, "count", True)]
    expected += [(2651, "--help", False), (2678, "help", True)] * 2
    if calls != expected:
        raise ValueError(calls)
    if clean != [("call", HELP, None), ("return", HELP, HELP)] * 2 or resumed != [
            stack + ("core:2536",) for stack in OPTIONS]:
        raise ValueError((clean, resumed))
    output.write_text(json.dumps({"calls": calls, "clean": clean, "resumed": resumed,
                                  "later": sorted(after - before)}))


def verify_pair(pair, cp, frame, later):
    results = []
    for meta, (out, err) in pair:
        if meta["failure"] or not meta["raw_streams_complete"]:
            raise ValueError(meta)
        if meta["exit"] == 0 and (out, err) == cp:
            results.append(("matched",))
            continue
        frames = tuple(f"{k.decode()}:{n.decode()}" for k, n in frame.findall(err))
        if (meta["exit"] != 1 or frames not in later or "core:2651" in frames
                or "core:2533" in frames or b"has no attribute 'cleandoc'" in err
                or b"has no attribute 'isidentifier'" in err
                or not err.startswith(b"Traceback (most recent call last):")):
            raise ValueError(("unproved after 2651 and 2533", frames, err[-300:]))
        results.append((frames, err.rstrip().splitlines()[-1], sha256(out).hexdigest()))
    if len(results) != 2 or results[0] != results[1]:
        raise ValueError(results)
    return results[0]


def check():
    import compare_text as base
    _, entry, (source,) = base.prepare()
    root = base.OUT / "B"
    cp = base.gate.streams(root, "cp")
    if sha256(cp[0]).hexdigest() != "dce030fec84918a0e07d8e99e89faf7fceb1961f46974095fe3630869ff9332e" or cp[1]:
        raise ValueError("changed CPython answer")
    successors = []
    for version in ("3.9.25", "3.12.13"):
        dst = root / f"trace-{version}.json"
        python = base.TEMP / version / "bin/python"
        run = subprocess.run([python, "-EBS", __file__, "trace", entry, source, dst],
                             capture_output=True, timeout=30, check=True)
        if (run.stdout, run.stderr) != cp:
            raise ValueError("observed CP streams differ")
        successors.append(set(map(tuple, json.loads(dst.read_text())["later"])))
    pair = [(json.loads((path / f"{arm}.json").read_text()), base.gate.streams(path, arm))
            for path, arm in ((root, "jit"), (root / "onefile/evidence", "native"))]
    print("B only; NOT default support:", verify_pair(pair, cp, base.FRAME, set.intersection(*successors)))


if __name__ == "__main__":
    if sys.argv[1] == "trace":
        trace(*map(Path, sys.argv[2:]))
    elif sys.argv[1] == "check":
        check()
    else:
        raise ValueError(sys.argv)
