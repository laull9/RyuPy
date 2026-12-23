using Xunit;
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public partial class MappingSourceTests
{
    private static object NewCode() => PyTraceback.CreateCodeSource("unit", "unit.py", _ => "unit");
    private static readonly object Code = NewCode();
    private static void Frame(object source, Action action)
    {
        long depth = PyTraceback.CaptureDepth();
        try
        {
            PyTraceback.PushFrameWithOrigin("unit.py", "<module>", PyTraceback.CreateModuleExecutionSourceWithCode(source, null));
            action();
        }
        finally { PyTraceback.PopTo(depth + 1); }
    }
    private static PyClass Root => PyAbc.RootType("Mapping");
    private static MappingLayout Pair() => new(Code, [new(2,7,"Base",-1,"_z,_a"), new(9,14,"Child",0,"")]);
    private static void Reject(Action op) => Assert.Throws<PyNotImplementedError>(op);
    private static PyClass Declare(MappingLayout p)
    {
        var c = p.Prepare(0,2,7,[Root]);
        c.SetAttr("__slots__", new PyTuple(["_z","_a"]));
        p.Seal(0,c);
        return c;
    }

    [Fact]
    public void CanonicalSourceOnly()
    {
        var p = Pair();
        Reject(() => Declare(p));
        Frame(NewCode(), () => Reject(() => Declare(p)));
        foreach (object?[] bad in new object?[][] { [new PyClass("Mapping")], [PyType.Get("dict")],
            [PyAbc.RootType("MutableMapping")], [], [Root,Root], [null] })
            Frame(Code, () => Reject(() => p.Prepare(0,2,7,bad)));
        Frame(Code, () => Reject(() => p.Prepare(0,2,8,[Root])));
        Frame(Code, () => Reject(() => p.Prepare(1,9,14,[Root])));
        Frame(Code, () =>
        {
            var exports = PyAbc.CreateAttributes();
            var old = exports["Mapping"];
            try
            {
                exports["Mapping"] = new PyClass("Mapping");
                Reject(() => p.Prepare(0,2,7,[exports["Mapping"]]));
            }
            finally { exports["Mapping"] = old; }
        });
    }

    [Fact]
    public void RequiresExactPriorDefinitionAndCurrentExecution()
    {
        var p = Pair();
        Frame(Code, () =>
        {
            var first = Declare(p);
            Frame(Code, () =>
            {
                var second = Declare(p);
                Assert.NotSame(first, second);
                Reject(() => p.Prepare(1,9,14,[first]));
            });
            var child = p.Prepare(1,9,14,[first]);
            child.SetAttr("__slots__", new PyTuple([]));
            Frame(Code, () => Reject(() => p.Seal(1, child)));
            p.Seal(1, child);
            Assert.Same(first, Assert.Single(child.DirectBasesTuple().Items));
            Reject(() => p.Seal(1, child));
        });
        Frame(Code, () =>
        {
            var first = Declare(p);
            var imposter = Declare(Pair());
            Assert.Equal(first.Name, imposter.Name);
            Reject(() => p.Prepare(1,9,14,[imposter]));
        });
    }

    [Fact]
    public void SlotReceiverAndPublicationAreChecked()
    {
        foreach (var tuple in new PyTuple[] { new(["_a","_z"]), new(["_z"]), new([]) })
            Frame(Code, () =>
            {
                var p = Pair();
                var c = p.Prepare(0,2,7,[Root]);
                c.SetAttr("__slots__", tuple);
                Reject(() => p.Seal(0,c));
                Reject(() => p.Prepare(1,9,14,[c]));
            });
        Frame(Code, () =>
        {
            var p = Pair();
            var c = p.Prepare(0,2,7,[Root]);
            c.SetAttr("__slots__", new PyTuple(["_z","_a"]));
            Reject(() => p.Seal(0, new PyClass(c.Name)));
            Reject(() => p.Seal(0, c));
        });
        Frame(Code, () =>
        {
            var p = Pair();
            var c = Declare(p);
            var child = p.Prepare(1,9,14,[c]);
            child.SetAttr("__slots__",new PyTuple([]));
            c.SetAttr("_a", 5L);
            Reject(() => p.Seal(1, child));
        });
    }

    [Fact]
    public void SyntheticMethodsRemainCallable() => Frame(Code, () =>
    {
        var p = Pair();
        var c = p.Prepare(0,2,7,[Root]);
        c.SetAttr("__slots__",new PyTuple(["_z","_a"]));
        PyAbc.Method(c,"__getitem__",["self","key"],a => PyObject.GetAttr(a[0],"_a"));
        PyAbc.Method(c,"__iter__",["self"],_ => PyIter.Create(new PyTuple(["key"])));
        PyAbc.Method(c,"__len__",["self"],_ => 1L);
        p.Seal(0,c);
        var child = p.Prepare(1,9,14,[c]);
        child.SetAttr("__slots__",new PyTuple([]));
        PyAbc.Method(child,"__getitem__",["self","key"],a => PyObject.GetAttr(a[0],"_z"));
        p.Seal(1,child);
        var x = Assert.IsType<PyInstance>(child.Invoke([],[],[]));
        PyObject.SetAttr(x,"_a", 3L);
        PyObject.SetAttr(x,"_z", 4L);
        Assert.Equal(4L, PyAbc.Call(x,"get","key"));
        Assert.Equal(1L, PyOps.Len(x));
        Assert.Throws<PyAttributeError>(() => PyObject.SetAttr(x,"other",1L));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(x,"__dict__"));
        Assert.True(c.Attributes.Keys.ToList().IndexOf("_a") < c.Attributes.Keys.ToList().IndexOf("_z"));
    });
}
