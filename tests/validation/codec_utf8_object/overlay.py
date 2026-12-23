"""只复制到新建的临时目录。原 runtime 和 codecs BOM 模块不变。"""
from pathlib import Path
from shutil import copy2

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parents[2] / "runtime/RyuPy.Runtime"


def build_tree(work, runtime=RUNTIME):
    dst = work / "runtime"
    dst.mkdir()
    for src in runtime.iterdir():
        if src.is_file() and src.suffix in (".cs", ".props", ".csproj", ".txt"):
            copy2(src, dst / src.name)
    for src in (HERE / "CodecInfo.cs", HERE / "Devices.cs", HERE.parent / "codec_utf8/StrictUtf8.cs",
                HERE.parent / "codec_utf8/Utf8Streams.cs"):
        if (dst / src.name).exists():
            raise ValueError(src.name)
        copy2(src, dst / src.name)

    def insert(file, marker, addition, count=1):
        path = dst / (file + ".cs")
        code = path.read_text()
        if code.count(marker) != count:
            raise ValueError((path.name, marker))
        path.write_text(code.replace(marker, addition + "\n" + marker))

    insert("PyObject", "        PyUrlResult result => PyNativeType.",
           "        Utf8Info => Utf8Info.Type,")
    insert("PyObject", "        PyNativeObject native => native is PyTypingTypeVar",
           "        Utf8Device device => device.Kind,")
    insert("PyObject", "        PyUrlResult result => result.Attribute(name),",
           "        Utf8Info info => info.Attribute(name),")
    insert("PyObject", "            case PyNamedTupleInstance namedTuple:",
           "            case Utf8Info info: info.Update(name, value, false); return;")
    insert("PyObjectAttributeDeletion", "            case PyBaseException { ForeignObject:",
           "            case Utf8Info info: info.Update(name, null, true); return;")
    insert("PyBuiltinTypes", '        PyUrlResult => expected is "tuple" or "object",',
           '        Utf8Info => expected is "tuple" or "object",')
    insert("PyPreparedMethods", "        if (receiver is PyUrlResult url",
           '        if (receiver is Utf8Info info && (name is not ("count" or "index" or "__len__")'
           ' || info.Fields.Contains(name))) return info.Attribute(name);')
    insert("PyCollectionMethodCall", "        if (obj is PyUrlResult &&",
           "        if (obj is Utf8Info info) return CallValue(info.Attribute(name), rawArgs, rawNames, rawValues);")
    insert("PyRepr", '        PyUrlResult result => result.Parsed ?',
           '        Utf8Info => "CodecInfo",')
    insert("PyRepr", "        PyUrlResult result => result.Repr(),",
           "        Utf8Info info => info.Display(),", 2)
    probe = work / "probe"
    probe.mkdir()
    copy2(HERE / "Program.cs", probe / "Program.cs")
    csproj = (HERE.parent / "codec_utf8/Prototype.csproj").read_text()
    ref = "../../../runtime/RyuPy.Runtime/RyuPy.Runtime.csproj"
    if csproj.count(ref) != 1:
        raise ValueError("project reference")
    (probe / "Probe.csproj").write_text(csproj.replace(ref, "../runtime/RyuPy.Runtime.csproj"))
    return probe
