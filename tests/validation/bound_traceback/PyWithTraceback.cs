// 本域异常绑定方法；只认真实传播的节点。读属性时捕获接收者，调用时重验域。
namespace RyuPy.Runtime;

internal sealed class PyWithTraceback(PyBaseException error) : PyNativeObject, IPyNativeCallable
{
    private string Owner => error.PythonClass?.Name ?? error.PyTypeName;
    public override string TypeName => "builtin_function_or_method";
    public override object GetAttr(string name) => name switch
    {
        "__self__" => error,
        "__name__" => "with_traceback",
        "__qualname__" => Owner + ".with_traceback",
        "__class__" => PyType.Get(TypeName),
        _ => throw Missing(name),
    };

    private static PyTypeError Invalid(string message) =>
        (PyTypeError)PyErrors.PrepareRaise(new PyTypeError(message));

    public object Invoke(object?[] args, string[] names, object?[] values)
    {
        if (error.ForeignObject is not null
#if TRACE_ADAPTER_TEST
            || PyTraceAdapter.Active is not null || error.TraceAdapterBinding is not null
#endif
        ) throw new PyNotImplementedError("with_traceback requires a local legacy exception");
        if (names.Length != 0 || values.Length != 0)
            throw Invalid("BaseException.with_traceback() takes no keyword arguments");
        if (args.Length != 1)
            throw Invalid($"{Owner}.with_traceback() takes exactly one argument ({args.Length} given)");
        PyNativeTraceback? head = args[0] switch
        {
            null or PyNone => null,
            PyNativeTraceback actual => actual,
            _ => throw Invalid("__traceback__ must be a traceback or None"),
        };
        // 替换公开头，不修改节点、去重表、上下文或原因；旧的文本报告不能继续显示旧栈。
        // Frames 写入口拥有唯一域检查；V1 活动或已有 V1 绑定时在创建任何本地状态前拒绝。
        error.Frames = Display(head, false);
        var state = error.NativeTraceback ??= new NativeTracebackState();
        state.Head = head;
        state.SelectedHead = true;
        return error;
    }

    // 只在明确选择过尾链的冷路径派生显示帧；不可由显示帧、名称或用户字段反造节点。
    internal static PyStackFrame[] Display(PyNativeTraceback? head, bool includeLive)
    {
        int live = includeLive ? checked((int)PyTraceback.CaptureDepth()) : 0;
        int count = live;
        for (var node = head; node is not null; node = node.Next) count++;
        var frames = new PyStackFrame[count];
        for (var node = head; node is not null; node = node.Next)
            frames[--count] = node.Frame.Display(node.Line);
        for (int i = 0; i < live; i++)
            frames[i] = PyTraceback.GetCallerLocation(i + 1);
        return frames;
    }
}
