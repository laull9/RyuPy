// 仅复制到独立观测树。单线程浅层帧，不读取对象、locals、文件名或实参。
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;

namespace RyuPy.Runtime;

internal static class ShallowPhases
{
    internal static readonly bool Enabled = Environment.GetEnvironmentVariable("RYUPY_SHALLOW_PHASES") == "1";

    private struct Sample
    {
        public long Clock, Allocated, Pause;
        public int Gen0, Gen1, Gen2;

        internal static Sample Read() => new()
        {
            Clock = Stopwatch.GetTimestamp(),
            Allocated = GC.GetAllocatedBytesForCurrentThread(),
            Gen0 = GC.CollectionCount(0), Gen1 = GC.CollectionCount(1), Gen2 = GC.CollectionCount(2),
            Pause = ReadPause()
        };

        internal readonly string Fields() => FormattableString.Invariant(
            $"{Clock}\t{Allocated}\t{Gen0}\t{Gen1}\t{Gen2}\t{Pause}");
    }

    // 若后端不公开全局 GC 暂停计时，不把不可用编码成零。
    private static bool _noPause;
    private static long ReadPause()
    {
        if (_noPause) return -1;
        try { return GC.GetTotalPauseDuration().Ticks; }
        catch (NotSupportedException) { _noPause = true; return -1; }
    }

    private struct Frame
    {
        internal string? Name;
        internal Sample Start, End;
    }

    private static Frame[]? _frames;
    private static int _used, _owner;
    private static bool _open;

    internal static void Enter(int depth, string function)
    {
        if (depth == 1)
        {
            if (_frames is not null) throw new InvalidOperationException("second root");
            _owner = Environment.CurrentManagedThreadId;
            _frames = new Frame[64];
            _ = Sample.Read();
        }
        if (_owner != Environment.CurrentManagedThreadId || _open || _frames is null)
            throw new InvalidOperationException("unexpected shallow entry");
        _open = depth == 2;
        ref Frame frame = ref _frames[_used++];
        frame.Name = function;
        frame.Start = Sample.Read();
    }

    internal static void Leave(int depth, int top)
    {
        Sample end = Sample.Read();
        if (_owner != Environment.CurrentManagedThreadId || depth != top || _open != (depth == 2))
            throw new InvalidOperationException("unexpected unwind");
        _open = false;
        Frame[] frames = _frames!;
        frames[depth == 1 ? 0 : _used - 1].End = end;
        if (depth != 1) return;

        // 仅在模块帧计时结束后输出，不占用 Python 的标准输出或错误流。
        string root = Environment.GetEnvironmentVariable("HOME") ?? throw new InvalidOperationException();
        using var file = new FileStream(Path.Combine(root, "phases.tsv"), FileMode.CreateNew, FileAccess.Write);
        using var writer = new StreamWriter(file);
        writer.WriteLine(Stopwatch.Frequency.ToString(CultureInfo.InvariantCulture));
        for (int i = 0; i < _used; i++)
            writer.WriteLine($"{frames[i].Name}\t{frames[i].Start.Fields()}\t{frames[i].End.Fields()}");
    }
}
