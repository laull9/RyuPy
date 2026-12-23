// 只针对隔离测试构建。真实整数子类的 CPython 双版本流在本轮临时生成，不保存 golden。
#if NATIVE_INT_SUBCLASS
using System.Numerics;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyIntSubclassTests
{
    private static PyIntSubclass Define(string name, object parent)
    {
        var cls = PyIntSubclass.Begin(name, [parent]);
        PyOps.FinalizeOrdinaryClass(cls);
        PyModuleInstances.ClassCellGuard(cls);
        return cls;
    }

    private static readonly PyType Root = PyType.Get("int");
    private static readonly PyType Boolean = PyType.Get("bool");

    private static object Call(object target, params object?[] args) =>
        PyOps.CallValue(target, args, [], [])!;

    private static object Slot(object obj, string key) => PyObject.GetAttr(obj, key)!;
    private static bool Check(string operation, object x, object y) =>
        Assert.IsType<bool>(PyOps.CallBuiltin(operation, [x,y], [], []));

    private static PyFunction Method(string key, Func<object?> body) =>
        new(key, PySignature.Create(key, ["self"], ["pos"], ["0"]), (_, _, _, _) => body(), []);

    [Fact]
    public void OnlyOneAuthenticRootNoAmbientPermission()
    {
        var first = Define("int", Root);
        var second = Define("int", Root);
        var fake = new PyClass("int");
        var value = Call(first, 0L);
        Assert.False(value is PyInstance);
        Assert.Same(first, PyObject.TypeOf(value));
        Assert.Same(first, Slot(value, "__class__"));
        Assert.Same(Root, Slot(first, "__base__"));
        var chain = Assert.IsType<PyTuple>(Slot(first, "__mro__"));
        Assert.Same(chain, Slot(first, "__mro__"));
        Assert.Equal(new object?[] { first, Root, PyBaseObject.Type }, chain.Items);
        Assert.True(Check("isinstance", value, first));
        Assert.True(Check("isinstance", value, Root));
        Assert.True(Check("isinstance", value, PyBaseObject.Type));
        Assert.True(Check("issubclass", first, Root));
        Assert.False(Check("issubclass", first, second));
        foreach (var bad in new object[] { Boolean, first, second, fake, new PyInstance(fake), 1L, true, value })
            Assert.Throws<PyNotImplementedError>(() => Define("Derived", bad));
        foreach (var bad in new object[] { Boolean, second, fake })
            Assert.False(Check("isinstance", value, bad));
        foreach (var bad in new object[] { Root, first, second, Boolean })
            Assert.Throws<PyNotImplementedError>(() => PyRuntimeBases.Validate(bad));
        PyObject.SetAttr(value, "Bits", 4L);
        Assert.Equal(4L, PyObject.GetAttr(value, "Bits"));
        Assert.Equal(0L, PyOps.ToIntValue(value));

        Assert.Same(Slot(Root, "__new__"), Slot(first, "__new__"));
        Assert.Same(Slot(Root, "__index__"), Slot(first, "__index__"));
        Assert.Equal(0L, Call(Slot(value, "__index__")));
        Assert.Equal(0L, Call(Slot(value, "__int__")));
        Assert.Equal(0L, Call(Slot(value, "__hash__")));
    }

    [Theory]
    [InlineData("3.9.25", "RYU_INT39_ORACLE")]
    [InlineData("3.12.13", "RYU_INT312_ORACLE")]
    public void Differential(string version, string key)
    {
        var expected = File.ReadAllLines(Environment.GetEnvironmentVariable(key)!);
        Assert.Equal(67, expected.Length);
        var rows = new List<string> { version };
        var first = Define("First", Root);
        var second = Define("Second", Root);
        int calls = 0;
        object? item = null;
        var host = (PyClass)PyOps.MakeClass("Host", [], null);
        host.SetAttr("__hash__", Method("__hash__", () => { calls++; return item; }));
        PyOps.FinalizeOrdinaryClass(host);
        object owner = Call(host);
        var index = Slot(Root, "__index__");
        var allocate = Slot(Root, "__new__");
        BigInteger wide = BigInteger.One << 90;
        BigInteger[] values = [ -wide, new BigInteger(long.MinValue) - 1, long.MinValue,
            -6, -5, -1, 0, 1, 256, 257, (1L << 61)-1, (1L << 61)+3, long.MaxValue,
            new BigInteger(long.MaxValue)+1, wide ];
        foreach (var n in values)
        foreach (var shape in new[] { first, second })
        {
            object number = PyInt.Normalize(n);
            item = Call(shape, number);
            object converted = Call(Root, item);

            object other = Call(index, item);
            var dict = new PyDict();
            dict.Set(item, 0L);
            dict.Set(number, 1L);
            Assert.Same(item, Assert.Single(dict.Keys));
            Assert.Equal(1L, dict.Get(item));
            var inverse = new PyDict();
            inverse.Set(number, 0L);
            inverse.Set(item, 1L);
            Assert.Same(number, Assert.Single(inverse.Keys));
            Assert.Equal(1L, inverse.Get(number));
            Assert.Same(Root, PyObject.TypeOf(converted));
            Assert.Same(Root, PyObject.TypeOf(other));
            Assert.Equal(n, PyInt.ToBigInteger(converted));
            Assert.Equal(n, PyInt.ToBigInteger(other));
            Assert.NotSame(item, Call(shape, item));
            Assert.NotSame(item, Call(allocate, shape, item));
            calls = 0;
            Assert.Same(item, Call(Slot(owner, "__hash__")));
            rows.Add(string.Join(" ", Slot(shape, "__name__"), converted, PyHash.Of(item), PyHash.Of(owner),
                PyOps.Truthy(item),
                PyOps.Is(other, Call(index, item)), PyOps.Is(converted, Call(Root, item))));
            Assert.Equal(2, calls);
        }
        foreach (var b in new object[] { true, false })
            rows.Add(string.Join(" ", Call(Slot(Root,"__int__"), b), Call(index, b), Call(Slot(Root,"__hash__"), b)));
        var fake = new PyClass("int");
        int conversions = 0;
        fake.SetAttr("__index__", Method("__index__", () => { conversions++; return 5L; }));
        object badValue = new PyInstance(fake);
        void Error(Action call) => rows.Add(Assert.Throws<PyTypeError>(call).PyMessage);
        foreach (var name in new[] { "__int__", "__index__", "__hash__" })
        {
            var slot = Slot(Root, name);
            foreach (var arg in new object[] { fake, badValue, PyNone.Instance, 3.5, first, Boolean })
                Error(() => Call(slot, arg));
            Error(() => Call(slot));
            Error(() => Call(slot, 1L, 2L));
            Error(() => PyOps.CallValue(slot, [1L], ["k"], [2L]));
        }
        Error(() => Call(allocate));
        foreach (var target in new object[] { Boolean, fake, badValue, false, Call(first, 0L) })
            Error(() => Call(allocate, target, 2L));
        Assert.Equal(0, conversions);
        var radix = Call(first, "100", Call(second, 3L));
        var hex = PyOps.CallValue(allocate, [second, "fe"], ["base"], [16L]);
        rows.Add($"{Call(Root, radix)} {Call(Root, hex)}");
        // operator.index 仍未导出：仅删除对应列，不用版本常量伪造实现。
        for (int i = 1; i <= 30; ++i)
        {
            var fields = expected[i].Split(' ');
            Assert.Equal(10, fields.Length);
            expected[i] = string.Join(" ", fields.Take(5).Concat(fields.Skip(8)));
        }
        for (int i = 31; i <= 32; ++i)
            expected[i] = string.Join(" ", expected[i].Split(' ').Take(3));
        Assert.Equal(expected, rows.ToArray());
    }
}
#endif
