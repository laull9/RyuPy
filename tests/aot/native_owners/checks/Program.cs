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

sealed class Fake : PyNativeObject
{
    public override string TypeName => "date";
    public override object? GetAttr(string name) => throw new InvalidOperationException("unexpected callback");
}
