// 二进制流直接使用 Stream 的字节位置，BytesIO 与磁盘流共享协议而不提前物化文件。
using System;
using System.IO;

namespace RyuPy.Runtime;

/// <summary>Python I/O 协议的显式运行时实现。</summary>
public sealed class PyIOBinary : PyIOStream
{
    private readonly Stream _stream;
    private readonly string? _name;
    private readonly string _mode;
    private readonly bool _append, _raw;
    /// <summary>按给定配置构造运行时对象。</summary>
    public PyIOBinary(Stream stream, bool readable = true, bool writable = true,
        string? name = null, string mode = "rb+", bool append = false, bool raw = false) : base(readable, writable)
    { _stream = stream; _name = name; _mode = mode; _append = append; _raw = raw; }
    /// <inheritdoc/>
    public override string TypeName => _name is null ? "BytesIO" : _raw ? "FileIO" : CanRead && CanWrite ? "BufferedRandom"
        : CanRead ? "BufferedReader" : "BufferedWriter";
    /// <inheritdoc/>
    protected override bool HasValue => _name is null;
    /// <inheritdoc/>
    protected override object ValueCore() => new PyBytes(((MemoryStream)_stream).ToArray());
    // 只对实际无文件名的内存二进制流签发此绑定，不按公开短名或宿主代理猜测作用域。
    internal bool HasMemoryCloseBinding => HasValue && !_raw && _stream is MemoryStream;
    /// <inheritdoc/>
    public override object? GetAttr(string name) => name == "close" && HasMemoryCloseBinding
        ? new PyBuiltinMethod(this, name, static (receiver, _, args, names, _) => ((PyIOBinary)receiver).BoundClose(args, names))
        : base.GetAttr(name);

    private object BoundClose(object?[] args, string[] names)
    {
        if (names.Length != 0) throw ReadTypeError("BytesIO.close() takes no keyword arguments");
        if (args.Length != 0) throw ReadTypeError($"BytesIO.close() takes no arguments ({args.Length} given)");
        Close();
        return PyNone.Instance;
    }
    /// <inheritdoc/>
    protected override object? ExtraAttribute(string name) => name switch
    {
        "read1" when HasValue && !_raw && CanRead && _stream is MemoryStream => new PyBuiltinMethod(this, name,
            static (receiver, _, args, names, _) => ((PyIOBinary)receiver).ReadOne(args, names)),
        "name" when _name is not null => _name,
        "mode" when _name is not null => _mode,
        _ => base.ExtraAttribute(name),
    };
    // 只开放真实 BytesIO。CLR FileStream 会合并缓存尾部与新读，不能以一次
    // Stream.Read 冒充 BufferedReader.read1；磁盘和原始文件仍走既有边界。
    private object ReadOne(object?[] args, string[] names)
    {
        if (names.Length != 0)
            throw ReadTypeError("BytesIO.read1() takes no keyword arguments");
        if (args.Length > 1)
            throw ReadTypeError($"read1 expected at most 1 argument, got {args.Length}");
        // 参数错误和 __index__ 的副作用早于关闭检查；用户异常原样传播。
        long size = args.Length == 0 ? -1 : ReadSize(args[0]);
        if (Closed) throw ReadValueError("I/O operation on closed file.");
        if (size == 0) return new PyBytes([]);
        return PyIO.Guard(() =>
        {
            long remaining = Math.Max(0, _stream.Length - _stream.Position);
            long wanted = size < 0 ? remaining : Math.Min(size, remaining);
            if (wanted == 0) return new PyBytes([]);
            var bytes = new byte[checked((int)wanted)];
            int count = _stream.Read(bytes, 0, bytes.Length);
            if ((uint)count > (uint)bytes.Length)
                throw new IOException("invalid count from underlying binary read");
            return new PyBytes(count == bytes.Length ? bytes : bytes[..count]);
        })!;
    }

    private static long ReadSize(object? requested)
    {
        if (PyIO.IsNone(requested)) return -1;
        object? integer = requested;
        if (!PyInt.IsInt(integer))
        {
            if (!PyObject.TryMethod(requested, "__index__", [], out integer))
                throw ReadTypeError($"argument should be integer or None, not '{PyRepr.TypeName(requested)}'");
            if (integer is bool) PyWarnings.IndexReturnedStrictSubclass("bool");
            if (!PyInt.IsInt(integer))
                throw ReadTypeError($"__index__ returned non-int (type {PyRepr.TypeName(integer)})");
        }
        if (PyInt.TryI64(integer!, out long size)) return size;
        var wide = PyInt.ToBigInteger(integer!);
        if (wide < long.MinValue || wide > long.MaxValue)
            throw ReadOverflowError($"cannot fit '{PyRepr.TypeName(requested)}' into an index-sized integer");
        return (long)wide;
    }

    // Each cold producer allocates and throws its own concrete exception; it cannot rebind a caller's error.
    private static PyTypeError ReadTypeError(string message)
    {
        if (PyTraceProduct.Enabled) throw PyTraceProduct.NativeFresh(new PyTypeError(message));
        var error = new PyTypeError(message); PyTraceback.Attach(error); PyErrors.Prepare(error); throw error;
    }
    private static PyValueError ReadValueError(string message)
    {
        if (PyTraceProduct.Enabled) throw PyTraceProduct.NativeFresh(new PyValueError(message));
        var error = new PyValueError(message); PyTraceback.Attach(error); PyErrors.Prepare(error); throw error;
    }
    private static PyOverflowError ReadOverflowError(string message)
    {
        if (PyTraceProduct.Enabled) throw PyTraceProduct.NativeFresh(new PyOverflowError(message));
        var error = new PyOverflowError(message); PyTraceback.Attach(error); PyErrors.Prepare(error); throw error;
    }

    /// <inheritdoc/>
    protected override object ReadCore(long size, bool line)
    {
        if (size == 0) return new PyBytes([]);
        using var result = new MemoryStream();
        // 按块读取普通内容；逐行只读到换行，不吞后续字节。
        if (!line)
        {
            var buffer = new byte[8192]; long remaining = size < 0 ? long.MaxValue : size;
            while (remaining > 0)
            {
                int count = _stream.Read(buffer, 0, (int)Math.Min(buffer.Length, remaining));
                if (count == 0) break;
                result.Write(buffer, 0, count); remaining -= count;
            }
        }
        else
        {
            while (size < 0 || result.Length < size)
            {
                int value = _stream.ReadByte(); if (value < 0) break;
                result.WriteByte((byte)value); if (value == 10) break;
            }
        }
        return new PyBytes(result.ToArray());
    }
    /// <inheritdoc/>
    protected override bool HintBeforeOpen => _name is not null;
    /// <inheritdoc/>
    protected override void ValidateWriteValue(object? value)
    {
        if (_name is not null && value is not (PyBytes or PyByteArray)) _ = PyIO.Bytes(value);
    }
    /// <inheritdoc/>
    protected override long WriteCore(object? value)
    {
        byte[] bytes = PyIO.Bytes(value);
        if (_append) _stream.Seek(0, SeekOrigin.End);
        _stream.Write(bytes); return bytes.LongLength;
    }
    /// <inheritdoc/>
    protected override long SeekCore(long offset, long whence)
    {
        if (whence is < 0 or > 2) throw new PyValueError("invalid whence");
        if (whence == 0 && offset < 0) throw new PyValueError("negative seek value");
        // BytesIO 相对定位允许越过起点并钳制到零；磁盘流保留 OS 的无效定位错误。
        if (_name is null && whence != 0)
        {
            long basis = whence == 1 ? _stream.Position : _stream.Length;
            offset = Math.Max(0, checked(basis + offset)); whence = 0;
        }
        return _stream.Seek(offset, (SeekOrigin)whence);
    }
    /// <inheritdoc/>
    protected override long TellCore() => _stream.Position;
    /// <inheritdoc/>
    protected override long TruncateCore(long? size)
    {
        long length = size ?? _stream.Position;
        if (length < 0) throw new PyValueError("negative size value");
        // BytesIO 截断到更大位置不扩展内容，磁盘 truncate 扩展零字节。
        if (_name is not null || length < _stream.Length)
        {
            long position = _stream.Position;
            _stream.SetLength(length); _stream.Position = position;
        }
        return length;
    }
    /// <inheritdoc/>
    protected override void FlushCore() => _stream.Flush();
    /// <inheritdoc/>
    protected override void CloseCore() => _stream.Dispose();
}
