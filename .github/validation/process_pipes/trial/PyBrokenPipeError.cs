// 系统 write 的 EPIPE 需要真实 CLR catch、Python 继承边和 errno 两项，不借用通用 OSError 名字。
#if NATIVE_PROCESS_PIPES_V1
namespace RyuPy.Runtime;

/// <summary>连接类系统错误。</summary>
public class PyConnectionError : PyOSError
{
    /// <summary>普通消息构造。</summary>
    public PyConnectionError(string message) : base("ConnectionError", message) { }
    /// <summary>用户异常子类工厂。</summary>
    protected PyConnectionError(string typeName, string message, object?[] args) : base(typeName, message, args) { }
}

/// <summary>阻塞管道写入时对端已关闭。</summary>
public class PyBrokenPipeError : PyConnectionError
{
    internal bool IsWriteError { get; private init; }
    /// <summary>普通消息构造。</summary>
    public PyBrokenPipeError(string message)
        : base("BrokenPipeError", message, message.Length == 0 ? [] : [message]) { }
    /// <summary>用户异常子类工厂。</summary>
    protected PyBrokenPipeError(string typeName, string message, object?[] args) : base(typeName, message, args) { }
    internal static PyBrokenPipeError FromWrite() =>
        new("BrokenPipeError", "[Errno 32] Broken pipe", [32L, "Broken pipe"]) { IsWriteError = true };
}
#endif
