// 仅隔离对照第二次运行开启。观察模块及真实字典的对象身份，不持有用户对象，不执行值协议。
using System;
using System.Runtime.CompilerServices;
namespace RyuPy.Runtime;

public static partial class PyModuleInstances
{
    private static class RetryLabels
    {
        private sealed class Stamp(int number) { internal readonly int Number = number; }
        private static readonly ConditionalWeakTable<object, Stamp> Labels = new();
        private static int next;
        internal static int Of(object? value) => value is null ? 0 :
            Labels.GetValue(value, static _ => new Stamp(++next)).Number;
    }

    internal static void ObserveRetry(PyModule module, string phase)
    {
        var selector = Environment.GetEnvironmentVariable("RYUPY_TEST_RETRY_KEYS");
        if (string.IsNullOrEmpty(selector) || !States.TryGetValue(module, out var state)
            || state.NativeGlobals is not { } dict) return;
        foreach (object? item in dict.Keys)
            if (item is not string) return;
        var cached = PyModules.TryCached(module.Name, out var live) && ReferenceEquals(module, live);
        var line = $"WR {phase} {module.Name} {RetryLabels.Of(module)} {RetryLabels.Of(dict)} {(cached ? 1 : 0)}";
        foreach (string key in selector.Split(','))
            line += " " + (dict.TryGet(key, out var v) ? RetryLabels.Of(v) : 0);
        Console.Error.WriteLine(line);
    }
}
