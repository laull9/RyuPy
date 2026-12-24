// 原生异常传播状态与公开traceback身份；显式raise、真实接收、bare raise使用独立操作。
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class NativeTracebackState
{
    internal PyNativeTraceback? Head;
    // 常见异常只经过失败帧与接收帧；两项内联，深传播才分配扩展表。
    // 去重记录独立于可写tb_next，用户截链不会改变当前传播已接收的激活。
    private PyNativeFrame? _firstSeen;
    private PyNativeFrame? _secondSeen;
    private List<PyNativeFrame>? _moreSeen;
    private enum Phase : byte { Idle, Propagating, Received, Matched }
    private Phase _phase;
    internal bool Active => _phase is Phase.Propagating or Phase.Received;
    internal bool MatchedReceiver => _phase == Phase.Matched;
    internal bool MarkSeen(PyNativeFrame frame)
    {
        if (ReferenceEquals(_firstSeen, frame) || ReferenceEquals(_secondSeen, frame)) return false;
        if (_firstSeen is null) { _firstSeen = frame; return true; }
        if (_secondSeen is null) { _secondSeen = frame; return true; }
        if (_moreSeen is not null && _moreSeen.Contains(frame)) return false;
        (_moreSeen ??= []).Add(frame);
        return true;
    }
    internal void Restart()
    {
        _firstSeen = _secondSeen = null;
        _moreSeen?.Clear();
        _phase = Phase.Propagating;
    }
    internal void BeginReceive()
    {
        if (!Active) Restart();
        // 每个实际接收先撤销上次尚未匹配的凭据。
        _phase = Phase.Propagating;
    }
    internal void CompleteReceive(PyNativeFrame receiver)
    {
        if (ReferenceEquals(Head?.Frame, receiver)) _phase = Phase.Received;
    }
    internal void RejectReceive()
    {
        if (_phase == Phase.Received) _phase = Phase.Propagating;
        else if (_phase == Phase.Matched) _phase = Phase.Idle;
    }
    internal void EnterHandler()
    {
        // 只消费真实接收后仍是当前激活的链头；单独显式raise/宿主token不能签发。
        if ((_phase is Phase.Received or Phase.Matched) && Head is { } head
            && PyTraceback.IsCurrentNativeFrame(head.Frame))
            _phase = Phase.Matched;
        else
            _phase = Phase.Idle;
    }
    internal void Reraise()
    {
        Restart();
        var current = PyTraceback.CurrentNativeFrame();
        // RERAISE本身不为当前指令帧新增节点；跨出调用者时仍按真实接收补外层帧。
        if (current is not null) MarkSeen(current);
    }
}

public partial class PyBaseException
{
    // 按真实异常冷分配，不随普通函数调用或源码with是否曾出现而改变。
    internal NativeTracebackState? NativeTraceback;
}

public static partial class PyErrors
{
    /// <summary>源码显式raise开始新的传播，保留已有traceback作为尾链。</summary>
    public static object PrepareExplicitRaise(object exception)
    {
        var error = (PyBaseException)PrepareRaise(exception);
        var state = error.NativeTraceback ??= new NativeTracebackState();
        state.Restart();
        if (PyTraceback.CurrentNativeFrame() is { } frame)
        {
            state.MarkSeen(frame);
            state.Head = new(frame, frame.Line, state.Head);
        }
        return error;
    }
    /// <summary>读取本域真实传播链；未抛出的异常为None，外部异常保原provider来源。</summary>
    public static object ExceptionTraceback(object exception)
    {
        if (exception is not PyBaseException error) throw new PyTypeError("expected an exception");
        if (error.ForeignObject is PyNativeObject foreign) return foreign.GetAttr("__traceback__") ?? PyNone.Instance;
        return (object?)error.NativeTraceback?.Head ?? PyNone.Instance;
    }
}

public static partial class PyOps
{
    /// <summary>真实普通catch的中性接收ABI。</summary>
    public static void TracebackReceive(object exception, long receiverDepth) => PyTraceback.ReceiveException(exception, receiverDepth);
    /// <summary>真实生成器catch按独立存储载体选择接收激活。</summary>
    public static void GeneratorTracebackReceive(object frame, object exception) => PyTraceback.ReceiveGeneratorException(frame, exception);
    /// <summary>动态except真正匹配后结束传播，不更改当前异常token。</summary>
    public static void TracebackHandled(object exception)
    { if (exception is PyBaseException error) error.NativeTraceback?.EnterHandler(); }
    /// <summary>上下文退出读取真实链头；不调用用户属性覆盖。</summary>
    public static object TracebackOf(object exception) => PyErrors.ExceptionTraceback(exception);
}
