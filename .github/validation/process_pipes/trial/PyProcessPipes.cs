// CP 3.12.13：管道文本层按 UTF-8 编码字节累计；跨界要提交整次写入。
#if NATIVE_PROCESS_PIPES_V1
using System;
using System.IO;
using System.Text;
namespace RyuPy.Runtime;

// buffer.write/flush 不得回头刷新此层。宿主保留 OS 描述符所有权。
internal sealed class PipeTextWriter : TextWriter
{
    internal readonly PyProcessBuffer Buffer;
    internal readonly bool LineBuffered;
    private readonly byte[] _text = new byte[8192];
    private int _count;
    internal PipeTextWriter(string name, LinuxPipeEndpoint stream, bool lines)
    {
        Buffer = new PyProcessBuffer(name, stream);
        LineBuffered = lines;
    }

    public override Encoding Encoding { get; } = new UTF8Encoding(false, true);
    public override void Write(string? value)
    {
        Buffer.CheckOwner();
        if (string.IsNullOrEmpty(value)) return;
        int size = Encoding.GetByteCount(value);
        if (size > _text.Length - _count)
        {
            // 字节阈值按完整 write 合并，不能拆成先刷新旧缓存再保留下一段文本。
            byte[] bytes = GC.AllocateUninitializedArray<byte>(checked(size + _count));
            _text.AsSpan(0, _count).CopyTo(bytes);
            Encoding.GetBytes(value.AsSpan(), bytes.AsSpan(_count));
            _count = 0;
            Buffer.Append(bytes);
        }
        else
        {
            _count += Encoding.GetBytes(value.AsSpan(), _text.AsSpan(_count));
            if (_count == _text.Length) DrainText();
        }
        if (LineBuffered && value.AsSpan().IndexOfAny('\r', '\n') >= 0) Flush();
    }

    private void DrainText()
    {
        if (_count == 0) return;
        int n = _count;
        _count = 0;
        Buffer.Append(_text.AsSpan(0, n));
    }

    public override void Flush()
    {
        DrainText();
        Buffer.FlushBytes();
    }

    internal void Revoke() { _count = 0; Buffer.Revoke(); }

    internal void CloseText()
    {
        if (Buffer.Closed) return;
        Buffer.CheckOwner();
        try { DrainText(); }
        finally { Buffer.CloseBytes(); }
    }
}
#endif
