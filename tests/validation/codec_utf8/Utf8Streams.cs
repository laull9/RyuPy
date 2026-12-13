// 对实际运行时二进制流做严格 UTF-8 读取和写入；没有公开的 Python 流包装器。
using System.Text;
using RyuPy.Runtime;

namespace Utf8Prototype;

internal sealed class Reader(object stream)
{
    private readonly Incremental decoder = new();
    internal PyBytes PendingBytes => decoder.Save();
    private readonly StringBuilder text = new();
    internal string PendingText => text.ToString();

    internal void Reset()
    {
        decoder.Reset();
        text.Clear();
    }

    internal void Seek(long offset, long whence = 0)
    {
        PyOps.CallMethod(stream, "seek", [offset, whence], [], []);
        Reset();
    }

    // size 控制底层每次读取字节，chars 控制返回码点数；StreamReader 的 EOF 不是 final=True。
    internal string Read(long size = -1, long chars = -1)
    {
        long limit = chars < 0 ? size : chars;
        long count = PyText.Length(PendingText);
        while (limit < 0 || count < limit)
        {
            object? input = PyOps.CallMethod(stream, "read", size < 0 ? [] : [size], [], []);
            if (input is not PyBytes bytes) throw new PyTypeError("expected binary stream");
            string chunk = decoder.Decode(bytes, final: false);
            text.Append(chunk);
            count += PyText.Length(chunk);
            if (bytes.Count == 0) break;
        }
        string buffer = PendingText;
        int end = limit < 0 || count <= limit ? buffer.Length : PyText.OffsetOf(buffer, limit);
        string answer = buffer[..end];
        text.Remove(0, end);
        return answer;
    }
}

internal sealed class Writer(object stream)
{
    internal void Write(object value)
    {
        PyBytes encoded = StrictUtf8.Encode(value).Data;
        PyOps.CallMethod(stream, "write", [encoded], [], []);
    }
}
