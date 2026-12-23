"""只在独立归档验证日期层；校验每个旧 blob，禁止对工作树直接执行。"""
import hashlib
import os
from pathlib import Path
import sys


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


ROOT = Path(os.environ["RUNNER_TEMP"]).resolve() / "source"
if Path.cwd().resolve() != ROOT or (ROOT / ".git").exists() or ROOT.is_symlink():
    raise RuntimeError("requires fresh archived source")
TARGET = ROOT / "runtime/RyuPy.Runtime"
OLD = {
    "PyBuiltinTypes.cs": "ccb67f5bf9546b578ed7ecf00a2c5e6beec58a28",
    "PyDateTimeModule.cs": "ed8ce425a8214b85afcaf16638685e71ef54df2d",
    "PyDateTimeValue.cs": "c1decced7732f81d4b30e72550e52ef8626b2d0c",
    "PyNativeType.cs": "49aa94ecc87f35b2486b034b6837196de5603a6e",
    "PyObject.cs": "91328ede300061b2f9ee47a0f1f86521732829b6",
    "RyuPy.Runtime.csproj": "8c67df2531d7d64e5b67bc595889e35834059463",
}
NEW = {
    "PyPhysicalType.cs": "2d8769a021b09ba7812d192242a4bc5ec00ea5ab",
    "PyDateTimeOwners.cs": "1a8791005ddc3b1992bbca391356be2908f23825",
}


def verify(path, expected):
    data = path.read_bytes()
    if path.is_symlink() or blob(data) != expected:
        raise ValueError((path, expected, blob(data)))
    return data.decode("utf-8")


def read(name):
    return files[name]


def patch(name, old, new):
    if name not in OLD or not old or files[name].count(old) != 1:
        raise ValueError((name, "invalid anchor"))
    files[name] = files[name].replace(old, new)


def alt(name, old, candidate):
    patch(name, old, "#if NATIVE_TYPE_OWNERS\n" + candidate + "\n#else\n" + old + "\n#endif")


def before(name, anchor, candidate):
    patch(name, anchor, "#if NATIVE_TYPE_OWNERS\n" + candidate + "\n#endif\n" + anchor)


files = {name: verify(TARGET / name, digest) for name, digest in OLD.items()}
for name, digest in NEW.items():
    if (TARGET / name).exists() or (TARGET / name).is_symlink():
        raise ValueError(name)
    files[name] = verify(Path(__file__).resolve().parent / "owners" / name, digest)
if sys.argv[1:] == ["off"]:
    print("unchanged locked archive")
    raise SystemExit(0)
if sys.argv[1:] != ["on"]:
    raise ValueError("expected off or on")

# 声明仅在受控构建属性显式开启时存在。
probe = """    <DefineConstants Condition="'$(CilEntryProbe)' == 'true'">$(DefineConstants);CIL_ENTRY_PROBE</DefineConstants>"""
flag = """    <DefineConstants Condition="'$(NativeTypeOwners)' == 'true'">$(DefineConstants);NATIVE_TYPE_OWNERS</DefineConstants>"""
patch("RyuPy.Runtime.csproj", probe, flag + "\n" + probe)

f = 'PyNativeType.cs'
before(f, '    // 内部真实根身份元数据；不接受公开字符串授权，不改变公开构造ABI。', '''    // 私有构造阶段不写短名表；定义模块的 Lazy 事务提交后外部才可观察该对象。
    internal PyNativeType(Func<object?[], string[], object?[], object?> factory, Func<object?, bool> accepts,
        string module, string name)
    {
        Name = name; Module = module; _factory = factory; _accepts = accepts; _bases = [];
    }

    internal PyPhysicalType? Physical { get; private set; }
    internal void SealPhysical(PyNativeType? parent, params PyOwnerMember[] members)
    {
        if (Physical is not null || _identityBase is not null || _bases.Count != 0 || _factory is null)
            throw new InvalidOperationException("invalid physical type");
        Physical = new PyPhysicalType(this, parent, members, _attributes);
    }
''')
alt(f, '    public bool IsSubclassOf(PyNativeType other) => ReferenceEquals(this, other) || _bases.Contains(other.Name);', '''    public bool IsSubclassOf(PyNativeType other) => ReferenceEquals(this, other)
        || (Physical is { } layout ? layout.Contains(other) : other.Physical is null && _bases.Contains(other.Name));''')
before(f, '        "mro" or "__dict__" or "__flags__" or "__text_signature__" when ReferenceEquals(this, PyOrderedDict.Type)', '''        _ when Physical is { } physical && physical.TryGet(name, null, out var result) => result,''')
alt(f, '    public void SetAttr(string name, object? value) => _attributes[name] = value;', '''    public void SetAttr(string name, object? value)
    {
        if (Physical is not null) throw new InvalidOperationException("physical type is frozen");
        _attributes[name] = value;
    }''')
f = 'PyDateTimeModule.cs'
before(f, '    private static Dictionary<string, object?> BuildAttributes()', '''    internal static PyNativeType CalendarType(bool datetime) =>
        (PyNativeType)Canonical.Value[datetime ? "datetime" : "date"]!;
''')
old=read(f).split('        var time = Type')[0].split('BuildAttributes()\n    {\n')[1].rstrip()
alt(f, old,old.replace(' = Type(', ' = CalendarRoot(').replace(' }, ["date"],',' },'))
old=read(f).split('        date.SetAttr("fromordinal"')[1].split('\n',2)
old='        date.SetAttr("fromordinal"'+old[0]+'\n'+old[1]
patch(f, old,'#if !NATIVE_TYPE_OWNERS\n'+old+'\n#endif')
before(f, '        return new() { ["date"] = date, ["datetime"] = datetime, ["time"] = time, ["timedelta"] = delta, ["timezone"] = zone, ["tzinfo"] = tzinfo, ["MINYEAR"] = 1L, ["MAXYEAR"] = 9999L };', '''        PyDateTimeValue.InstallOwners(date, datetime);''')
before(f, '    private static PyNativeType Type(string name, string[] names, object?[] defaults, int required, Func<object?[], object?> body,', '''    private static PyNativeType CalendarRoot(string name, string[] names, object?[] defaults, int required,
        Func<object?[], object?> body, Func<object?, bool> accepts, string[]? kinds = null)
    {
        var function = PyNativeFunctions.Create(name, names, defaults, required, body, kinds);
        return new((a, k, v) => PyOps.CallValue(function, a, k, v), accepts, "datetime", name);
    }
''')
f = 'PyDateTimeValue.cs'
patch(f, 'public sealed class PyDateTimeValue : PyNativeObject','public sealed partial class PyDateTimeValue : PyNativeObject')
before(f, '        if (PyDateTimeModule.Comparison(name)) return PyDateTimeModule.One(name, other => Compare(name, other));', '''        var actual = PyDateTimeModule.CalendarType(IsDateTime);
        if (name == "__class__") return actual;
        if (actual.Physical!.TryGet(name, this, out var result)) return result;''')
f = 'PyObject.cs'
before(f, '        string name = native.TypeName;', '''        if (native is PyDateTimeValue calendar) return PyDateTimeModule.CalendarType(calendar.IsDateTime);''')
f = 'PyBuiltinTypes.cs'
before(f, '        PyNativeObject native => PyNativeType.LookupByName(native.TypeName)?.IsSubclassOfBuiltin(expected)', '''        PyDateTimeValue calendar => PyDateTimeModule.CalendarType(calendar.IsDateTime).IsSubclassOfBuiltin(expected),''')

f = 'PyNativeType.cs'
alt(f, '    public static PyNativeType? LookupByName(string name) => Types.TryGetValue(name, out var type) ? type : null;', '''    public static PyNativeType? LookupByName(string name) =>
        name is "date" or "datetime" && PyDateTimeModule.CalendarReady
            ? PyDateTimeModule.CalendarType(name == "datetime")
            : Types.TryGetValue(name, out var type) ? type : null;''')
f = 'PyDateTimeModule.cs'
patch(f, '    internal static PyNativeType CalendarType(bool datetime) =>', '''    internal static bool CalendarReady => Canonical.IsValueCreated;
    internal static PyNativeType CalendarType(bool datetime) =>''')
f = 'PyObject.cs'
patch(f, '        return (object?)PyNativeType.LookupByName(name) ?? PyType.Get(native.TypeName);', '''#if NATIVE_TYPE_OWNERS
        // 外部对象仅报告相同短名，不能借此成为已注册布局的实例。
        if (name is "date" or "datetime") return PyType.Get(name);
#endif
        return (object?)PyNativeType.LookupByName(name) ?? PyType.Get(native.TypeName);''')

for name, source in files.items():
    data = source.encode("utf-8")
    (TARGET / name).write_bytes(data)
    print(name, blob(data))
