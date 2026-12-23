// 仅 typed NamedTuple 的两个显示槽；不开放通用 dunder、动态成员或自定义布局。
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using RyuPy.Runtime;
using Xunit;
using static RyuPy.Runtime.Tests.PyTypingNamedTupleDefinitionTests;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyTypedDisplayTests
{
    private static PyFunction Method(string name, Func<object?, object?> body) =>
        PyNativeFunctions.Create(name, ["self"], [null], 1, args => body(args[0]));

    private static PyClass Start()
    {
        var cls = Begin("Row");
        Annotations(cls).Set("x", PyType.Get("int"));
        return cls;
    }

    private static object? Builtin(string name, object value) => PyOps.CallBuiltin(name, [value], [], []);
    private static object Finish(PyClass cls)
    {
        PyOps.FinalizeOrdinaryClass(cls);
        return cls.Invoke([17L], [], [])!;
    }

    [Fact]
    public void BindingUsesRealTypeAndReceiverWithoutChangingFieldOrDefaultHelper()
    {
        Supported(() =>
        {
            PyClass cls = Start();
            var log = new List<string>();
            var text = Method("alias", self => { log.Add("text"); return "T" + Get(self, "x"); });
            var display = Method("__repr__", self => { log.Add("repr"); return "R" + Get(self, "x"); });
            cls.SetAttr("__str__", text);
            cls.SetAttr("__repr__", display);
            object row = Finish(cls);
            Assert.Empty(log);
            Assert.Same(cls, PyObject.TypeOf(row));
            Assert.Same(PyType.Get("tuple"), Get(cls, "__base__"));
            Assert.Same(Root, ((PyTuple)Get(cls, "__orig_bases__")!).Items[0]);
            Assert.Same(text, Get(cls, "__str__"));
            PyBoundMethod saved = Assert.IsType<PyBoundMethod>(Get(row, "__repr__"));
            Assert.Same(row, saved.Self);
            Assert.Same(cls, saved.Owner);
            Assert.Same(display, saved.Target);
            Assert.Equal("T17", Builtin("str", row));
            Assert.Equal("R17", Builtin("repr", row));
            Assert.Equal("[R17]", PyRepr.Repr(new PyList([row])));
            Assert.Equal("R17", Call(Get(PyBaseObject.Type, "__str__"), row));
            Assert.Equal("T17", Builtin("format", row));
            Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(row, "__repr__", text));
            Assert.Throws<PyNotImplementedError>(() => cls.SetAttr("__str__", display));
            Assert.Throws<PyNotImplementedError>(() => cls.DeleteAttr("__repr__"));
            Assert.Equal("R17", Call(saved));
            Assert.Equal(new[] { "text", "repr", "repr", "repr", "text", "repr" }, log);
            PyClass sibling = Start();
            sibling.SetAttr("__str__", text);
            object other = Finish(sibling);
            Assert.Equal("T17", PyRepr.Str(other));
            Assert.Equal("Row(x=17)", PyRepr.Repr(other));
            Assert.Equal("Row(x=17)", Call(Get(other, "__repr__")));
        });
    }

    [Fact]
    public void ReprAloneUsesObjectStrButErrorBelongsToOuterConversion()
    {
        Supported(() =>
        {
            var cls = Start();
            int calls = 0;
            cls.SetAttr("__repr__", Method("__repr__", _ => { calls++; return 11L; }));
            object value = Finish(cls);
            Assert.Same(Get(PyBaseObject.Type, "__str__"), Get(cls, "__str__"));
            object? bound = Get(value, "__str__");
            Assert.Same(PyBaseObject.Type, Get(bound, "__objclass__"));
            Assert.Same(value, Get(bound, "__self__"));
            Assert.Equal(11L, Call(bound));
            Assert.Equal(11L, Call(Get(value, "__repr__")));
            Assert.Equal(11L, Call(Get(cls, "__str__"), value));
            Assert.Equal("__repr__ returned non-string (type int)",
                Assert.Throws<PyTypeError>(() => Builtin("repr", value)).Message);
            Assert.Equal("__str__ returned non-string (type int)",
                Assert.Throws<PyTypeError>(() => Builtin("str", value)).Message);
            Assert.Equal("__str__ returned non-string (type int)",
                Assert.Throws<PyTypeError>(() => Builtin("format", value)).Message);
            Assert.Equal(6, calls);
        });
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void PublicConversionPreservesStringIdentityInternalTextNeverReenters(bool hasStr)
    {
        Supported(() =>
        {
            var text = (PyClass)PyOps.MakeClass("Text", [PyType.Get("str")], null);
            PyOps.FinalizeOrdinaryClass(text);
            object result = text.Invoke(["原样"], [], [])!;
            text.SetAttr("__str__", Method("again", _ => throw new Exception("second conversion")));
            PyClass cls = Start();
            int calls = 0;
            PyFunction slot = Method("slot", _ => { calls++; return result; });
            if (hasStr) cls.SetAttr("__str__", slot);
            cls.SetAttr("__repr__", slot);
            object value = Finish(cls);
            Assert.Same(result, Builtin("str", value));
            Assert.Same(result, Builtin("repr", value));
            Assert.Same(result, Builtin("format", value));
            Assert.Equal("原样", PyRepr.Str(value));
            Assert.Equal("原样", PyRepr.Repr(value));
            Assert.Equal("[原样]", PyRepr.Repr(new PyList([value])));
            using var bytes = new MemoryStream();
            using var writer = new StreamWriter(bytes, new UTF8Encoding(false));
            var output = new PyStandardStream("<stdout>", null, writer);
            Builtins.WriteObject(output, value);
            Builtins.WriteNewline(output);
            PyOps.CallBuiltin("print", [value], ["file"], [output]);
            writer.Flush();
            Assert.Equal(Encoding.UTF8.GetBytes("原样" + Environment.NewLine + "原样" + Environment.NewLine),
                bytes.ToArray());
            Assert.Equal(8, calls);
        });
    }

    [Fact]
    public void RaisingAndBadSlotsAreNotRetriedOrConfusedWithFallback()
    {
        Supported(() =>
        {
            var error = new PyValueError("marker");
            PyClass cls = Start();
            int calls = 0;
            cls.SetAttr("__repr__", Method("raise", _ => { calls++; throw error; }));
            cls.SetAttr("__str__", Method("other", _ => PyNone.Instance));
            object value = Finish(cls);
            Assert.Equal("__str__ returned non-string (type NoneType)",
                Assert.Throws<PyTypeError>(() => Builtin("str", value)).Message);
            Assert.Same(error, Assert.Throws<PyValueError>(() => Builtin("repr", value)));
            Assert.Same(error, Assert.Throws<PyValueError>(() => PyRepr.Str(new PyList([value]))));
            Assert.Equal(2, calls);
        });
    }

    [Fact]
    public void NonFunctionAndUnrelatedDundersStillSealAFailedNamespace()
    {
        Supported(() =>
        {
            var fn = Method("never", _ => throw new Exception("run at registration"));
            var withSuper = new PyFunction(fn.Name, fn.Signature, fn.Body, fn.Defaults, usesSuper: true);
            foreach (string name in new[] { "__str__", "__repr__" })
                foreach (object value in new object[] { PyNone.Instance, new PyProperty(fn),
                    new PyClassMethod(fn), new PyStaticMethod(fn), withSuper })
                    Reject(name, value);
            foreach (string name in new[] { "__getattribute__", "__class__", "__dict__", "__bytes__",
                "__buffer__", "__version__", "__len__", "__format__", "__other__" })
            {
                Reject(name, fn);
                Reject(name, new PyProperty(fn));
            }
            foreach (string name in new[] { "__new__", "__init__" })
            {
                var reserved = Start();
                reserved.SetAttr(name, fn);
                Assert.Throws<PyAttributeError>(() => PyOps.FinalizeOrdinaryClass(reserved));
            }
        });

        static void Reject(string name, object member)
        {
            var cls = Start();
            cls.SetAttr(name, member);
            Assert.Equal("NamedTuple class slot " + name + " is not supported",
                Assert.Throws<PyNotImplementedError>(() => PyOps.FinalizeOrdinaryClass(cls)).Message);
            Assert.Throws<PyNotImplementedError>(() => cls.Invoke([17L], [], []));
        }
    }
}
