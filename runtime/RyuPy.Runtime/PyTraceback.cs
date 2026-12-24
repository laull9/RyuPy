// 编译帧栈、混合执行域异常报告与SystemExit退出规则；格式化保持真实异常链和帧顺序。
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;

namespace RyuPy.Runtime;

/// <summary>
/// 运行时栈帧记录、未捕获异常报告与 traceback 文本。
/// </summary>
/// <remarks>
/// # 栈帧是怎么来的
///
/// RyuPy 没有解释器循环，栈帧只能靠编译器插入的钩子维护：
/// <list type="bullet">
/// <item>函数入口调用 <see cref="PushFrame"/> 取得自己的深度；</item>
/// <item>每条语句前调用 <see cref="SetLine"/> 更新当前行号（写一个静态字段，成本可忽略）；</item>
/// <item>正常返回前调用 <see cref="PopTo"/> 弹栈；异常被捕获时也调用 <see cref="PopTo"/>
/// 把被展开的帧丢掉；</item>
/// <item>抛出异常前调用 <see cref="Attach"/> 把当前栈快照挂到异常对象上。</item>
/// </list>
///
/// 快照取的是每个帧**当前所在的行**：对最内层就是出错行，对调用者就是调用点所在行，
/// 与 CPython 的 traceback 一致。栈本身是 <see cref="List{T}"/>，只在 push/pop 时变化。
///
/// # 未捕获异常
///
/// 入口包装器的 <c>catch (PyBaseException)</c> 调用 <see cref="Report"/>：把 traceback 写 stderr、
/// 退出码 1，与 CPython 相同。<c>SystemExit</c> 单独处理：<c>sys.exit(3)</c> 应当返回 3
/// 而不是打印 traceback。
/// </remarks>
public static partial class PyTraceback
{
    private const string Header = "Traceback (most recent call last):";
    private const string CauseSeparator =
        "\nThe above exception was the direct cause of the following exception:\n\n";
    private const string ContextSeparator =
        "\nDuring handling of the above exception, another exception occurred:\n\n";

    /// <summary>帧栈的初始容量；超过时成倍增长。</summary>
    private const int InitialFrameCapacity = 128;

    /// <summary>
    /// 帧栈用两个平行数组而不是 <c>List&lt;FrameSlot&gt;</c>。
    /// </summary>
    /// <remarks>
    /// 每次函数调用都会 <see cref="PushFrame"/>，用对象表示一帧等于「每次调用一次分配」。
    /// 平行数组只在扩容时分配，压栈 / 弹栈 / 改行号都是纯字段写入。函数名是编译器
    /// 生成的字符串常量，数组里保存引用即可。
    /// </remarks>
    private static string[] _functions = new string[InitialFrameCapacity];
    private static string[] _files = new string[InitialFrameCapacity];
    private static int[] _lines = new int[InitialFrameCapacity];

    /// <summary>当前栈深度（有效帧数）。</summary>
    private static int _depth;

    /// <summary>默认源文件名；没有逐帧信息时兜底。</summary>
    private static string _file = "<ryupy>";

    /// <summary>设置默认源文件名（traceback 里 <c>File "..."</c> 的内容）。</summary>
    /// <param name="file">文件名。</param>
    public static void SetFile(string file) => _file = file;

    /// <summary>
    /// Python 递归深度上限（默认 1000，可用环境变量 <c>RYUPY_RECURSION_LIMIT</c> 覆盖）。
    /// </summary>
    /// <remarks>
    /// 用「帧数」而不是「CLR 栈字节数」做守卫：CLR 的栈溢出无法被捕获，进程会直接终止；
    /// 而 Python 承诺抛出可捕获的 <c>RecursionError</c>。默认值比 CPython 保守一些，
    /// 因为一层 Python 调用在 CLR 上会占好几层栈帧。
    /// </remarks>
    private static readonly int RecursionLimit = ReadRecursionLimit();

    // 原生 sys 只读同一个守卫；不重新解析环境，也不查询可用 CLR 栈空间。
    internal static long NativeRecursionLimit => RecursionLimit;

    private static int ReadRecursionLimit()
    {
        string? raw = Environment.GetEnvironmentVariable("RYUPY_RECURSION_LIMIT");
        if (raw is not null && int.TryParse(raw, out int parsed) && parsed > 0)
        {
            return parsed;
        }
        return 1000;
    }

    /// <summary>压入一帧，返回该帧的深度（1 起）。</summary>
    /// <param name="file">该帧所属源文件；多模块程序用逐帧文件名。</param>
    /// <param name="function">函数名；模块顶层传 <c>&lt;module&gt;</c>。</param>
    public static long PushFrame(string file, string function) => PushFrameCore(file, function, null);

    // 原入口也写null，确保未知/纯静态帧不会借用上一层或旧深度的函数来源。
    private static long PushFrameCore(string file, string function, object? origin)
    {
        CheckDepth();
        if (_depth == _functions.Length)
        {
            Array.Resize(ref _functions, _depth * 2);
            Array.Resize(ref _files, _depth * 2);
            Array.Resize(ref _lines, _depth * 2);
            Array.Resize(ref _origins, _depth * 2);
            NativeGrow(_functions.Length);
        }
#if TRACE_ADAPTER_TEST
        AdapterPush(_depth);
#endif
        ProductPush(_depth);
        _functions[_depth] = function;
        _files[_depth] = file;
        _lines[_depth] = 0;
        _origins[_depth] = origin;
        _depth++;
        return _depth;
    }

    /// <summary>验证下一次 Python 调用的深度，不压入帧；无可观察函数体的守卫内联仍必须保留此检查。</summary>
    public static void CheckDepth()
    {
        // 与普通入口共享同一限额和错误，不能因省略叶函数帧而吞掉可捕获异常。
        if (_depth >= RecursionLimit)
            throw PyTraceProduct.NativeFresh(new PyRecursionError("maximum recursion depth exceeded"));
    }

    /// <summary>保存调用者帧深度；原生回调捕获异常后用 PopTo(depth + 1) 恢复，不创建虚假帧。</summary>
    public static long CaptureDepth() => _depth;

    /// <summary>警告冷路径读取调用位置；越过已编译帧时遵循 sys:1，不增加热路径分配。</summary>
    public static PyStackFrame GetCallerLocation(long stacklevel)
    {
        long offset = Math.Max(1, stacklevel);
        if (offset > _depth) return new PyStackFrame("sys", "", 1);
        int index = _depth - (int)offset;
        return new PyStackFrame(_files[index], _functions[index], _lines[index]);
    }

    /// <summary>更新最内层帧的当前行号。</summary>
    /// <param name="line">行号（1 起）。</param>
    public static void SetLine(int line)
    {
        // 同一行里的多条语句（循环体、连续赋值）会重复设置；比较后再写，
        // 避免无意义地打断 CPU 的写缓冲
        if (_depth > 0 && _lines[_depth - 1] != line)
        {
#if CIL_ENTRY_PROBE
            // 函数实际到达首个正行号才记录。无帧内联、无位置代码及未知来源都不能据此标为已执行。
            if (line > 0 && _lines[_depth - 1] == 0) CilEntryProbe.Observe(line);
#endif
            _lines[_depth - 1] = line;
        }
    }

    /// <summary>弹栈到指定深度：保留前 <paramref name="depth"/> 帧。</summary>
    /// <param name="depth"><see cref="PushFrame"/> 返回的深度。</param>
    public static void PopTo(long depth)
    {
        if (depth >= 1 && depth <= _depth)
        {
#if TRACE_ADAPTER_TEST
            Array.Clear(_adapterActivations, (int)depth - 1, _depth - (int)depth + 1);
#endif
            if (_nativeGenerators is not null || _nativeFrames is not null)
                NativePop((int)depth - 1, _depth - (int)depth + 1);
            Array.Clear(_origins, (int)depth - 1, _depth - (int)depth + 1);
            _depth = (int)depth - 1;
        }
    }

    /// <summary>把当前栈快照挂到异常对象上（已经有快照时不覆盖）。</summary>
    /// <param name="exception">即将抛出的异常。</param>
    public static void Attach(object exception)
    {
        if (PyTraceProduct.Enabled)
            throw new InvalidOperationException("legacy Attach is forbidden inside trace V1");
        if (exception is not PyBaseException ex || ex.Frames.Length > 0)
        {
            return;
        }
        var frames = new PyStackFrame[_depth];
        // 最内层在前：倒序保存，格式化时再反过来输出
        for (int i = 0; i < _depth; i++)
        {
            int slot = _depth - 1 - i;
            string file = string.IsNullOrEmpty(_files[slot]) ? _file : _files[slot];
            frames[i] = new PyStackFrame(file, _functions[slot], _lines[slot]);
        }
        ex.Frames = frames;
    }

    /// <summary>把异常（含原因链与上下文链）渲染成 CPython 风格的多段文本。</summary>
    /// <param name="exception">异常对象。</param>
    public static string Format(PyBaseException exception)
    {
        var builder = new StringBuilder();
        AppendChain(builder, exception, 0, new HashSet<PyBaseException>(ReferenceEqualityComparer.Instance));
        return builder.ToString();
    }

    private static void AppendPart(StringBuilder builder, List<string>? parts, string text)
    {
        builder.Append(text); parts?.Add(text);
    }

    internal static string[] FormatParts(PyBaseException exception, long? limit, bool chain)
    {
        var parts = new List<string>();
        AppendChain(new StringBuilder(), exception, 0,
            new HashSet<PyBaseException>(ReferenceEqualityComparer.Instance), limit, chain, parts);
        return parts.ToArray();
    }

    // 仅公开traceback当前处理态接口使用真实可写传播链。其他文本ABI仍使用旧Frames。
    internal static string[] FormatHandledParts(PyBaseException exception, long? limit, bool chain)
    {
        var snapshots = new Dictionary<PyBaseException, PyStackFrame[]>(ReferenceEqualityComparer.Instance);
        if (!TrySnapshotHandledChain(exception, chain, snapshots))
            return FormatParts(exception, limit, chain);
        var parts = new List<string>();
        AppendHandledChain(new StringBuilder(), exception, 0,
            new HashSet<PyBaseException>(ReferenceEqualityComparer.Instance), limit, chain, parts, snapshots);
        return parts.ToArray();
    }

    // 先验证并冻结全部实际展示的链，避免用户异常str()中改写其他tb_next干扰本次快照。
    // 任何未证明/foreign/正在传播的异常均走完整旧路径，不混用不同来源。
    private static bool TrySnapshotHandledChain(PyBaseException exception, bool chain,
        Dictionary<PyBaseException, PyStackFrame[]> snapshots)
    {
        for (int depth = 0; ; depth++)
        {
            if (exception.ForeignObject is not null
                || exception.NativeTraceback is not { MatchedReceiver: true, Head: { } head })
                return false;
            // 真实既有getter可能仍投影已退出V1的历史；只接受实际私有legacy数组。
            if (!exception.OwnsLegacyFrameStorage(exception.Frames)) return false;
            int count = 0;
            for (PyNativeTraceback? node = head; node is not null; node = node.Next) count++;
            var frames = new PyStackFrame[count];
            int index = count;
            // native traceback从外向内；旧渲染器的帧数组从内向外。
            for (PyNativeTraceback? node = head; node is not null; node = node.Next)
                if (!node.Frame.TryLocationAt(node.Line, out frames[--index])) return false;
            snapshots.Add(exception, frames);
            if (!chain || depth > 16) return true;
            PyBaseException? next = exception.Cause
                ?? (exception.SuppressContextFlag ? null : exception.Context);
            if (next is null || snapshots.ContainsKey(next)) return true;
            exception = next;
        }
    }

    private static void AppendHandledChain(StringBuilder builder, PyBaseException exception, int depth,
        HashSet<PyBaseException> seen, long? limit, bool chain, List<string> parts,
        Dictionary<PyBaseException, PyStackFrame[]> snapshots)
    {
        // 与旧渲染器一致的顺序/环/深度合同，但不改动旧AppendChain/AppendSingle及V1调用边。
        seen.Add(exception);
        if (depth <= 16 && chain)
        {
            if (exception.Cause is { } cause)
            {
                if (!seen.Contains(cause))
                {
                    AppendHandledChain(builder, cause, depth + 1, seen, limit, chain, parts, snapshots);
                    AppendPart(builder, parts, CauseSeparator);
                }
            }
            else if (!exception.SuppressContextFlag && exception.Context is { } context && !seen.Contains(context))
            {
                AppendHandledChain(builder, context, depth + 1, seen, limit, chain, parts, snapshots);
                AppendPart(builder, parts, ContextSeparator);
            }
        }

        PyStackFrame[] frames = snapshots[exception];
        int total = frames.Length;
        int count = limit is null ? total : (int)Math.Min(total, limit == long.MinValue ? long.MaxValue : Math.Abs(limit.Value));
        int start = limit is < 0 ? total - count : 0;
        if (count > 0)
        {
            AppendPart(builder, parts, Header + "\n");
            for (int i = start; i < start + count; i++)
            {
                PyStackFrame frame = frames[frames.Length - 1 - i];
                AppendPart(builder, parts, $"  File \"{frame.File}\", line {frame.Line}, in {frame.Function}\n");
            }
        }
        // 真实异常对象仅渲染一次；零limit禁止旧Frames内容输出，保留原Render/Suppress能力边。
        AppendSingle(builder, exception, 0, parts);
    }

    /// <summary>退出回调的不可传播异常只报告本体，不修改或展开原异常链。</summary>
    public static string FormatSingle(PyBaseException exception)
    {
        var builder = new StringBuilder();
        AppendSingle(builder, exception);
        return builder.ToString();
    }

    private static void AppendChain(StringBuilder builder, PyBaseException exception, int depth, HashSet<PyBaseException> seen, long? limit = null, bool chain = true, List<string>? parts = null)
    {
        // 异常链可能成环；身份集合避免同一实例反复报告，深度上限仍保护特别长的无环链。
        seen.Add(exception);
        if (depth > 16)
        {
            AppendSingle(builder, exception, limit, parts);
            return;
        }

        if (chain && exception.Cause is not null)
        {
            if (!seen.Contains(exception.Cause))
            {
                AppendChain(builder, exception.Cause, depth + 1, seen, limit, chain, parts);
                AppendPart(builder, parts, CauseSeparator);
            }
        }
        else if (chain && !exception.SuppressContextFlag && exception.Context is not null && !seen.Contains(exception.Context))
        {
            AppendChain(builder, exception.Context, depth + 1, seen, limit, chain, parts);
            AppendPart(builder, parts, ContextSeparator);
        }
        AppendSingle(builder, exception, limit, parts);
    }

    private static void AppendSingle(StringBuilder builder, PyBaseException exception, long? limit = null, List<string>? parts = null)
    {
        PyStackFrame[] frames = exception.Frames;
        PyStackFrame[] foreignFrames = exception.ForeignObject?.TracebackFrames() ?? [];
        int total = frames.Length + foreignFrames.Length;
        int count = limit is null ? total : (int)Math.Min(total, limit == long.MinValue ? long.MaxValue : Math.Abs(limit.Value));
        int start = limit is < 0 ? total - count : 0;
        int end = start + count;
        if (count > 0)
        {
            AppendPart(builder, parts, Header + "\n");
            int compiledEnd = Math.Min(end, frames.Length);
            if (start < compiledEnd && exception.ForeignObject is not null)
                AppendPart(builder, parts, "  [RyuPy 编译栈]\n");
            // 展示序固定为compiled域从外至内，随后CP域从外至内；limit对完整帧序统一截取。
            for (int i = start; i < compiledEnd; i++)
            {
                PyStackFrame frame = frames[frames.Length - 1 - i];
                AppendPart(builder, parts, $"  File \"{frame.File}\", line {frame.Line}, in {frame.Function}\n");
            }
            int foreignStart = Math.Max(start, frames.Length);
            if (foreignStart < end) AppendPart(builder, parts, "  [CPython 解释栈]\n");
            for (int i = foreignStart; i < end; i++)
            {
                PyStackFrame frame = foreignFrames[i - frames.Length];
                AppendPart(builder, parts, $"  File \"{frame.File}\", line {frame.Line}, in {frame.Function}\n");
            }
        }
        string rendered;
        try
        {
            rendered = exception.Render();
        }
        catch (PyBaseException error)
        {
            PyTraceProduct.Suppress(error);
            // 报告异常时不能被用户 __str__ 再次打断；普通 str(exc) 仍传播原错误。
            rendered = PyNativeExceptionDisplay.Name(exception) + ": <exception str() failed>";
        }
        AppendPart(builder, parts, rendered + "\n");
    }

    /// <summary>把未捕获异常写到 stderr（格式与 CPython 一致）。</summary>
    /// <param name="exception">未被捕获的异常。</param>
    public static void Report(PyBaseException exception)
    {
        using var diagnosticScope = PyDiagnosticScopeRequest.Begin();
        PyTraceProduct.Terminal(exception);
        // stdout 是带缓冲的：若不先刷新，缓冲区里的输出会出现在 stderr 之后，
        // 甚至随进程退出顺序不同而丢失
        try { Builtins.Flush(); } catch (Exception error) { PyTraceProduct.Suppress(error); }
        string formatted = Format(exception);
        try { PySystem.Write(PySystem.Stderr, formatted); PySystem.Flush(PySystem.Stderr); }
        catch (Exception error)
        {
            PyTraceProduct.Suppress(error);
            // 用户替换的stderr可能失效，错误报告自身不能变成未处理CLR异常。
            try { Console.Error.Write(formatted); Console.Error.Flush(); }
            catch (Exception) { }
        }
    }

    /// <summary>
    /// 把意外泄漏到顶层的 CLR 异常映射成 Python 异常并报告。
    /// </summary>
    /// <remarks>
    /// 正常情况下所有错误都应该已经是 <see cref="PyBaseException"/>；这里是**兜底**：
    /// 静态 i64 算术（<c>add.ovf</c> 等）仍可能抛 .NET 的 <see cref="OverflowException"/>。
    /// 若任其逃逸，进程会打印 "Unhandled exception. System.OverflowException" 与 .NET
    /// 调用栈——既不是 Python 的错误信息，也把实现细节泄漏给用户。
    ///
    /// 未知异常统一映射为 <c>RuntimeError</c>，并保留原始消息；这比让 .NET 打印栈更接近
    /// 「程序出错但按 Python 的方式退出」（退出码 1、最后一行 <c>Type: message</c>）。
    /// </remarks>
    /// <param name="exception">逃逸到顶层的 CLR 异常。</param>
    public static void ReportClr(Exception exception)
    {
        Report(PyErrors.FromClr(exception));
    }

    /// <summary>
    /// 把 <c>SystemExit</c> 转成进程退出码：<c>None</c> → 0，整数 → 该值，
    /// 其它值 → 打印 <c>str(code)</c> 到 stderr 并退出 1。
    /// </summary>
    /// <param name="exit">退出请求。</param>
    public static int SystemExitCode(PySystemExit exit)
    {
        using var diagnosticScope = PyDiagnosticScopeRequest.Begin();
        // 与 CPython 一致：退出时先把 stdout 的缓冲写出去
        try { Builtins.Flush(); }
        catch (Exception error) { Report(error as PyBaseException ?? PyIO.FileSystemError(error)); return 120; }
        object? code = exit.Code;
        if (code is IPyForeignObject foreign && foreign.IsInstanceOf(PyType.Get("int"))) code = foreign.ReadScalar("int");
        switch (code)
        {
            case null:
            case PyNone:
                return 0;
            case bool b:
                return b ? 1 : 0;
            case long l:
                return unchecked((int)l);
            case System.Numerics.BigInteger big:
                if (big < long.MinValue || big > long.MaxValue) {
                    SafeExitError("OverflowError: Python int too large to convert to C long\n"); return -1;
                }
                return unchecked((int)(long)big);
            default:
                // 此时Python调用栈已经展开；新__str__失败只记录其自身调用帧。
                Reset();
                try { SafeExitError(PyRepr.Str(code) + "\n"); }
                catch (PyBaseException error) { SafeExitError("\n"); Report(error); }
                catch (Exception error) { SafeExitError("\n"); ReportClr(error); }
                return 1;
        }
    }

    private static void SafeExitError(string text)
    {
        try { PySystem.Write(PySystem.Stderr, text); PySystem.Flush(PySystem.Stderr); }
        catch (Exception) { try { Console.Error.Write(text); Console.Error.Flush(); } catch (Exception) { } }
    }

    /// <summary>清空帧栈；仅用于同一进程内反复执行多个模块的宿主场景（测试）。</summary>
    public static void Reset()
    {
#if TRACE_ADAPTER_TEST
        Array.Clear(_adapterActivations, 0, _depth);
#endif
        NativePop(0, _depth);
        Array.Clear(_origins, 0, _depth);
        _depth = 0;
    }
}
