// 用十六进制传递字节、独立十六进制码点传递文本；每例保留真实输出或错误范围。
using System;
using System.Collections.Generic;
using System.Text;
using RyuPy.Runtime;
using Utf8Prototype;

static string Hex(PyBytes b) => Convert.ToHexString(b.Span);
static string EncodeHex(string text) => Convert.ToHexString(new UTF8Encoding(false, true).GetBytes(text));
static string Attempt(Func<string> action)
{
    try { return action(); }
    catch (PyUnicodeError error)
    {
        object?[] a = error.Args;
        if (a.Length != 5 || a[0] is not "utf-8") throw;
        string value = a[1] switch
        {
            PyBytes bytes => Hex(bytes),
            string text => string.Join(".", Array.ConvertAll(PyText.Items(text), c =>
            {
                string ch = (string)c!;
                return (ch.Length == 1 ? ch[0] : char.ConvertToUtf32(ch, 0)).ToString("X");
            })),
            _ => throw new InvalidOperationException()
        };
        return $"{error.PyTypeName}:{value}:{a[2]}:{a[3]}:{a[4]}:{error.PyMessage}";
    }
}

static string Decode(PyBytes bytes, bool final) => Attempt(() =>
{
    var result = StrictUtf8.Decode(bytes.Span, final);
    return $"{result.Consumed}:{EncodeHex(result.Text)}";
});

static string Increment(PyBytes a, PyBytes b)
{
    var decoder = new Incremental();
    var records = new List<string>();
    void Step(PyBytes bytes, bool final)
    {
        records.Add(Attempt(() => EncodeHex(decoder.Decode(bytes, final))));
        records.Add(Hex(decoder.Save()));
    }
    Step(a, false);
    var saved = decoder.Save();
    Step(b, true);
    Step(new PyBytes([]), true);
    decoder.Reset();
    records.Add(Hex(decoder.Save()));
    decoder.Restore(saved);
    Step(b, false);
    return string.Join("|", records);
}

static string Read(PyBytes data)
{
    object stream = PyIO.CreateBytesIO([data], [], [])!;
    var reader = new Reader(stream);
    var records = new List<string>();
    void Step(int size, int chars = -1)
    {
        records.Add(Attempt(() => EncodeHex(reader.Read(size, chars))));
        records.Add(Hex(reader.PendingBytes));
        records.Add(EncodeHex(reader.PendingText));
        records.Add(PyOps.CallMethod(stream, "tell", [], [], [])!.ToString()!);
    }
    Step(0); Step(1); Step(4, 1); Step(1, 3); Step(-1); Step(-1);
    reader.Seek(0); Step(3);
    reader.Reset(); Step(-1);
    return string.Join("|", records);
}

static string Encode(string points, bool writer)
{
    var raw = new StringBuilder();
    foreach (string part in points.Split('.', StringSplitOptions.RemoveEmptyEntries))
    {
        int point = Convert.ToInt32(part, 16);
        raw.Append((char)(point >> 16)).Append((char)(point & 65535));
    }
    string value = PyOps.UnicodeFromCodePoints(raw.ToString());
    if (writer)
    {
        object stream = PyIO.CreateBytesIO([], [], [])!;
        var sink = new Writer(stream);
        sink.Write("A");
        string result = Attempt(() => { sink.Write(value); return "ok"; });
        return result + "|" + Hex((PyBytes)PyOps.CallMethod(stream, "getvalue", [], [], [])!);
    }
    return Attempt(() =>
    {
        var encoded = StrictUtf8.Encode(value);
        var check = StrictUtf8.Decode(encoded.Data.Span, true);
        if (check.Text != value || check.Consumed != encoded.Data.Count) throw new InvalidOperationException();
        return $"{encoded.Consumed}:{Hex(encoded.Data)}";
    });
}

while (Console.ReadLine() is string line)
{
    string[] parts = line.Split(' ');
    if (parts[0] is "E" or "W")
    {
        Console.WriteLine(Encode(parts[1], parts[0] == "W"));
        continue;
    }
    var data = new PyBytes(Convert.FromHexString(parts[1]));
    Console.WriteLine(parts[0] switch
    {
        "D" => Decode(data, false) + "|" + Decode(data, true),
        "I" => Increment(data, new PyBytes(Convert.FromHexString(parts[2]))),
        "R" => Read(data),
        _ => throw new InvalidOperationException()
    });
}
