// 只读实载：不能借同名对象、名义短名或公开入口取得已验证的物理归属。
using RyuPy.Runtime;
using static RyuPy.Runtime.PyObject;

static void Require(bool ok)
{
    if (!ok) throw new InvalidOperationException("physical identity mismatch");
}

static void Unsupported(Action check)
{
    try { check(); }
    catch (PyNotImplementedError) { return; }
    throw new InvalidOperationException("unsupported operation accepted");
}

var exports = PyDateTimeModule.CreateAttributes();
var root = (PyNativeType)exports["date"]!;
var leaf = (PyNativeType)exports["datetime"]!;
var d = root.Invoke([2020L, 1L, 2L], [], []);
var t = leaf.Invoke([2020L, 1L, 2L], [], []);
var impostor = new PyNativeType("date", "datetime", null, _ => false, "datetime");
Require(!leaf.IsSubclassOf(impostor) && !impostor.IsSubclassOf(leaf) && !impostor.IsSubclassOf(root));
Require(ReferenceEquals(TypeOf(d), root) && ReferenceEquals(TypeOf(t), leaf));
exports["date"] = impostor;
Require(ReferenceEquals(PyDateTimeModule.CreateAttributes()["date"], root));
Require(leaf.IsSubclassOf(root));
Require(ReferenceEquals(PyNativeType.LookupByName("date"), root));
Require(!ReferenceEquals(TypeOf(new Fake()), root));
Unsupported(() => GetAttr(root, "__dict__"));
Unsupported(() => GetAttr(leaf, "mro"));
Unsupported(() => PyRuntimeBases.Validate(leaf));
try
{
    var getter = GetAttr(GetAttr(root, "year"), "__get__");
    PyOps.CallValue(getter, [new Fake()], [], []);
    throw new InvalidOperationException("wrong receiver accepted");
}
catch (PyTypeError) { }
Console.WriteLine("verified native physical identity and admission refusals");

if (args is ["--mapping"])
{
    var mapping = PyCollections.CreateAttributes();
    var parent = PyType.Get("dict");
    var owner = (PyNativeType)mapping["defaultdict"]!;
    var value = owner.Invoke([], [], [])!;
    var shadow = new PyNativeType("defaultdict", "collections", null, _ => true, "dict");
    mapping["defaultdict"] = shadow;
    Require(ReferenceEquals(TypeOf(value), owner) &&
        ReferenceEquals(PyNativeType.LookupByName("defaultdict"), owner));
    Require(!shadow.IsSubclassOf(owner) && !owner.IsSubclassOf(shadow));
    Require(ReferenceEquals(GetAttr(owner, "get"), GetAttr(parent, "get")));
    Require(ReferenceEquals(GetAttr(GetAttr(owner, "copy"), "__objclass__"), owner));
    Require((string)GetAttr(GetAttr(value, "get"), "__qualname__")! == "defaultdict.get");
    Require(!ReferenceEquals(TypeOf(new Shadow()), owner));
    Require(!PyOps.Truthy(PyOps.CallBuiltin("isinstance", [new Shadow(), parent], [], [])));
    Unsupported(() => PyRuntimeBases.Validate(owner));
    var counter = PyOps.CallValue(mapping["Counter"], [], [], [])!;
    // Counter 在 CP 可借根方法，此处断言仅限不扩大本次原生支持范围，不算兼容通过。
    foreach (var wrong in new object[] { new Shadow(), counter })
    {
        foreach (Action call in new Action[] {
            () => PyOps.CallMethod(owner, "copy", [wrong], [], []),
            () => PyOps.CallMethod(parent, "copy", [wrong], [], []),
            () => PyOps.CallMethod(parent, "get", [wrong, "x"], [], [])
        })
        {
            try { call(); throw new InvalidOperationException("unauthorized carrier"); }
            catch (PyTypeError) { }
        }
    }
    Console.WriteLine("verified mapping ownership and scope refusals");
}

sealed class Shadow : PyNativeObject
{
    public override string TypeName => "defaultdict";
    public override object? GetAttr(string name) => throw new InvalidOperationException("unexpected callback");
}

sealed class Fake : PyNativeObject
{
    public override string TypeName => "date";
    public override object? GetAttr(string name) => throw new InvalidOperationException("unexpected callback");
}
