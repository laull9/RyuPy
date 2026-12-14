// 真正通过原生模块公开的函数取锁，测试非持有者释放、超时和类型身份。
using System.Numerics;
using Xunit;

namespace RyuPy.Runtime.Tests;

public class PyNativeLockTests
{
    private static readonly Dictionary<string, object?> Api = PyThreadIdentity.CreateAttributes();
    private static object New() => PyOps.CallValue(Api["allocate_lock"], [], [], [])!;
    private static object? Call(object value, string method, params object?[] args) =>
        PyOps.CallValue(PyObject.GetAttr(value, method), args, [], []);

    [Fact]
    public void NonReentrantAndNoUnbalancedRelease()
    {
        var value = New();
        Assert.Same(Api["LockType"], PyObject.TypeOf(value));
        Assert.Same(Api["LockType"], PyObject.GetAttr(value, "__class__"));
        Assert.NotSame(value, New());
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Api["LockType"], [], [], []));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(Api["allocate_lock"], [false], [], []));
        Assert.Equal(true, Call(value, "acquire", false));
        Assert.Equal(false, Call(value, "acquire", false));
        Assert.Equal(false, Call(value, "acquire", true, 0L));
        Assert.Same(PyNone.Instance, Call(value, "release"));
        Assert.Throws<PyRuntimeError>(() => Call(value, "release"));
        Assert.Equal(false, Call(value, "locked"));
        Assert.Equal(true, Call(value, "acquire", true, 3000000L));
        Assert.Equal(true, Call(value, "locked_lock"));
        Call(value, "release_lock");
        Assert.Equal(true, Call(value, "acquire_lock", false));
        Call(value, "release");
    }

    [Fact]
    public void FailureBeforeChangingState()
    {
        var value = New();
        Assert.Throws<PyValueError>(() => Call(value, "acquire", false, 0d));
        Assert.Throws<PyValueError>(() => Call(value, "acquire", true, -1e-12));
        Assert.Throws<PyValueError>(() => Call(value, "acquire", true, double.NaN));
        Assert.Throws<PyOverflowError>(() => Call(value, "acquire", true, double.PositiveInfinity));
        Assert.Throws<PyOverflowError>(() => Call(value, "acquire", true, 9223372037L));
        Assert.Throws<PyOverflowError>(() => Call(value, "acquire", true, BigInteger.Pow(10, 30)));
        Assert.Throws<PyTypeError>(() => Call(value, "acquire", false, PyNone.Instance));
        Assert.Throws<PyTypeError>(() => Call(value, "release", 1L));
        Assert.Throws<PyTypeError>(() => PyOps.CallValue(PyObject.GetAttr(value, "acquire"),
            [true], ["blocking"], [false]));
        Assert.Throws<PyNotImplementedError>(() => PyObject.GetAttr(value, "_at_fork_reinit"));
        Assert.Throws<PyAttributeError>(() => PyObject.GetAttr(value, "unknown"));
        Assert.Equal(false, Call(value, "locked"));
        Assert.Equal(true, Call(value, "acquire", false, -1.0));
        Assert.Equal(false, Call(value, "acquire", new PyList()));
        Call(value, "release");
    }

    [Fact]
    public void CrossThreadReleaseAndWaiter()
    {
        var value = New();
        Assert.Equal(true, Call(value, "acquire"));
        Exception? failure = null;
        using var ready = new ManualResetEventSlim();
        var worker = new Thread(() =>
        {
            try
            {
                Assert.Equal(false, Call(value, "acquire", false));
                ready.Set();
                Assert.Equal(true, Call(value, "acquire", true, 5L));
            }
            catch (Exception ex) { failure = ex; }
        }) { IsBackground = true };
        worker.Start();
        Assert.True(ready.Wait(TimeSpan.FromSeconds(10)));
        Call(value, "release");
        Assert.True(worker.Join(TimeSpan.FromSeconds(10)));
        Assert.Null(failure);
        Assert.Equal(true, Call(value, "locked"));
        // 由非持有者释放；带线程所有权的 Monitor 将无法通过。
        Call(value, "release");
        Assert.Equal(false, Call(value, "locked"));
    }

    [Fact]
    public void ConcurrentReleaseHasExactlyOneWinner()
    {
        var value = New();
        Assert.Equal(true, Call(value, "acquire"));
        using var start = new ManualResetEventSlim();
        int released = 0, rejected = 0;
        Exception? failure = null;
        void Run()
        {
            try
            {
                start.Wait();
                Call(value, "release");
                Interlocked.Increment(ref released);
            }
            catch (PyRuntimeError) { Interlocked.Increment(ref rejected); }
            catch (Exception ex) { Interlocked.CompareExchange(ref failure, ex, null); }
        }
        var left = new Thread(Run) { IsBackground = true };
        var right = new Thread(Run) { IsBackground = true };
        left.Start();
        right.Start();
        start.Set();
        Assert.True(left.Join(TimeSpan.FromSeconds(10)));
        Assert.True(right.Join(TimeSpan.FromSeconds(10)));
        Assert.Null(failure);
        Assert.Equal(1, released);
        Assert.Equal(1, rejected);
        Assert.Equal(false, Call(value, "locked"));
    }

    [Fact]
    public void ContextAndTimeout()
    {
        var value = New();
        var enter = PyOps.ContextMethod(value, "__enter__");
        var exit = PyOps.ContextMethod(value, "__exit__");
        Assert.Equal(true, PyOps.CallValue(enter, [], [], []));
        var start = System.Diagnostics.Stopwatch.GetTimestamp();
        Assert.Equal(false, Call(value, "acquire", true, 0.005));
        // 只设宽松下界，防把正超时全部当作 try-lock；不把 CI 调度延迟当作失败。
        Assert.True(System.Diagnostics.Stopwatch.GetElapsedTime(start).TotalMilliseconds >= 2);
        Assert.Equal(true, Call(value, "locked"));
        Assert.Same(PyNone.Instance, PyOps.CallValue(exit, [PyNone.Instance, PyNone.Instance, PyNone.Instance], [], []));
        Assert.Equal(false, Call(value, "locked"));
    }
}
