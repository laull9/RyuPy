// 普通类短名不是驻留内建类型对象的身份；保留已有真实载体和tuple顺序。
namespace RyuPy.Runtime.Tests;

public sealed class PyBuiltinTypeIdentityTests
{
    private static object? Instance(object? value, object target) =>
        PyOps.CallBuiltin("isinstance", [value, target], [], []);

    [Theory]
    [InlineData("float")]
    [InlineData("list")]
    [InlineData("dict")]
    [InlineData("str")]
    [InlineData("tuple")]
    [InlineData("range")]
    [InlineData("set")]
    [InlineData("frozenset")]
    [InlineData("bytes")]
    [InlineData("bytearray")]
    [InlineData("int")]
    [InlineData("bool")]
    [InlineData("complex")]
    [InlineData("slice")]
    [InlineData("type")]
    [InlineData("function")]
    [InlineData("method")]
    [InlineData("module")]
    [InlineData("dict_keys")]
    [InlineData("dict_values")]
    [InlineData("dict_items")]
    [InlineData("list_iterator")]
    public void OrdinarySameNameDoesNotMatchBuiltinType(string name)
    {
        var root = PyType.Get(name);
        var fake = (PyClass)PyOps.MakeClass(name, [], null);
        var unrelated = (PyClass)PyOps.MakeClass(name, [], null);
        PyOps.FinalizeOrdinaryClass(fake);
        PyOps.FinalizeOrdinaryClass(unrelated);
        var value = PyOps.CallValue(fake, [], [], []);
        Assert.Same(fake, PyObject.TypeOf(value));
        Assert.Equal(true, Instance(value, fake));
        Assert.Equal(false, Instance(value, unrelated));
        Assert.Equal(false, Instance(value, root));
        Assert.Equal(false, PyOps.CallBuiltin("issubclass", [fake, root], [], []));
        Assert.Equal(true, Instance(value, PyBaseObject.Type));
        Assert.Throws<PyTypeError>(() => Instance(value, new PyTuple([root, 0L])));
        Assert.Equal(true, Instance(value, new PyTuple([fake, 0L])));
    }
}
