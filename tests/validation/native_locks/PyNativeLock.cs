// 无持有者的二态原语锁。同步与等待均在 CLR 内完成，不启动 Python 线程。
using System;
using System.Diagnostics;
using System.Threading;

namespace RyuPy.Runtime;

internal sealed class PyNativeLock : PyNativeObject
{
    // 不用 Monitor：同一线程不能重入，另一线程可以释放；Release 自身原子检查上限。
    private readonly SemaphoreSlim gate = new(1, 1);
    internal static readonly PyNativeType Type = CreateType();
    public override string TypeName => "_thread.lock";

    private static PyNativeType CreateType()
    {
        var type = new PyNativeType("lock", "_thread",
            static (_, _, _) => throw Own(new PyTypeError("cannot create '_thread.lock' instances")),
            static value => value is PyNativeLock);
        type.SetAttr("__class__", PyType.Get("type"));
        type.SetAttr("__base__", PyBaseObject.Type);
        type.SetAttr("__bases__", new PyTuple([PyBaseObject.Type]));
        type.SetAttr("__mro__", new PyTuple([type, PyBaseObject.Type]));
        return type;
    }

    public override object? GetAttr(string name) => name switch
    {
        "__class__" => Type,
        "__module__" => "_thread",
        "acquire" or "acquire_lock" or "__enter__" =>
            PyNativeFunctions.Create(name, ["blocking", "timeout"], [true, -1L], 0, Acquire),
        "release" or "release_lock" => PyNativeFunctions.Create(name, [], [], 0, Release),
        "locked" or "locked_lock" => PyNativeFunctions.Create(name, [], [], 0, _ => gate.CurrentCount == 0),
        "__exit__" => PyNativeFunctions.CreateVariadic(name, Release),
        "_at_fork_reinit" => throw Own(new PyNotImplementedError("fork lock reinitialization is not supported")),
        _ => throw Missing(name),
    };

    private static PyBaseException Own(PyBaseException error) =>
        (PyBaseException)PyErrors.PrepareRaise(error);

    private object? Release(object?[] _)
    {
        try { gate.Release(); }
        catch (SemaphoreFullException) { throw Own(new PyRuntimeError("release unlocked lock")); }
        return null;
    }

    // 3.12 原生目标：先做 blocking 真值，再按整数槽或浮点秒数转换，最后判冲突。
    private object Acquire(object?[] args)
    {
        bool blocking = PyOps.Truthy(args[0]);
        long ns = Nanoseconds(args[1]);
        if (!blocking && ns != -1_000_000_000L)
            throw Own(new PyValueError("can't specify a timeout for a non-blocking call"));
        if (ns < 0 && ns != -1_000_000_000L)
            throw Own(new PyValueError("timeout value must be positive"));
        if (gate.Wait(0)) return true;
        if (!blocking || ns == 0) return false;
        long start = Stopwatch.GetTimestamp();
        // 单调时间计算剩余预算；CLR 毫秒上限仅限制一次等待，不限制 Python 总超时。
        while (true)
        {
            int wait = Timeout.Infinite;
            if (ns > 0)
            {
                double elapsed = (Stopwatch.GetTimestamp() - start) / (double)Stopwatch.Frequency;
                double remaining = ns / 1e9 - elapsed;
                if (remaining <= 0) return false;
                wait = (int)Math.Min(int.MaxValue, Math.Ceiling(remaining * 1000));
            }
            try { if (gate.Wait(wait)) return true; }
            catch (ThreadInterruptedException) { /* 宿主中断后继续使用同一个截止时间。 */ }
        }
    }

    private static long Nanoseconds(object? timeout)
    {
        if (timeout is double seconds)
        {
            if (double.IsNaN(seconds)) throw Own(new PyValueError("Invalid value NaN (not a number)"));
            double scaled = seconds * 1e9;
            if (scaled >= 9223372036854775808d || scaled < -9223372036854775808d)
                throw Own(new PyOverflowError("timestamp out of range for platform time_t"));
            // 时间参数远离零取整；例如很小的负超时仍应拒绝。
            return (long)(scaled < 0 ? Math.Floor(scaled) : Math.Ceiling(scaled));
        }
        long integer = PySsizeIndex.Convert(timeout);
        if (integer < -9_223_372_036L || integer > 9_223_372_036L)
            throw Own(new PyOverflowError("timestamp too large to convert to C _PyTime_t"));
        return integer * 1_000_000_000L;
    }
}
