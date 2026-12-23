// 仅真实存在的 next 槽；新协议不缓存 getter，不替换其返回方法的已绑定接收者。
namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public class PyIteratorNextDescriptorTests
{
    [Fact]
    public void ActualDescriptorAndCursorArePassedButReturnedBoundMethodKeepsWorker()
    {
        var workerType = new PyClass("Worker");
        object? called = null;
        var step = PyNativeFunctions.Create("step", ["self"], [null], 1, args =>
        { called = args[0]; return 17L; });
        workerType.SetAttr("step", step);
        PyOps.FinalizeOrdinaryClass(workerType);
        var worker = (PyInstance)workerType.Invoke([], [], [])!;
        var saved = PyObject.GetAttr(worker, "step");
        var descriptorClass = new PyClass("Reader");
        object?[]? seen = null;
        var getter = PyNativeFunctions.Create("__get__", ["self","obj","owner"], [null,null,null], 3, args =>
        { seen = args; return saved; });
        descriptorClass.SetAttr("__get__", getter);
        PyOps.FinalizeOrdinaryClass(descriptorClass);
        var d = (PyInstance)descriptorClass.Invoke([], [], [])!;
        var root = new PyClass("Cursor");
        root.SetAttr("__next__", d);
        PyOps.FinalizeOrdinaryClass(root);
        var cursor = (PyInstance)root.Invoke([], [], [])!;
        PyObject.SetAttr(cursor, "__next__", PyNone.Instance);
        Assert.True(PyIteratorNext.TryCall(cursor, out object? result));
        Assert.Equal(17L,result);
        Assert.Same(worker,called);
        Assert.NotNull(seen);
        Assert.Same(d,seen![0]);
        Assert.Same(cursor,seen[1]);
        Assert.Same(root,seen[2]);
        var replacement = PyNativeFunctions.Create("__get__", ["self","obj","owner"], [null,null,null], 3, _ => PyNone.Instance);
        descriptorClass.SetAttr("__get__", replacement);
        Assert.Throws<PyTypeError>(() => PyIteratorNext.TryCall(cursor,out _));
    }
}
