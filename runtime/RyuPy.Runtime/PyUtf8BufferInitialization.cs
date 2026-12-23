// 只在独立实验中开放真实 object.__new__ → 用户 __init__ → 精确原生初始化槽。
// 永不分配代理包装器。错误绑定、验证失败、获得新 owner、初始化成功四个时点相互独立。
#if NATIVE_UTF8_BUFFER_INIT
using System;
using System.IO;

namespace RyuPy.Runtime;

internal sealed partial class PyUtf8Buffer
{
    internal static PyUtf8Buffer Allocate(PyClass? type)
    {
        if (!NativeDomain) throw OutOfScope("external stream allocation");
        type?.RequireUtf8Ready();
        return new PyUtf8Buffer { Subtype = type };
    }

    private string CheckInitialized()
    {
        if (!initialized) throw new PyValueError("I/O operation on uninitialized object");
        return "strict";
    }
    private static readonly string[] InitNames = ["buffer", "encoding", "errors", "newline", "line_buffering", "write_through"];

    private void Initialize(object?[] args, string[] names, object?[] values)
    {
        if (!NativeDomain) throw OutOfScope("external stream initialization");
        Subtype?.RequireUtf8Ready();
        // 绑定失败不动现有连接，也不调用用户流或转换协议。
        if (args.Length + names.Length > 6)
            throw new PyTypeError($"TextIOWrapper() takes at most 6 arguments ({args.Length + names.Length} given)");
        if (args.Length == 0 && Array.IndexOf(names, "buffer") < 0)
            throw new PyTypeError("TextIOWrapper() missing required argument 'buffer' (pos 1)");
        object?[] bound = [null, null, null, null, false, false];
        args.CopyTo(bound, 0);
        int seen = (1 << args.Length) - 1;
        for (int i = 0; i < names.Length; i++)
        {
            int n = Array.IndexOf(InitNames, names[i]);
            if (n < 0) throw new PyTypeError($"'{names[i]}' is an invalid keyword argument for TextIOWrapper()");
            if ((seen & (1 << n)) != 0)
                throw new PyTypeError($"argument for TextIOWrapper() given by name ('{names[i]}') and position ({n + 1})");
            seen |= 1 << n; bound[n] = values[i];
        }
        if (bound[4] is not bool lines || bound[5] is not bool writeThrough)
            throw OutOfScope("non-bool buffering flag");
        if (bound[1] is not string label || !(label.Equals("utf-8", StringComparison.OrdinalIgnoreCase)
            || label.Equals("utf8", StringComparison.OrdinalIgnoreCase))) throw OutOfScope("encoding other than explicit utf-8");
        if (!PyIO.IsNone(bound[2]) && bound[2] is not "strict") throw OutOfScope("non-strict codec policy");
        if (!PyIO.IsNone(bound[3]) && bound[3] is not string) throw OutOfScope("non-string newline");
        if (bound[0] is not PyIOBinary binary || binary.BorrowBytes() is not MemoryStream storage)
            throw OutOfScope("buffer without exact native BytesIO storage");

        // 进入 C 初始化后标记 uninitialized；非法换行仍保留旧 buffer、编码和标志可观察。
        // 有效换绑不刷新或关闭旧流，之前未交付的文本不能误写进任何一个 buffer。
        initialized = false;
        string? nl = bound[3] as string;
        if (nl is not (null or "" or "\n" or "\r" or "\r\n"))
            throw new PyValueError("illegal newline value: " + nl);
        reader.Reset(); writes.SetLength(0);
        owner = binary; raw = storage; encoding = label; newline = nl; lineBuffering = lines; through = writeThrough;
        if (binary.Closed) throw Closed();
        initialized = true;
    }

    internal sealed class TextInitializer(PyUtf8Buffer? receiver) : PyNativeObject, IPyNativeCallable
    {
        internal static readonly TextInitializer Unbound = new(null);
        public override string TypeName => receiver is null ? "wrapper_descriptor" : "method-wrapper";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" => "__init__", "__qualname__" => "TextIOWrapper.__init__",
            "__objclass__" => PyTextStreamIdentity.Type, "__self__" when receiver is not null => receiver,
            _ => throw Missing(name),
        };

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            var target = receiver;
            if (target is null)
            {
                if (args.Length == 0) throw new PyTypeError("descriptor '__init__' of '_io.TextIOWrapper' object needs an argument");
                if (args[0] is not PyUtf8Buffer wrapper)
                {
                    if (PyTextStreamIdentity.Accepts(args[0])) throw OutOfScope("standard or file text stream reinitialization");
                    throw new PyTypeError($"descriptor '__init__' requires a '_io.TextIOWrapper' object but received a '{PyRepr.TypeName(args[0])}'");
                }
                target = wrapper; args = args[1..];
            }
            target.Initialize(args, names, values);
            return PyNone.Instance;
        }
    }
}
#endif
