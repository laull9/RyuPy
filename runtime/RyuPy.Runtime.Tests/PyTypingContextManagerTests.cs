using static RyuPy.Runtime.Tests.PyTypingGenericRootTests;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyTypingContextManagerTests : IDisposable
{
    private readonly PyTypingGenericRootTests frame = new();
    public void Dispose() => frame.Dispose();
    private static object C => Form("ContextManager")!;
    private static PyClass A => Assert.IsType<PyClass>(Get(PyModules.Import("contextlib"), "AbstractContextManager"));
    private static object Sub(object root, object? key) => PyOps.GetItem(root, key)!;
    private static PyClass Make(string name, PyClass? parent, params (string, object?)[] methods)
    {
        var cls = (PyClass)PyOps.MakeClass(name, parent == null ? [] : [parent], null);
        foreach (var (key, method) in methods) cls.SetAttr(key, method);
        PyOps.FinalizeOrdinaryClass(cls);
        return cls;
    }

    [Fact]
    public void AliasOriginAndArgumentIdentityDoNotDependOnDisplayNames()
    {
        var v = Variable("V");
        var s = Sub(C, v);
        Assert.Same(A, Call(Form("get_origin"), C));
        Assert.Same(A, Get(C,"__origin__"));
        Assert.Same(A, Call(Form("get_origin"), s));
        Assert.Same(v, Assert.Single(Assert.IsType<PyTuple>(Call(Form("get_args"), s)).Items));
        Assert.Same(v, Assert.Single(Assert.IsType<PyTuple>(Get(s,"__parameters__")).Items));
        Assert.Same(s, Sub(C, v));
        Assert.NotSame(s, Sub(C, Variable("V")));
        var other = Sub(C, new PyTuple([v]));
        Assert.NotSame(s, other);
        Assert.True(PyHash.Equal(s, other));
        Assert.Equal(PyHash.Of(s), PyHash.Of(other));
        var pep = Sub(A, v);
        Assert.Same(A, Call(Form("get_origin"), pep));
        Assert.NotSame(pep, Sub(A, v));
        Assert.True(PyHash.Equal(pep, Sub(A, v)));
        Assert.False(PyHash.Equal(s, pep));
        var integer = PyType.Get("int");
        var closed = Sub(s, integer);
        Assert.Same(closed, Sub(s, integer));
        Assert.NotSame(closed, Sub(C, integer));
        Assert.True(PyHash.Equal(closed, Sub(C, integer)));
    }

    [Fact]
    public void TypingCacheIsSharedWithListWhereasNativeSubscriptionsAreNeverInterned()
    {
        var v = Variable("shared");
        var hot = Sub(C, v);
        for (int i = 0; i < 127; i++) Sub(C, Variable("V"));
        Assert.Same(hot, Sub(C, v));
        for (int i = 0; i < 128; i++) Sub(Form("List")!, Variable("V"));
        var cold = Sub(C, v);
        Assert.NotSame(cold, hot);
        Assert.True(PyHash.Equal(hot, cold));
    }

    [Fact]
    public void OrdinaryInheritanceAndAbstractDefaultsUseRealReceiversAndErrors()
    {
        var enter = Get(A, "__enter__");
        var exit = Get(A, "__exit__");
        Assert.Same(C,Call(enter,C));
        Assert.Same(PyNone.Instance, Call(exit,C,1L,2L,3L));
        Assert.Equal(true, Get(exit, "__isabstractmethod__"));
        Assert.Equal("AbstractContextManager.__enter__() missing 1 required positional argument: 'self'",
            Assert.Throws<PyTypeError>(()=>Call(enter)).PyMessage);
        var child = Make("Missing", A);
        foreach (object root in new[]{(object)A, C, Sub(A,PyType.Get("int")),Sub(C,PyType.Get("int")),child})
        {
            var name = ReferenceEquals(root,child) ? "Missing" : "AbstractContextManager";
            Assert.Equal(name+"() takes no arguments",Assert.Throws<PyTypeError>(()=>Call(root,1L)).PyMessage);
            Assert.Equal($"Can't instantiate abstract class {name} without an implementation for abstract method '__exit__'",
                Assert.Throws<PyTypeError>(()=>Call(root)).PyMessage);
        }
        var failure = new PyValueError("boom");
        var handler = PyNativeFunctions.Create("__exit__",["self","typ","value","tb"],[null,null,null,null],4,
            a=>throw failure);
        var cls = Make("Active", A, ("__exit__", handler));
        var x = Call(cls);
        Assert.Same(x,Call(PyOps.ContextMethod(x,"__enter__")));
        Assert.Same(failure,Assert.Throws<PyValueError>(()=>Call(PyOps.ContextMethod(x,"__exit__"),1L,2L,3L)));
        Assert.Throws<PyNotImplementedError>(()=>PyObject.TypeOf(A));
        Assert.Throws<PyNotImplementedError>(()=>Get(cls,"__class__"));
    }

    [Fact]
    public void HookReadsOriginalModuleGlobalsOnlyForUncachedStructuralChecks()
    {
        var module = PyModules.Import("contextlib");
        var root = A;
        var alias = Get(PyModules.Import("typing"), "ContextManager")!;
        var cached = Sub(alias, PyType.Get("int"));
        var cold = Make("Cold", null, ("__enter__", Get(root, "__enter__")), ("__exit__", Get(root, "__exit__")));
        var warm = Make("Warm", cold);
        var later = Make("Later", cold);
        var nominal = Make("Nominal", root, ("__exit__", Get(root, "__enter__")));
        var other = Make("AbstractContextManager", null);
        var decoy = PyContextLib.CreateAttributes();
        decoy["AbstractContextManager"] = other;
        Assert.Equal(true, Builtin("issubclass", warm, root));
        Assert.Equal(true, Builtin("isinstance", Call(warm), alias));
        try
        {
            Assert.Throws<PyNotImplementedError>(() => module.SetAttr("AbstractContextManager", nominal));
            Assert.Same(root, A);
            module.SetAttr("AbstractContextManager", other);
            Assert.Same(other, A);
            decoy["AbstractContextManager"] = root;
            Assert.Same(root, Call(Form("get_origin"), alias));
            Assert.Same(root, Call(Form("get_origin"), Sub(alias, PyType.Get("str"))));
            Assert.Same(cached, Sub(alias, PyType.Get("int")));
            Assert.Equal(false, Builtin("issubclass", cold, root));
            Assert.Equal(false, Builtin("issubclass", cold, alias));
            Assert.Equal(false, Builtin("isinstance", Call(cold), alias));
            Assert.Equal(true, Builtin("issubclass", warm, alias));
            Assert.Equal(true, Builtin("isinstance", Call(warm), root));
            Assert.Equal(true, Builtin("issubclass", nominal, alias));
            Assert.Equal(true, Builtin("isinstance", Call(nominal), root));
        }
        finally { module.SetAttr("AbstractContextManager", root); }
        Assert.Equal(false, Builtin("issubclass", cold, root));
        Assert.Equal(false, Builtin("issubclass", cold, alias));
        Assert.Equal(true, Builtin("issubclass", later, root));
    }

    [Fact]
    public void StructuralCacheTestsDeclarationsNotInstanceOrName()
    {
        var enter = Get(A, "__enter__");
        var good = Make("Good", null, ("__enter__",enter), ("__exit__",enter));
        var bad = Make("AbstractContextManager", good, ("__exit__",PyNone.Instance));
        var x = Call(bad);
        PyObject.SetAttr(x,"__exit__",enter);
        Assert.Equal(false,Builtin("isinstance",x,A));
        Assert.Equal(true,Builtin("issubclass",good,C));
        good.SetAttr("__exit__",PyNone.Instance);
        bad.SetAttr("__exit__",enter);
        Assert.Equal(false,Builtin("issubclass",bad,C));
        Assert.Equal(true,Builtin("isinstance",Call(good),A));
        Assert.Throws<PyTypeError>(()=>Builtin("isinstance",x,Sub(C,PyType.Get("int"))));
        Assert.Throws<PyTypeError>(()=>Builtin("issubclass",good,Sub(A,PyType.Get("int"))));
    }
}
