"""只在一次性基线副本改两个方法路径；校验完整输入/输出及 Git 写集。"""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

BASE = "a0ab06b05841118dc5d09f8ffb854aeb19b40201"
TREE = "f30d8c119cbe8b0855dad77b4f5cad0341f7d5ab"
FILES = {
    "runtime/RyuPy.Runtime/PyModuleMethodCapture.cs": (
        "c027e0972f1ea49ed3b80b9e0f319da3b964f14be80f185c2e5de28a6890813b",
        "cb62b46931bb65c6e44568faf5853dc4c9c715f2e258b781401d8dbb4d424099",
        [
            ("不扩普通实例的既有调用域", "仅纳入完成构造协议的普通布局，跨域代理仍走原调用"),
            ("|| receiver is PyClass { NamedTupleLayout",
             "|| receiver is PyInstance { ForeignInstance: null, Class: { ForeignClass: null, IsCompletedOrdinaryLexicalBase: true } }\n"
             "            || receiver is PyClass { NamedTupleLayout"),
            ("字符串子类property", "实例property"),
            ("receiver is PySuper or PyStringInstance or PyListInstance or PyDictInstance or PyClass",
             "receiver is PySuper or PyInstance or PyClass"),
        ],
    ),
    "runtime/RyuPy.Runtime/PyObject.cs": (
        "3a5565af8019e4e40193cb713ac81620c43ac027d1d3fe73143927cdb9d68699",
        "4998d562c4c417723c8b1ccb33b9c3f289ec1025a2d618aa6b75d0f73743bde7",
        [
            ("str子类提前捕获不包住用户getter，普通实例错误路径不变", "只在自造点准备，不包住用户getter或__getattr__"),
            ("if (instance is PyStringInstance or PyListInstance or PyDictInstance) PyErrors.PrepareRaise(error);",
             "if (PyOps.RequiresEarlyMethodCapture(instance)) PyErrors.PrepareRaise(error);"),
        ],
    ),
}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def transform(data, spec):
    before, after, changes = spec
    if sha256(data).hexdigest() != before:
        raise ValueError("input mismatch")
    src = data.decode()
    for anchor, value in changes:
        if src.count(anchor) != 1:
            raise ValueError("anchor drift")
        src = src.replace(anchor, value)
    result = src.encode()
    if sha256(result).hexdigest() != after:
        raise ValueError("overlay mismatch")
    return result


def verify(lane):
    if git("rev-parse", "HEAD") != BASE or git("rev-parse", "HEAD^{tree}") != TREE:
        raise ValueError("wrong baseline")
    expected = sorted(FILES) if lane == "B" else []
    if git("diff", "--name-only").splitlines() != expected or git("diff", "--cached", "--name-only"):
        raise ValueError("unexpected tracked edits")
    if git("ls-files", "--others", "--exclude-standard"):
        raise ValueError("unexpected untracked input")
    for path, spec in FILES.items():
        if sha256(Path(path).read_bytes()).hexdigest() != spec[lane == "B"]:
            raise ValueError(path)


if __name__ == "__main__":
    command, lane = sys.argv[1:]
    if lane not in {"A", "B"} or command not in {"setup", "verify"}:
        raise ValueError("bad command")
    if command == "setup":
        verify("A")
        if lane == "B":
            writes = {Path(p): transform(Path(p).read_bytes(), spec) for p, spec in FILES.items()}
            for path, data in writes.items():
                path.write_bytes(data)
    verify(lane)
