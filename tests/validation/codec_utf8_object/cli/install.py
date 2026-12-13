"""仅向 RUNNER_TEMP/B 的固定归档副本注入测试版 UTF-8 查找；不改检出树。"""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from overlay import build_tree

BASE = "b9cc2e88cae9d8a1f337bf9eca3d2ed18bdc4051"
OBJECT = "a39d6a15fe2b44c6a24ef868379952d53fdaf156"


def require(value, message):
    if not value:
        raise ValueError(message)


def tree(path):
    # 此版 runtime 恰为扁平、普通、非可执行文件集合。若布局变化必须重新审查。
    raw = bytearray()
    for file in sorted(path.iterdir()):
        if not file.is_file() or file.is_symlink() or file.stat().st_mode & 0o111:
            raise ValueError(file.name)
        data = file.read_bytes()
        raw += b"100644 " + file.name.encode() + b"\0"
        raw += hashlib.sha1(f"blob {len(data)}\0".encode() + data).digest()
    return hashlib.sha1(f"tree {len(raw)}\0".encode() + raw).hexdigest()


PRIVATE = "7f1987041f134fa3603fbb1887b56830e6bb181c"
COMBINED = "c06639bceb19e70d5108dc152c3eeab08268c1c4"


def install():
    temp = Path(os.environ["RUNNER_TEMP"]).resolve()
    root = temp / "B"
    require(Path.cwd() == root and not (root / ".git").exists() and root not in HERE.parents, "not private B")
    runtime = root / "runtime/RyuPy.Runtime"
    require(runtime.resolve() == runtime, "unexpected runtime path")
    if sys.argv[1:] == ["--check"]:
        require(tree(runtime) == COMBINED, "combined runtime")
        cil = root / "crates/ryupy-codegen-cil/src/class_refs.rs"
        require(hashlib.sha256(cil.read_bytes()).hexdigest() ==
                "591c0a19db5cd35373c20f95931e0154b9281fdd363a9a608160f17a0eebdf8a", "declaration CIL")
        print("combined", COMBINED)
        return
    require(not sys.argv[1:] and tree(runtime) == BASE, "runtime digest")
    with tempfile.TemporaryDirectory(dir=temp) as scratch:
        work = Path(scratch)
        build_tree(work, runtime)
        candidate = work / "runtime"
        require(tree(candidate) == OBJECT, "unexpected object overlay")
        modules = candidate / "PyNativeModules.cs"
        old = 'PyModules.RegisterNative("codecs", PyCodecs.CreateAttributes());'
        source = modules.read_text()
        require(source.count(old) == 1, "registration")
        modules.write_text(source.replace(old, 'PyModules.RegisterNative("codecs", PrivateLookup.Bind(PyCodecs.CreateAttributes()));'))
        shutil.copy2(HERE / "PrivateLookup.cs", candidate)
        require(tree(candidate) == PRIVATE, "private runtime digest")
        print("base", BASE, "object", OBJECT, "private", PRIVATE)
        for file in candidate.iterdir():
            dst = runtime / file.name
            if not dst.exists() or dst.read_bytes() != file.read_bytes():
                require(not dst.exists() or dst.stat().st_nlink == 1, "linked target")
                shutil.copy2(file, dst)
        require(tree(runtime) == tree(candidate), "incomplete overlay")


if __name__ == "__main__":
    install()
