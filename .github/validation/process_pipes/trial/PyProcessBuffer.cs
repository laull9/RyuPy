#if NATIVE_PROCESS_PIPES_V1
// 私有管道输出实验：同一进程、阻塞管道、单写者。缓冲区持有字节副本而非用户借用视图。
using System;

namespace RyuPy.Runtime;

internal sealed class PyProcessBuffer : PyNativeObject
{
    private readonly LinuxPipeEndpoint _stream;
    private readonly string _name;
    private readonly byte[] _data = new byte[8192];
    private int _count;
    internal bool Closed { get; private set; }
    internal PyProcessBuffer(string name, LinuxPipeEndpoint stream)
    {
        _name = name;
        _stream = stream;
    }

    public override string TypeName => "BufferedWriter";
    public override object? GetAttr(string name) => name switch
    {
        "name" => _name,
        "mode" => "wb",
        "closed" => Closed,
        "write" or "flush" or "close" or "readable" or "writable" or "seekable" or "isatty" =>
            new PyBuiltinMethod(this, name, static (receiver, method, args, names, _) =>
                ((PyProcessBuffer)receiver).Call(method, args, names)),
        _ => throw Missing(name),
    };

    private object? Call(string method, object?[] args, string[] names)
    {
        if (names.Length != 0)
            throw new PyTypeError($"BufferedWriter.{method}() takes no keyword arguments");
        if (method == "write")
        {
            if (args.Length != 1)
                throw new PyTypeError($"BufferedWriter.write() takes exactly one argument ({args.Length} given)");
            // 参数导出先于 closed 检查。原始字节，不调用 __bytes__、迭代或文本编码。
            return PyIO.Guard(() =>
            {
                ReadOnlySpan<byte> source = PyBinaryBuffer.Read(args[0]);
                Append(source);
                return (long)source.Length;
            });
        }
        if (args.Length != 0)
            throw new PyTypeError($"BufferedWriter.{method}() takes no arguments ({args.Length} given)");
        if (method == "close") return PyIO.Guard(() => { CloseBytes(); return PyNone.Instance; });
        if (method == "flush") return PyIO.Guard(() => { FlushBytes(); return PyNone.Instance; });
        if (Closed) throw new PyValueError("I/O operation on closed file");
        return method == "writable";
    }

    internal void Append(ReadOnlySpan<byte> data)
    {
        if (Closed) throw new PyValueError("write to closed file");
        _stream.Check();
        if (data.Length > _data.Length - _count) Drain();
        while (data.Length > _data.Length)
            data = data[_stream.WriteSome(data)..]; // 大写入短写后，仅余下不足一块时才入缓存。
        if (!data.IsEmpty)
        {
            data.CopyTo(_data.AsSpan(_count));
            _count += data.Length;
        }
    }

    private void Drain()
    {
        if (_count == 0) return;
        int sent = 0;
        try
        {
            while (sent < _count) sent += _stream.WriteSome(_data.AsSpan(sent, _count - sent));
        }
        finally
        {
            // 若短写之后抛异常，下次 flush 不得重放已接受的前缀。
            if (sent > 0)
            {
                _count -= sent;
                _data.AsSpan(sent, _count).CopyTo(_data);
            }
        }
    }

    internal void FlushBytes()
    {
        if (Closed) throw new PyValueError("flush of closed file");
        _stream.Check();
        Drain();
    }

    internal void CheckOwner() => _stream.Check();
    internal void Revoke() { Closed = true; _count = 0; }

    internal void CloseBytes()
    {
        if (Closed) return;
        _stream.Check();
        try { FlushBytes(); }
        finally { Closed = true; }
    }
}
#endif
