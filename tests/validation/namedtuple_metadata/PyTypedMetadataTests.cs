// 仅 typed NamedTuple 数据描述符；不添加字段、不进入任何协议表。
using System;
using RyuPy.Runtime;
using Xunit;
using static RyuPy.Runtime.Tests.PyTypingNamedTupleDefinitionTests;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyTypedMetadataTests
{
    private static PyClass Start()
    {
        var cls = Begin("Record");
        Annotations(cls).Set("token", PyType.Get("int"));
        return cls;
    }

    [Fact]
    public void ColdPublicationAndClassReadsKeepTheDescriptorAndLiveGetter()
    {
        Supported(() =>
        {
            foreach (string name in new[] { "__version__", "__author__" })
            {
                var cls = Start();
                var failure = new PyValueError("third");
                object? seen = null;
                int calls = 0;
                var getter = PyNativeFunctions.Create("alias", ["self"], [null], 1, args =>
                {
                    seen = args[0];
                    if (++calls == 3) throw failure;
                    return Get(seen, "token");
                });
                var descriptor = new PyProperty(getter);
                cls.SetAttr(name, descriptor);
                PyOps.FinalizeOrdinaryClass(cls);
                object one = cls.Invoke([1L], [], [])!;
                object two = cls.Invoke([2L], [], [])!;
                Assert.Same(descriptor, Get(cls, name));
                Assert.Same(getter, Get(descriptor, "fget"));
                Assert.Equal(0, calls);
                Assert.Equal(1L, Get(one, name));
                Assert.Same(one, seen);
                Assert.Equal(2L, Get(two, name));
                Assert.Same(two, seen);
                Assert.Same(failure, Assert.Throws<PyValueError>(() => Get(one, name)));
                Assert.Same(one, seen);
                Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(one, name, 2L));
                Assert.Throws<PyAttributeError>(() => PyObject.DelAttr(one, name));
                Assert.Throws<PyNotImplementedError>(() => cls.SetAttr(name, 3L));
                Assert.Throws<PyNotImplementedError>(() => cls.DeleteAttr(name));
                Assert.Throws<PyNotImplementedError>(() => PyOps.MakeClass("Child", [cls], null));
                Assert.Same(descriptor, Get(cls, name));
                Assert.Equal(3, calls);
                Assert.Equal(1L, Get(one, name));
                Assert.Equal(4, calls);
            }
        });
    }

    [Fact]
    public void CannotSmuggleDescriptorsOrUpgradeReservedMembers()
    {
        Supported(() =>
        {
            var fn = PyNativeFunctions.Create("never", ["self"], [null], 1,
                _ => throw new Exception("must not call"));
            var withSuper = new PyFunction(fn.Name, fn.Signature, fn.Body, fn.Defaults, usesSuper: true);
            var fake = new PyClass("property");
            fake.SetAttr("__get__", fn);
            PyOps.FinalizeOrdinaryClass(fake);
            object disguised = fake.Invoke([], [], [])!;
            foreach (string name in new[] { "__version__", "__author__" })
                foreach (object member in new object[] { "version", fn, new PyStaticMethod(fn),
                    new PyClassMethod(fn), disguised, new PyProperty(disguised), new PyProperty(null),
                    new PyProperty(withSuper), new PyProperty(fn, fn), new PyProperty(fn, null, fn) })
                    Reject(name, member);
            foreach (string name in new[] { "__class__", "__dict__", "__classcell__", "__getattribute__",
                "__getattr__", "__setattr__", "__get__", "__set_name__", "__init_subclass__",
                "__getstate__", "__setstate__", "__reduce__", "__reduce_ex__", "__getnewargs_ex__",
                "__match_args__", "__other__", "__license__", "__VERSION__" })
                Reject(name, new PyProperty(fn));
            foreach (string name in new[] { "__init__", "__new__", "__slots__", "__getnewargs__",
                "_fields", "_field_defaults", "_make", "_asdict", "_replace", "_source" })
            {
                var cls = Start();
                cls.SetAttr(name, new PyProperty(fn));
                Assert.Equal("Cannot overwrite NamedTuple attribute " + name,
                    Assert.Throws<PyAttributeError>(() => PyOps.FinalizeOrdinaryClass(cls)).Message);
                Assert.Throws<PyNotImplementedError>(() => cls.Invoke([1L], [], []));
            }
        });

        static void Reject(string name, object value)
        {
            var cls = Start();
            cls.SetAttr(name, value);
            Assert.Equal("NamedTuple class slot " + name + " is not supported",
                Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(cls)).Message);
            Assert.Throws<PyNotImplementedError>(() => cls.Invoke([1L], [], []));
        }
    }
}
