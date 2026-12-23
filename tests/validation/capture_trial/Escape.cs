// 使用现有公开 ABI 单独验证站点数组逃逸，不把托管反例当成源程序结果。
using System;
using System.Collections.Generic;
using RyuPy.Runtime;

static class Escape
{
    static bool Probe(bool captured, bool method)
    {
        var saved = new List<object?[]>();
        var cls = (PyClass)PyOps.MakeClass("Example", [], null);
        var sig = method ? PySignature.Create("run", ["self", "x"], ["pos", "pos"], ["0", "0"])
            : PySignature.Create("run", ["x"], ["pos"], ["0"]);
        object? obj = null;
        PyFunction? fn = null;
        object? Call(long n)
        {
            if (captured)
            {
                object? target = method ? PyObject.GetAttr(obj, "run") : fn;
                return PyPic.CallCapturedMethod1(217, true, target, "run", n);
            }
            return method ? PyPic.CallMethod1(217, obj, "run", n) : PyPic.CallValue1(217, fn, n);
        }
        fn = new PyFunction("run", sig, (_, values, _, _) =>
        {
            saved.Add(values);
            if ((long)values[^1]! == 1) Call(2);
            return values[^1];
        }, new object?[method ? 2 : 1], false);
        cls.SetAttr("run", fn);
        PyOps.FinalizeOrdinaryClass(cls);
        obj = cls.Invoke([], [], []);
        Call(0);
        saved.Clear();
        long result = (long)Call(1)!;
        Call(3);
        bool escaped = ReferenceEquals(saved[0], saved[1]) && ReferenceEquals(saved[0], saved[2]);
        long first = (long)saved[0][^1]!;
        Console.WriteLine($"method={method} captured={captured} reused={escaped} returned={result} retained={first}");
        return captured ? !escaped && result == 1 && first == 1 : escaped && result == 2 && first == 3;
    }

    public static void Main()
    {
        foreach (bool captured in new[] { false, true })
            foreach (bool method in new[] { false, true })
                if (!Probe(captured, method)) throw new Exception("unexpected argument identity");
    }
}
