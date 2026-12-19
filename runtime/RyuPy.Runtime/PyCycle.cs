// cycle 在首次遍历中保存对象引用；源耗尽后只轮询已保存的元素。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

internal sealed class PyCycle : PyToolIterator
{
    private static readonly Lazy<PyNativeType> NativeType = new(() => new PyNativeType(
        "cycle", "itertools", Create, value => value is PyCycle));
    private IPyIterator? _source;
    private readonly List<object?> _saved = [];
    private int _cursor;
    private object? _current;

    private PyCycle(IPyIterator source) => _source = source;
    internal static PyNativeType Type => NativeType.Value;
    public override string TypeName => "itertools.cycle";

    private static object Create(object?[] args, string[] names, object?[] values)
    {
        if (names.Length != 0) throw new PyTypeError("cycle() takes no keyword arguments");
        if (args.Length != 1) throw new PyTypeError($"cycle expected 1 argument, got {args.Length}");
        // 与 iter 一样，构造时获取游标，但不触碰第一项。
        return new PyCycle(PyIter.Create(args[0]));
    }

    public override bool MoveNext()
    {
        if (_source is { } source)
        {
            long depth = PyTraceback.CaptureDepth();
            object? handler = PyErrors.EnterHandler(null);
            try
            {
                object? value = ReadItem(source);
                _saved.Add(value);
                _current = value;
                return true;
            }
            catch (PyStopIteration error)
            {
                // 只有耗尽触发状态切换；源的终值不是 cycle 的返回值。
                PyErrors.PrepareRaise(error);
                _source = null;
            }
            finally
            {
                PyTraceback.PopTo(depth + 1);
                PyErrors.LeaveHandler(handler);
            }
        }

        if (_saved.Count == 0) return false;
        _current = _saved[_cursor++];
        if (_cursor == _saved.Count) _cursor = 0;
        return true;
    }

    public override object? Current() => _current;
    public override object? GetAttr(string name) => name == "__class__" ? Type : base.GetAttr(name);
}
