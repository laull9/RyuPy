using System.Runtime.CompilerServices;

namespace RyuPy.Runtime.Tests;

[Collection("生成器帧栈")]
public sealed class PyThreadLocalTests
{
    private static PyThreadLocal New() => (PyThreadLocal)PyThreadLocal.Type.Invoke([], [], [])!;
    private static PyDict Fields(PyThreadLocal local) => (PyDict)local.GetAttr("__dict__")!;

    [Fact]
    public void LiveDictionaryIsPerObjectAndCannotChangeRealTypeOrImplicitMethods()
    {
        var local = New();
        var dict = Fields(local);
        Assert.NotSame(dict, Fields(New()));
        dict.Set("__dict__", 99L);
        dict.Set("__class__", "not the type");
        dict.Set("__bool__", false);
        Assert.Same(dict, Fields(local));
        Assert.Same(PyThreadLocal.Type, PyObject.TypeOf(local));
        Assert.Equal("not the type", local.GetAttr("__class__"));
        Assert.True(PyOps.Truthy(local));
        Assert.Throws<PyAttributeError>(() => local.SetAttr("__dict__", new PyDict()));
        Assert.Throws<PyAttributeError>(() => local.DelAttr("__dict__"));
        Assert.Throws<PyTypeError>(() => local.DelAttr("__class__"));
        Assert.Throws<PyTypeError>(() => PyThreadLocal.Type.Invoke([1L], [], []));
        Assert.Throws<PyTypeError>(() => PyThreadLocal.Type.Invoke([], ["x"], [1L]));
    }

    [Fact]
    public void SimultaneousWorkersDoNotInheritTheStartingThreadsValues()
    {
        var local = New();
        local.SetAttr("id", -1);
        using var phase = new Barrier(3);
        var seen = new object?[2];
        var empty = new bool[2];
        var synced = new bool[2];
        var workers = Enumerable.Range(0, 2).Select(i => new Thread(() =>
        {
            empty[i] = Fields(local).Count == 0;
            local.SetAttr("id", i);
            synced[i] = phase.SignalAndWait(TimeSpan.FromSeconds(10));
            seen[i] = Fields(local).GetOrDefault("id", null);
        })).ToArray();
        foreach (var worker in workers) worker.Start();
        bool ready = phase.SignalAndWait(TimeSpan.FromSeconds(10));
        foreach (var worker in workers) Assert.True(worker.Join(10000));
        Assert.True(ready);
        Assert.All(synced, x => Assert.True(x));
        Assert.All(empty, x => Assert.True(x));
        Assert.Equal(new object?[] { 0, 1 }, seen);
        Assert.Equal(-1, local.GetAttr("id"));
    }

    [Fact]
    public async Task ThreadPoolRetainsValuesOnReuseNotAcrossExecutionContexts()
    {
        var local = New();
        var visited = new HashSet<Thread>();
        for (int i = 0; i < 512; i++)
        {
            var completion = new TaskCompletionSource<(Thread, object?)>(TaskCreationOptions.RunContinuationsAsynchronously);
            ThreadPool.UnsafeQueueUserWorkItem(_ =>
            {
                var thread = Thread.CurrentThread;
                object? previous = Fields(local).GetOrDefault("id", null);
                local.SetAttr("id", thread);
                completion.SetResult((thread, previous));
            }, null);
            var (worker, previous) = await completion.Task.WaitAsync(TimeSpan.FromSeconds(10));
            Assert.True(worker.IsThreadPoolThread);
            if (!visited.Add(worker))
            {
                Assert.Same(worker, previous);
                return;
            }
            Assert.Null(previous);
        }
        Assert.Fail("No CLR worker reused across 512 sequential work items");
    }

    private static void Collect()
    {
        for (int i = 0; i < 3; i++)
        {
            GC.Collect();
            GC.WaitForPendingFinalizers();
        }
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    private static (WeakReference Owner, WeakReference Value) DropOnLiveThread()
    {
        var local = New();
        var value = new object();
        local.SetAttr("value", value);
        local.SetAttr("cycle", local);
        return (new(local), new(value));
    }

    [Fact]
    public void DeadOwnerAndItsCycleExpireEvenWhileThreadIsAlive()
    {
        var refs = DropOnLiveThread();
        Collect();
        Assert.False(refs.Owner.IsAlive);
        Assert.False(refs.Value.IsAlive);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void JoinedThreadDoesNotRootItsValuesUnlessDictionaryEscaped(bool escape)
    {
        var local = New();
        PyDict? exported = null;
        WeakReference? weak = null;
        var thread = new Thread(() =>
        {
            var value = new object();
            local.SetAttr("key", value);
            weak = new(value);
            if (escape) exported = Fields(local);
        });
        thread.Start();
        Assert.True(thread.Join(10000));
        Collect();
        Assert.Equal(escape, weak!.IsAlive);
        Assert.Equal(0, Fields(local).Count);
        if (escape)
        {
            Assert.True(exported!.DeleteIfPresent("key"));
            Collect();
            Assert.False(weak.IsAlive);
        }
        GC.KeepAlive(thread);
        GC.KeepAlive(local);
    }
}
