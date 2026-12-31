using System.Numerics;
using RyuPy.Runtime;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyPrimitiveIntegerBitMembersTests
{
    private static object? Attr(object? value, string name) => PyObject.GetAttr(value, name);
    private static object? Call(object? f, params object?[] args) => PyOps.CallValue(f, args, [], []);
    private static object? Kw(object? f, params object?[] args) => PyOps.CallValue(f, args, ["extra"], [1L]);

    [Fact]
    public void MagnitudeAndCanonicalBoundOrRootMethods()
    {
        var root = PyOps.TypeObject("int");
        var boolean = PyOps.TypeObject("bool");
        foreach (var (value, length, count) in new (object, long, long)[]
        {
            (0L, 0, 0), (1L, 1, 1), (-1L, 1, 1), (13L, 4, 3), (-13L, 4, 3),
            (int.MinValue, 32, 1), (int.MaxValue, 31, 31),
            (long.MinValue, 64, 1), (long.MaxValue, 63, 63),
            (BigInteger.One << 63, 64, 1), (-(BigInteger.One << 63) - 1, 64, 2),
            ((BigInteger.One << 256) | (BigInteger.One << 128) | 1, 257, 3),
            (-((BigInteger.One << 256) | (BigInteger.One << 128) | 1), 257, 3),
            ((BigInteger.One << 257) - 1, 257, 257), (-((BigInteger.One << 257) - 1), 257, 257),
            (false, 0, 0), (true, 1, 1),
        })
        {
            foreach (var (name, expected) in new[] { ("bit_length", length), ("bit_count", count) })
            {
                object descriptor = Attr(root, name)!;
                object bound = Attr(value, name)!;
                object get = Attr(descriptor, "__get__")!;
                Assert.Same(descriptor, Attr(root, name));
                Assert.Same(descriptor, Attr(boolean, name));
                Assert.Same(root, Attr(descriptor, "__objclass__"));
                Assert.Same(PyType.Get("method_descriptor"), PyObject.TypeOf(descriptor));
                Assert.Equal(name, Attr(descriptor, "__name__"));
                Assert.Equal("int." + name, Attr(descriptor, "__qualname__"));
                Assert.Same(descriptor, Call(get, PyNone.Instance, root));
                Assert.Same(value, Attr(bound, "__self__"));
                Assert.Equal(name, Attr(bound, "__name__"));
                Assert.Equal(expected, Assert.IsType<long>(Call(bound)));
                Assert.Equal(expected, Assert.IsType<long>(Call(descriptor, value)));
                Assert.Equal(expected, Assert.IsType<long>(Call(Call(get, value, root))));
                Assert.Equal(expected, Assert.IsType<long>(PyOps.CallMethod(value, name, [], [], [])));
                Assert.Equal(expected, Assert.IsType<long>(PyOps.CallMethod(root, name, [value], [], [])));
                Assert.Equal(expected, Assert.IsType<long>(Call(PyOps.PrepareMethod(value, name))));
                Assert.Equal(expected, Assert.IsType<long>(Call(PyOps.PrepareMethod(root, name), value)));
            }
        }
    }

    [Fact]
    public void ExactIntegerOnlyAndExistingDescriptorErrors()
    {
        var root = PyOps.TypeObject("int");
        var fake = new PyInstance(new PyClass("int"));
        foreach (string name in new[] { "bit_length", "bit_count" })
        {
            object method = Attr(root, name)!;
            object bound = Attr(7L, name)!;
            object get = Attr(method, "__get__")!;
            Assert.Throws<PyAttributeError>(() => Attr(PyOps.TypeObject("float"), name));
            Assert.Throws<PyAttributeError>(() => Attr(1.0, name));
            Assert.Throws<PyAttributeError>(() => Attr(fake, name));
            Assert.Throws<PyTypeError>(() => Call(method));
            Assert.Throws<PyTypeError>(() => Call(method, 1.0));
            Assert.Throws<PyTypeError>(() => Call(method, fake));
            Assert.Throws<PyTypeError>(() => Call(get, 1.0, root));
            Assert.Throws<PyTypeError>(() => Call(get, PyNone.Instance, PyNone.Instance));
            Assert.Equal($"descriptor '{name}' for 'int' objects doesn't apply to a 'float' object",
                Assert.Throws<PyTypeError>(() => Kw(method, 1.0)).Message);
            Assert.Equal($"int.{name}() takes no arguments (1 given)",
                Assert.Throws<PyTypeError>(() => Call(method, 1L, 2L)).Message);
            Assert.Equal($"int.{name}() takes no keyword arguments",
                Assert.Throws<PyTypeError>(() => Kw(method, 1L)).Message);
            Assert.Equal($"int.{name}() takes no arguments (1 given)",
                Assert.Throws<PyTypeError>(() => Call(bound, 2L)).Message);
            Assert.Equal($"int.{name}() takes no keyword arguments",
                Assert.Throws<PyTypeError>(() => Kw(bound)).Message);
            Assert.Throws<PyNotImplementedError>(() => new PyClass("Other").SetAttr("alias", method));
        }
    }
}
