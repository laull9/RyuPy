"""只允许脱离仓库的运行时副本；原文件 blob 不符立即拒绝。"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
BLOBS = {
    "PyText.cs": "bc647c4e9097c5229d8f459800793f4802815021",
    "PyRegexUnicode.cs": "3024714547a333e79f9aeaafdc7ead6f03c04898",
    "PyRegexPattern.cs": "1ff59838f259c3aae4bd3ba690156f01dcbe9743",
    "RyuPy.Runtime.csproj": "8c67df2531d7d64e5b67bc595889e35834059463",
    "PyTraceback.cs": "ebaa8cb0507a66dec85b6b137be522838dfe4678",
    "PyCallOps.cs": "516f1f10a06ddd611c18204730a65071a337360a",
    "PyCallable.cs": "2fab589a924119a4f2387089181f85c2ecd1cfad",
    "PyObject.cs": "91328ede300061b2f9ee47a0f1f86521732829b6",
    "PyIter.cs": "7a674ebec051d5160788c7a9fa6a410842b6e14a",
    "PyPicMethods.cs": "f00772262fc0223dfcb54cacd4afbd25d6dcc61f",
    "PyPicAttrs.cs": "25c6304e61b899a6a78843c0fcef65deeec3d50d",
    "PyIndexing.cs": "4563b5d5a1be1c77bd59c53e87d9cc2dff7a0bc1",
    "PyStats.cs": "9d37bd001782e501ca14cf788c68eb7f5ad7f0a5",
    "PyFunctionDefinition.cs": "5d4d526745a365499d051347edeb36a13d62cffb",
    "PyCallerSource.cs": "40640714eac27b1c5d2ad6d79013633be10f7b4c"
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def put(text, old, new):
    require(text.count(old) == 1, old)
    return text.replace(old, new)


def instrument(text, method, op, count=1):
    # 仅在固定版本的独立副本给白名单入口加计时窗口，不改签名、实参或异常对象。
    pattern = r"^    (?:public|private|internal) (?:static )?[^\n]+? " + method + r"\([^)]*\)"
    matches = list(re.finditer(pattern, text, re.M))
    require(len(matches) == count, method)
    for item in reversed(matches):
        start = item.end()
        if text.startswith(" => ", start):
            stop = text.index("\n    };", start) + 7
            body = "\n        return " + text[start + 4:stop]
        else:
            require(text.startswith("\n    {", start), method)
            stop = text.index("\n    }", start) + 6
            body = text[start + 6:stop - 6]
        text = text[:start] + """
    {
        BatchProbe.Enter(BatchProbe.Op.@OP@);
        bool __probeFault = false;
        try
        {@BODY@
        }
        catch { __probeFault = true; throw; }
        finally { BatchProbe.Leave(BatchProbe.Op.@OP@, __probeFault); }
    }""".replace("@OP@", op).replace("@BODY@", body) + text[stop:]
    return text


def main(folder):
    folder = folder.resolve(strict=True)
    require(folder.name == "RyuPy.Runtime" and not (folder / ".git").exists() and not any((p/".git").exists() for p in folder.parents),
            "禁止在工作树内插桩")
    source = {}
    for name, sha in BLOBS.items():
        path = folder / name
        raw = path.read_bytes()
        prefix = f"blob {len(raw)}\0".encode()
        require(not path.is_symlink() and path.stat().st_nlink == 1 and
                hashlib.sha1(prefix + raw).hexdigest() == sha, name)
        source[name] = raw.decode()
    fn = "PyFunctionDefinition.cs"
    source[fn] = put(source[fn], "#if CIL_ENTRY_PROBE", "#if true")
    source[fn] = put(source[fn], "internal static class PyFunctionDefinition", "internal static partial class PyFunctionDefinition")
    source[fn] = put(source[fn], "        internal readonly CompiledCodeSource? Source = source;",
                     """        internal readonly CompiledCodeSource? Source = source;
        internal readonly int DiagnosticId = BatchProbe.Define(source, lexicalQualname, firstLine);""")
    tb = "PyTraceback.cs"
    source[tb] = put(source[tb], "        _depth++;\n        return _depth;",
                     "        _depth++;\n        BatchProbe.FramePush(origin, file);\n        return _depth;")
    source[tb] = put(source[tb], "            _lines[_depth - 1] = line;",
                     "            BatchProbe.Line(_depth, line);\n            _lines[_depth - 1] = line;")
    source[tb] = put(source[tb], "            Array.Clear(_origins, (int)depth",
                     "            BatchProbe.Pop(_depth, (int)depth - 1);\n            Array.Clear(_origins, (int)depth")
    for name, entries in {
        "PyCallOps.cs": [("CallValue", "Value"), ("FlattenArgs", "Flatten")],
        "PyCallable.cs": [("Bind", "Bind")],
        "PyPicMethods.cs": [("CallMethod[0-3]?", "Method", 5)],
        "PyPicAttrs.cs": [("GetAttr", "Attribute")],
        "PyObject.cs": [("GetAttr", "ObjectAttr")],
        "PyIndexing.cs": [("GetItem", "Index")],
        "PyIter.cs": [("Create", "Iter"), ("MoveNext", "Next", 2)],
        "PyRegexPattern.cs": [("Apply", "Pattern"), ("Run", "Engine")],
    }.items():
        for entry in entries:
            source[name] = instrument(source[name], *entry)
    for name in ("BatchProbe.cs", "BatchBody.cs"):
        with (folder / name).open("xb") as sink:
            sink.write((HERE / (name + ".txt")).read_bytes())
    for name, text in source.items():
        if (folder / name).read_bytes() != text.encode():
            (folder / name).write_bytes(text.encode())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
