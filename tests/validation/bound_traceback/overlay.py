"""仅对冻结 SHA 的临时分离树加候选，禁止在工作分支上运行。"""
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys

BASE = "4de71a4cb1f1e8764dab6eef3f33d412f40fe7c9"
TREE = "04e1a5c770b75ee52dd2bed9e805745871494d92"
HERE = Path(__file__).resolve().parent
HASHES = {
    Path("runtime/RyuPy.Runtime/PyObjectExceptions.cs"): (
        "404a81feaf965d6edefffeac2fd24e8f1469207a95415847791dcccd0d4ad773",
        "e5d882f65b4829ffe16d9979fc87a028bf3fd05653619c8bbed0917901859822"),
    Path("runtime/RyuPy.Runtime/PyNativeTraceback.cs"): (
        "f49a6db4d1846c2f327e3555708bf3a23e07a070b8d327b91ac3c572c455878f",
        "4f1e1b4f4256b2bd8510f5c9c44ece13f279b034393fd27d83f99e2d6b46486c"),
    Path("runtime/RyuPy.Runtime/PyExceptionTraceback.cs"): (
        "f87fc645b149de1025120e8013f886476e7a28cfaf937bda3c4dbf688c6000c1",
        "baab827d923bffd134e259b180494056a5cd729900cbb8770e30ebb4c244026c"),
    Path("runtime/RyuPy.Runtime/PyWithTraceback.cs"): (
        None,
        "1df9594ad82d345ec75c0519cb8cb57b7032ee63c3ba4b880521bef4c407b3fc"),
    Path("runtime/RyuPy.Runtime.Tests/PyWithTracebackTests.cs"): (
        None,
        "bf0ce62b99740feee37a5425b7f3e988613e859b5ccb592e3f3d2911523d8e33"),
}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def insert(text, anchor, extra, before=False):
    if text.count(anchor) != 1:
        raise ValueError(anchor)
    return text.replace(anchor, extra + anchor if before else anchor + extra)


def transform(path, old):
    if old is None:
        return (HERE / path.name).read_bytes()
    text = old.decode()
    if path.name == "PyObjectExceptions.cs":
        text = insert(text, '            "msg" when exception is PyRegexError regex => regex.MessageText,',
                      '            "with_traceback" when exception.ForeignObject is null => new PyWithTraceback(exception),\n', True)
    elif path.name == "PyNativeTraceback.cs":
        text = insert(text, "    private readonly string _function;",
                      "\n    internal PyStackFrame Display(int line) => new(_file, _function, line);")
    elif path.name == "PyExceptionTraceback.cs":
        text = insert(text, "    internal PyNativeTraceback? Head;", "\n    internal bool SelectedHead;")
        text = insert(text, "        state.Restart();",
                      "        if (state.SelectedHead) error.Frames = PyWithTraceback.Display(state.Head, true);\n", True)
    else:
        raise ValueError(path)
    return text.encode()


def dispatch(path, original):
    text = original.decode()
    if path.name == "PyCollectionMethodCall.cs":
        text = insert(text, '        var (args, kwNames, kwValues) = FlattenArgs(rawArgs, rawNames, rawValues);',
                      '''        // 内建异常没有 PythonClass，仍须走真实属性绑定，不能落入集合缺方法分支。
        if (obj is PyBaseException { PythonClass: null, ForeignObject: null } && name == "with_traceback")
            return CallValue(PyObject.GetAttr(obj, name), rawArgs, rawNames, rawValues);
''', True)
    elif path.name == "PyObjectExceptions.cs":
        text = insert(text, '        if (name == "__suppress_context__") return exception.SuppressContextFlag;',
                      '''        if (name == "with_traceback" && exception.ForeignObject is null)
        {
            // 数据描述符先于实例字段，其余可写异常字段（包括 None）先于非数据方法。
            if (exception.PythonClass is { } cls && cls.TryLookup(name, out var dataOwner, out var data)
                && data is PyProperty property)
            {
                if (property.Getter is null) throw new PyAttributeError($"property '{name}' of '{cls.Name}' object has no getter");
                return InvokeBound(property.Getter, dataOwner, exception, [], [], []);
            }
            if (exception.UserAttributes.TryGetValue(name, out var method)) return method;
        }
''', True)
    elif path.name == "PyWithTracebackTests.cs":
        text = insert(text, '#else\n    [Fact]\n    public void ActiveAndClosedScopeRejectSelectionWithoutTouchingOwnerHistory()',
                      (HERE / "DispatchTests.cs").read_text(), True)
    return text.encode()


def main():
    mode, = sys.argv[1:]
    root = Path.cwd()
    if (mode not in ("prepare", "audit") or root.parent != Path(os.environ["RUNNER_TEMP"]).resolve()
            or root.name not in ("tb-B", "tb-B0")
            or root in HERE.parents or not (root / ".git").is_file()
            or git("rev-parse", "--abbrev-ref", "HEAD") != "HEAD"
            or git("rev-parse", "HEAD", "HEAD^{tree}").splitlines() != [BASE, TREE]):
        raise RuntimeError("必须在独立分离候选树运行")
    # B0 完整复刻旧绑定；B 仅修直调与同名属性优先级。
    current = HASHES.copy()
    if root.name == "tb-B":
        current[Path("runtime/RyuPy.Runtime/PyCollectionMethodCall.cs")] = (
            "08927fa88ad970ca335ec6a5e09c77b20e7795ce9894c350986a288ba5b31c8c",
            "bbb669f08f94ed39d96dfb78c154bd562673814ed065883bfa7f8dbaabbee553")
        for file, digest in (
            ("runtime/RyuPy.Runtime/PyObjectExceptions.cs", "9f50051ffed54cc54e7673741e138660ad0364cec50b4a0ecf54a4076c947bef"),
            ("runtime/RyuPy.Runtime.Tests/PyWithTracebackTests.cs", "b3a4ac2f49d50971a1cd08c9dce00a1a46c1338cf78f53ddc87e3b6b9a0af72c"),
        ):
            current[Path(file)] = HASHES[Path(file)][0], digest
    if mode == "prepare":
        if git("status", "--porcelain", "--ignored"):
            raise RuntimeError("冻结树不干净")
        planned = {}
        for path, (initial, final) in current.items():
            raw = path.read_bytes() if path.exists() else None
            if path.is_symlink() or (None if raw is None else sha256(raw).hexdigest()) != initial:
                raise RuntimeError(("输入散列", path))
            new = transform(path, raw) if path in HASHES else raw
            if root.name == "tb-B":
                new = dispatch(path, new)
            if sha256(new).hexdigest() != final:
                raise RuntimeError(("候选散列", path))
            planned[path] = new
        for path, new in planned.items():
            path.write_bytes(new)
    if set(git("diff", "--name-only", "HEAD").splitlines()) != {str(p) for p, (a, _) in current.items() if a}:
        raise RuntimeError("冻结树改动范围异常")
    if set(git("ls-files", "--others", "--exclude-standard").splitlines()) != {str(p) for p, (a, _) in current.items() if not a}:
        raise RuntimeError("存在未知输入")
    git("diff", "--check", "HEAD")
    for path, (initial, final) in current.items():
        if path.is_symlink() or sha256(path.read_bytes()).hexdigest() != final:
            raise RuntimeError(("运行后散列", path))
        print(path, initial, final)


if __name__ == "__main__":
    main()
