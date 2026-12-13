"""仅用于冻结的临时工作树，不向正常产品注册任何测试入口。"""
import hashlib
from pathlib import Path
import sys

BEFORE = ("2c8e83846f06d7df2c61ea211cc7f647fa64cf1b",
          "5dab8f34ff05817aa292691df1a5fd7e1588159abaa5dcfd0a605b89682bc3d6")
AFTER = ("ad2f2908853a82fcc6c1b743fb98f830d5999975",
         "0f751b6e1808a8f2bd5a64d17a6a098211508486a8a259206bdbf179083e9ba1")


def verify(raw, pair):
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    if (blob, hashlib.sha256(raw).hexdigest()) != pair:
        raise RuntimeError(("冻结的源文件形态不符", blob))
    print(*pair)


def prepare(mode):
    if mode not in ("before", "after"):
        raise ValueError(mode)
    path = Path("runtime/RyuPy.Runtime/PyModuleInstances.cs")
    if path.is_symlink():
        raise ValueError(path)
    raw = path.read_bytes()
    verify(raw, BEFORE)
    if mode == "before":
        return
    source = raw.decode("utf-8")
    start = source.index('        state.Set("__name__", code.Name)')
    end = source.index('        // 复用原getter', start)
    alternate = """        if (foreign is null && code.Name != "__main__")
        {
            // 原生源码导入：先建模块基础键，再填规格/位置；正文前补入 builtins。
            // 不重排既有字典，也不改变入口及外来命名空间的写入顺序。
            state.Set("__name__", code.Name);
            state.Set("__doc__", PyNone.Instance);
            state.Set("__package__", code.Package);
            state.Set("__loader__", metadata.Initial("__loader__"));
            state.Set("__spec__", metadata.Initial("__spec__"));
            if (code.IsPackage) state.Set("__path__", metadata.Initial("__path__"));
            state.Set("__file__", code.File);
            state.Set("__cached__", metadata.Initial("__cached__"));
            state.Set("__builtins__", PyModuleBuiltins.Default);
        }
        else
        {
"""
    unchanged = "".join("    " + line for line in source[start:end].splitlines(keepends=True))
    result = (source[:start] + alternate + unchanged + "        }\n" + source[end:]).encode()
    verify(result, AFTER)
    path.write_bytes(result)


if __name__ == "__main__":
    prepare(sys.argv[1])
