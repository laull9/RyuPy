"""在已校验的日期实验归档上添加第二个受限家族；不修改产品工作树。"""
import hashlib
import os
from pathlib import Path

ROOT = Path(os.environ["RUNNER_TEMP"]).resolve() / "source"
if Path.cwd().resolve() != ROOT or (ROOT / ".git").exists() or ROOT.is_symlink():
    raise RuntimeError("requires staged source archive")
TARGET = ROOT / "runtime/RyuPy.Runtime"
BLOBS = {
    "PyBuiltinTypes.cs": ("841fed7fe67e98299d2776126a37d3ab5e51b2c4", "db62dace9e86e8f68c375ae849a863d27eec8ea3"),
    "PyCollections.cs": ("6cf7cf5c412127d0486ab94a900f3c0089c72d45", "27674d31fa44d98bbe6637e7b2a1cb7a93269f89"),
    "PyDateTimeModule.cs": ("5e988b86188e8a8b4babd39aee49f0a4d4ce0565", "158f47af19c111ed154e130fa081052fc881d2d4"),
    "PyDateTimeOwners.cs": ("1a8791005ddc3b1992bbca391356be2908f23825", "075b6753915d70e3e79c2664b36acc01a6cd1176"),
    "PyDefaultDict.cs": ("b8c08675c9b134e9f2514c984db6e0a3ba136591", "b75098cadc002f3bed86c39bf3d5b6eabd53e6c6"),
    "PyDictDescriptors.cs": ("647363eca5f25c3093f65840abecf21fead31b80", "be66faca644b86e7f1e3e463ecb7b2a5aec9306e"),
    "PyDictRootMethods.cs": ("74730e39582e321cdbd43ec0f2ec9b84f98a3bd0", "5b73425f10f004e744aa75109f533bbb171c5fcd"),
    "PyNativeType.cs": ("82bf7233dadada304e2bbfbffd63964b224fb31d", "2b808609b20b8f7e65c3509874e06dfa98897294"),
    "PyObject.cs": ("c12edaabebb735a14f4dda288b2f21d81cd00b1f", "2f53c0fe238ace1cd0730c21783e429bfb6a3d83"),
    "PyPhysicalType.cs": ("2d8769a021b09ba7812d192242a4bc5ec00ea5ab", "05bcaff5e78515c5fda2a376f2050138f4b3ff53"),
}


def blob(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


files = {}
for name, (before, _) in BLOBS.items():
    path = TARGET / name
    data = path.read_bytes()
    if path.is_symlink() or blob(data) != before:
        raise ValueError(("unstaged input", name, blob(data)))
    files[name] = data.decode("utf-8")


def sub(stem, old, new):
    name = stem + ".cs"
    if files[name].count(old) != 1:
        raise ValueError(("invalid anchor", name))
    files[name] = files[name].replace(old, new)


N="PyNativeType"
P="PyPhysicalType"
sub(N,"internal void SealPhysical(PyNativeType? parent,", "internal void SealPhysical(object? parent,")
sub(N,'''        name is "date" or "datetime" && PyDateTimeModule.CalendarReady
            ? PyDateTimeModule.CalendarType(name == "datetime")
            : Types.TryGetValue(name, out var type) ? type : null;''','''        PyPhysicalType.Find(name) ?? (Types.TryGetValue(name, out var type) ? type : null);''')
sub(N,'    public bool IsSubclassOfBuiltin(string name) => name == "object" || _bases.Contains(name);','''#if NATIVE_TYPE_OWNERS
    public bool IsSubclassOfBuiltin(string name) => name == "object" ||
        (Physical is { } layout ? layout.ContainsBuiltin(name) : _bases.Contains(name));
#else
    public bool IsSubclassOfBuiltin(string name) => name == "object" || _bases.Contains(name);
#endif''')
sub(P,'internal sealed class PyPhysicalType\n{','''internal interface IPyPhysicalCarrier
{
    PyNativeType PhysicalOwner { get; }
}

internal sealed class PyPhysicalType
{
    // 此处仅服务旧 LookupByName API。载体身份来自程序集内封闭协议，不由短名授权。
    private static readonly object PublishLock = new();
    private static volatile Dictionary<string, PyNativeType> Published = new(StringComparer.Ordinal);
    internal static PyNativeType? Find(string name) => Published.GetValueOrDefault(name);

    internal static void Publish(params PyNativeType[] family)
    {
        lock (PublishLock)
        {
            var next = new Dictionary<string, PyNativeType>(Published, StringComparer.Ordinal);
            foreach (var type in family)
                if (type.Physical is null || !next.TryAdd(type.Name, type))
                    throw new InvalidOperationException("native physical owner publication mismatch");
            Published = next;
        }
    }

    private readonly PyType? _builtin;''')
sub(P,'PyPhysicalType(PyNativeType type, PyNativeType? parent','PyPhysicalType(PyNativeType type, object? parent')
sub(P,'''        _parent = parent is null ? null : parent.Physical ?? throw new InvalidOperationException("unsealed parent");
        if (_parent?.Contains(type) == true) throw new InvalidOperationException("cyclic physical type");
        _bases = new PyTuple([(object?)parent ?? PyBaseObject.Type]);
        _mro = new PyTuple(_parent is null ? [type, PyBaseObject.Type] : [type, .. _parent._mro.Items]);''','''        if (parent is PyNativeType native)
            _parent = native.Physical ?? throw new InvalidOperationException("unsealed parent");
        else if (parent is not null && !ReferenceEquals(parent, PyType.Get("dict")))
            throw new InvalidOperationException("unregistered builtin parent");
        if (_parent?.Contains(type) == true) throw new InvalidOperationException("cyclic physical type");
        _builtin = _parent?._builtin ?? parent as PyType;
        _bases = new PyTuple([parent ?? PyBaseObject.Type]);
        _mro = new PyTuple(_parent is not null ? [type, .. _parent._mro.Items]
            : _builtin is null ? [type, PyBaseObject.Type] : [type, _builtin, PyBaseObject.Type]);''')
sub(P,'    internal bool Contains(PyNativeType candidate)','''    internal bool ContainsBuiltin(string name) => _builtin is not null && _builtin.Name == name;
    internal bool Contains(PyNativeType candidate)''')
sub(P,'''        result = null;
        return false;''','''        // terminal dict 只暴露这一条已认证根描述符，复用同一原始对象及绑定实现。
        if (_builtin is not null && name == "get")
        {
            result = instance is null ? PyDictDescriptors.Unbound(name) : PyDictDescriptors.Bind(instance, name);
            return true;
        }
        result = null;
        return false;''')
sub("PyObject",'        if (native is PyDateTimeValue calendar) return PyDateTimeModule.CalendarType(calendar.IsDateTime);','        if (native is IPyPhysicalCarrier carrier) return carrier.PhysicalOwner;')
sub("PyObject",'''        if (name is "date" or "datetime") return PyType.Get(name);
#endif
        return (object?)PyNativeType.LookupByName(name) ?? PyType.Get(native.TypeName);''','''        var known = PyNativeType.LookupByName(name);
        return known is { Physical: null } ? known : PyType.Get(name);
#else
        return (object?)PyNativeType.LookupByName(name) ?? PyType.Get(native.TypeName);
#endif''')
sub("PyBuiltinTypes",'''        IPyNativeMapping => expected is "dict" or "object",
#if NATIVE_TYPE_OWNERS
        PyDateTimeValue calendar => PyDateTimeModule.CalendarType(calendar.IsDateTime).IsSubclassOfBuiltin(expected),
#endif''','''#if NATIVE_TYPE_OWNERS
        IPyPhysicalCarrier carrier => carrier.PhysicalOwner.IsSubclassOfBuiltin(expected),
#endif
        IPyNativeMapping => expected is "dict" or "object",
#if NATIVE_TYPE_OWNERS
        PyNativeObject candidate when PyPhysicalType.Find(candidate.TypeName) is not null => false,
#endif''')
sub("PyDateTimeModule",'    internal static bool CalendarReady => Canonical.IsValueCreated;\n','')
sub("PyDateTimeModule",'        PyDateTimeValue.InstallOwners(date, datetime);','''        PyDateTimeValue.InstallOwners(date, datetime);
        PyPhysicalType.Publish(date, datetime);''')
sub("PyDateTimeOwners",'''public sealed partial class PyDateTimeValue
{''','''public sealed partial class PyDateTimeValue : IPyPhysicalCarrier
{
    PyNativeType IPyPhysicalCarrier.PhysicalOwner => PyDateTimeModule.CalendarType(IsDateTime);''')
sub("PyCollections",'''    private static Dictionary<string, object?> Build()''','''#if NATIVE_TYPE_OWNERS
    private static readonly Lazy<PyNativeType> Defaults = new(() =>
    {
        var type = new PyNativeType(DefaultDict, value => value is PyDefaultDict, "collections", "defaultdict");
        type.SealPhysical(PyType.Get("dict"), new PyOwnerMethod(type, "copy", PyDefaultDict.CopyLeaf));
        PyPhysicalType.Publish(type);
        return type;
    });
    internal static PyNativeType DefaultType => Defaults.Value;
#endif
    private static Dictionary<string, object?> Build()''')
a='        var defaults = new PyNativeType("defaultdict", "collections", DefaultDict, value => value is PyDefaultDict, "dict");'
sub("PyCollections",a,'#if NATIVE_TYPE_OWNERS\n        var defaults = DefaultType;\n#else\n'+a+'\n#endif')
sub("PyDefaultDict",'''public sealed class PyDefaultDict : PyCollectionsMapping
{''','''public sealed class PyDefaultDict : PyCollectionsMapping
#if NATIVE_TYPE_OWNERS
    , IPyPhysicalCarrier
#endif
{
#if NATIVE_TYPE_OWNERS
    PyNativeType IPyPhysicalCarrier.PhysicalOwner => PyCollections.DefaultType;
    internal static object CopyLeaf(object receiver, object?[] args, string[] names, object?[] values)
    {
        if (args.Length != 0 || names.Length != 0)
            throw new PyTypeError("defaultdict.copy() takes no arguments");
        return ((PyDefaultDict)receiver).Copy();
    }
#endif''')
a='    public override object? GetAttr(string name) => name == "default_factory" ? _factory ?? PyNone.Instance : base.GetAttr(name);'
sub("PyDefaultDict",a,'''#if NATIVE_TYPE_OWNERS
    public override object? GetAttr(string name)
    {
        var type = PyCollections.DefaultType;
        if (type.Physical!.TryGet(name, this, out var member)) return member;
        return name == "default_factory" ? _factory ?? PyNone.Instance : base.GetAttr(name);
    }
#else
'''+a+'\n#endif')
a='            "__name__" => name, "__qualname__" => Owner + "." + name,'
sub("PyDictDescriptors",a,'''#if NATIVE_TYPE_OWNERS
            "__qualname__" when receiver is PyDefaultDict && name == "get" =>
                PyCollections.DefaultType.Name + "." + name,
#endif
'''+a)
a='            if (self is PyOrderedDict ordered)'
sub("PyDictDescriptors",a,'''#if NATIVE_TYPE_OWNERS
            // 不给 IPyNativeMapping、Counter 或同名代理授权，也不更改 DictC3。
            if (self is PyDefaultDict defaults && name is "get" or "copy")
                return PyDictRootMethods.Invoke(defaults, name, receiver is null ? args[1..] : args, names, values);
#endif
'''+a)
a='        PyDict raw = PyDictLayout.RequireRaw(self);'
sub("PyDictRootMethods",a,'''#if NATIVE_TYPE_OWNERS
        // 原始 dict.get 直接查询，不走缺键工厂；仅根 copy 进入原有标量限制。
        if (self is PyDefaultDict defaults)
        {
            if (name == "get") return defaults.Dictionary.GetOrDefault(args[0],
                args.Length == 2 ? args[1] : PyNone.Instance);
            if (name == "copy") self = defaults.Dictionary;
        }
#endif
'''+a)

for name, (_, expected) in BLOBS.items():
    data = files[name].encode("utf-8")
    if blob(data) != expected:
        raise ValueError(("unexpected result", name, blob(data)))
    (TARGET / name).write_bytes(data)
    print(name, expected)
