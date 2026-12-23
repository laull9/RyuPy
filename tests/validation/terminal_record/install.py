"""只写 RUNNER_TEMP/B 内固定 f4cfa74 归档的运行时副本；阻止错误基线或重复安装。"""
from hashlib import sha1
import os
from pathlib import Path
import platform

HERE = Path(__file__).resolve().parent
BASE = "4ddb800f40b45788759347ceb34c6bea77c53564"
AFTER = "af130ee7eff0a8a456bdbeacbb8c216789473b92"


def tree(d):
    raw = bytearray()
    for p in sorted(d.iterdir()):
        if p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1 or p.stat().st_mode & 0o111:
            raise ValueError(p.name)
        b = p.read_bytes()
        raw += b"100644 " + p.name.encode() + b"\0" + sha1(f"blob {len(b)}\0".encode() + b).digest()
    return sha1(f"tree {len(raw)}\0".encode() + raw).hexdigest()


def install():
    root = Path(os.environ["RUNNER_TEMP"]).resolve() / "B"
    d = root / "runtime/RyuPy.Runtime"
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Linux x64 only")
    if (Path.cwd() != root or root in HERE.parents or (root / ".git").exists()
            or d.resolve() != d or tree(d) != BASE):
        raise ValueError("not fresh B")

    def insert(file, marker, addition, count=1):
        p = d / (file + ".cs")
        s = p.read_text()
        if s.count(marker) != count:
            raise ValueError(file)
        p.write_text(s.replace(marker, addition + "\n" + marker))

    (d / "TerminalRecord.cs").write_bytes((HERE / "TerminalRecord.cs").read_bytes())
    source = (HERE.parent / "terminal_size/TerminalProbe.cs").read_text()
    (d / "TerminalProbe.cs").write_text("using System;\nusing System.Collections.Generic;\n" + source)
    insert("PyObject", "        PyUrlResult result => PyNativeType.", "        TerminalRecord => TerminalRecord.Type,")
    insert("PyObject", "        PyUrlResult result => result.Attribute(name),",
           "        TerminalRecord row => row.Attribute(name),")
    for file in ("PyObject", "PyObjectAttributeDeletion"):
        insert(file, "            case PyNamedTupleInstance namedTuple:",
               "            case TerminalRecord: throw TerminalRecord.Reject(name);")
    insert("PyBuiltinTypes", '        PyUrlResult => expected is "tuple" or "object",',
           '        TerminalRecord => expected is "tuple" or "object",')
    insert("PyPreparedMethods", "        if (receiver is PyUrlResult url",
           '        if (receiver is TerminalRecord row && name is not ("count" or "index" or "__len__")) return row.Attribute(name);')
    insert("PyCollectionMethodCall", "        if (obj is PyUrlResult &&",
           '        if (obj is TerminalRecord row && name is not ("count" or "index" or "__len__"))\n'
           '            return CallValue(row.Attribute(name), rawArgs, rawNames, rawValues);')
    insert("PyRepr", '        PyUrlResult result => result.Parsed ?', '        TerminalRecord => "os.terminal_size",')
    insert("PyRepr", "        PyUrlResult result => result.Repr(),", "        TerminalRecord row => row.Display(),", 2)
    insert("PyNativeModules", '        os["environ"]', '        os["terminal_size"] = TerminalRecord.Type;')
    insert("PyShutil", '        attributes["copyfileobj"]',
           '        attributes["get_terminal_size"] = TerminalRecord.HighLevel();')
    # 仅原始绑定 Console.OpenStandardOutput() 的实例可读取受控进程描述符，禁止按 name 推断。
    insert("PySystem", "    private static readonly PyStandardStream DefaultOutput",
           "    internal static bool OriginalOutput(object stream) => ReferenceEquals(stream, DefaultOutput);")
    insert("PyStandardStream", '        "isatty" =>',
           '        "fileno" when PySystem.OriginalOutput(this) => PyNativeFunctions.Create(name, [], [], 0,\n'
           '            _ => { CheckOpen(); return 1L; }),')
    actual = tree(d)
    print(BASE, actual)
    if actual != AFTER:
        raise ValueError("overlay digest")


if __name__ == "__main__":
    install()
