// 与原版逐行比较。外来对象必须仅进入对应 ABI、保持反向标记与对象身份。
using RyuPy.Runtime;
using static RyuPy.Runtime.PyOps;

internal static class Program
{
    private static string Check(int op, object a, object b, bool rich)
    {
        try
        {
            if (!rich) return Compare(op, a, b) ? "T" : "F";
            object result = CompareValue(op, a, b);
            if (ReferenceEquals(result, BoxBool(true))) return "T";
            if (ReferenceEquals(result, BoxBool(false))) return "F";
            throw new InvalidOperationException("布尔单例身份不一致");
        }
        catch (PyBaseException e)
        {
            return e.GetType().Name;
        }
    }

    private static void Main()
    {
        var stub = new ForeignSentinel();
        if (!ReferenceEquals(CompareValue(Eq, "buy", stub), stub)
            || !ReferenceEquals(CompareValue(Ne, stub, "buy"), "buy")
            || !Compare(Eq, "buy", stub) || Compare(Ne, stub, "buy") || stub.Calls != 4)
            throw new InvalidOperationException("外来比较存在差异");
        string split = PyUnicodePoints.FromPoints("\0\ud83d\0\ude03");
        string paired = "\ud83d\ude03";
        if (Compare(Eq, split, paired) || !Compare(Ne, split, paired))
            throw new InvalidOperationException("显式代理边界混淆");
        object[] values = ["", "buy", "view", "𪛖", "🦜", "a\0b", "a", new string('q', 1000),
            "\ud800", "\udc00", split, paired, "é", "e\u0301", 1L, 2L, true, false, double.NaN, 1.0];
        foreach (object a in values)
        foreach (object b in values)
        foreach (int op in new[] { Eq, Ne, Lt, Le, Gt, Ge, 999 })
            Console.WriteLine($"{Check(op, a, b, true)}:{Check(op, a, b, false)}");
    }

    private sealed class ForeignSentinel : IPyForeignObject
    {
        public int Calls;
        private Exception Unexpected() { Calls++; return new InvalidOperationException("foreign callback must not run"); }
        public object ForeignType => throw Unexpected();
        public bool IsExceptionClass => throw Unexpected();
        public object ReadScalar(string kind) => throw Unexpected();
        public object? Item(object? key) => throw Unexpected();
        public void WriteItem(object? key, object? value, bool deleting) => throw Unexpected();
        public IPyIterator Iterate() => throw Unexpected();
        public long Length() => throw Unexpected();
        public bool Truth() => throw Unexpected();
        public long Hash() => throw Unexpected();
        public object Binary(int operation, object? other, bool reverse) => throw Unexpected();
        public bool Compare(int operation, object? other, bool reverse) { Calls++; return reverse; }
        public object RichCompare(int operation, object? other, bool reverse) { Calls++; return reverse ? this : other!; }
        public object Unary(int operation) => throw Unexpected();
        public bool IsInstanceOf(object type) => throw Unexpected();
        public bool Accepts(object? value) => throw Unexpected();
        public bool MatchesException(PyBaseException error) => throw Unexpected();
        public PyStackFrame[] TracebackFrames() => throw Unexpected();
        public void SynchronizeException(PyBaseException error, bool write) => throw Unexpected();
        public object? Invoke(object?[] args, string[] names, object?[] values) => throw Unexpected();
    }
}
