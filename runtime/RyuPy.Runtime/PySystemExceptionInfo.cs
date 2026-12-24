// sys.exc_info 的本机只读冷路径：真实活异常上下文与既有原生 traceback，不生成或重放传播链。
namespace RyuPy.Runtime;

public static partial class PySystem
{
    internal static PyTuple ReadNativeExceptionInfo()
    {
        if (PyTraceProduct.Enabled)
            throw new PyNotImplementedError("sys.exc_info is not supported in trace V1");
        if (PyProvider.Current is not null)
            throw new PyNotImplementedError("native sys.exc_info does not observe provider exception state");

        // 实际编译调用点须已有来源；不读取模块名字、getter 或最近抛出的异常来恢复上下文。
        if (PyTraceback.CallerSource(1).Code is null)
            throw new PyNotImplementedError("native sys.exc_info requires a known compiled call site");

        PyBaseException? error = PyErrors.Current;
        if (error is null)
            return new PyTuple([PyNone.Instance, PyNone.Instance, PyNone.Instance]);

        // 当前语言接口按 3.12 从仍在处理的异常值读取其实际类型/链头。
        // 旧显示Frames、无接收链的宿主错误与外部异常不能冒充真实原生 traceback。
        if (error.ForeignObject is not null || error.NativeTraceback?.Head is not { } head)
            throw new PyNotImplementedError("native sys.exc_info requires an active exception with a native traceback");
        if (error.PythonClass is { } owner && owner.TryLookup("__traceback__", out _, out _))
            throw new PyNotImplementedError("native sys.exc_info does not support exception traceback overrides");

        return new PyTuple([PyObject.TypeOf(error), error, head]);
    }
}
