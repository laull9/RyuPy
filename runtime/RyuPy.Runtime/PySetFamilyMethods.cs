// 精确 set 的查询、流式更新及集合方法；保存方法与直接/PIC调用共享绑定和语义。
namespace RyuPy.Runtime;

public static partial class PyOps
{
    internal static bool HasSetFamilyMethod(string name) => name is
        "__contains__" or "isdisjoint" or "issubset" or "issuperset" or "copy" or "update"
        or "union" or "intersection" or "difference" or "symmetric_difference"
        or "intersection_update" or "difference_update" or "symmetric_difference_update";

    internal static object? CallSetFamilyMethod(PySet self, string name, object?[] args, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError($"set.{name}() takes no keyword arguments");
        bool single = name is "__contains__" or "isdisjoint" or "issubset" or "issuperset"
            or "symmetric_difference" or "symmetric_difference_update";
        if (single && args.Length != 1)
            throw new PyTypeError($"set.{name}() takes exactly one argument ({args.Length} given)");
        if (name == "__contains__")
        {
            // set.__contains__ 接受可变 set 探针。只在可证明不重放用户哈希时转成冻结键。
            object? key = args[0];
            if (key is PySet probe)
            {
                CheckSetCachedSource(probe);
                key = new PyFrozenSet(probe.Items);
            }
            return SetFamilyContains(self, key);
        }
        if (name == "copy" && args.Length != 0)
            throw new PyTypeError($"set.copy() takes no arguments ({args.Length} given)");
        if (name is "isdisjoint" or "issuperset")
        {
            object? other = args[0];
            if (ReferenceEquals(self, other)) return name == "issuperset" || self.Count == 0;
            CheckSetCachedSource(other);
            IPyIterator iterator = PyIter.Create(other);
            while (iterator.MoveNext())
            {
                bool found = SetFamilyContains(self, iterator.Current());
                if (name == "isdisjoint" ? found : !found) return false;
            }
            return true;
        }
        if (name == "issubset")
        {
            if (ReferenceEquals(self, args[0])) return true;
            // 非集合参数通过交集消费，找到self全部元素便停止，不能先物化整个源。
            return SetIntersection(self, args).Count == self.Count;
        }
        if (name == "update")
        {
            foreach (object? source in args) if (!ReferenceEquals(self, source)) SetExtend(self, source);
            return PyNone.Instance;
        }
        if (name == "difference_update")
        {
            foreach (object? source in args) DifferenceUpdate(self, source);
            return PyNone.Instance;
        }
        if (name == "intersection_update")
        {
            PySet result = SetIntersection(self, args);
            self.Items.Clear();
            self.Items.UnionWith(result.Items);
            return PyNone.Instance;
        }
        if (name is "symmetric_difference" or "symmetric_difference_update")
        {
            PySet result = name == "symmetric_difference" ? MaterializeSet(self) : self;
            if (ReferenceEquals(result, args[0])) result.Clear();
            else
            {
                PySet other = MaterializeSet(args[0]);
                CheckSetCachedSource(other);
                foreach (object item in other.Items)
                    if (!result.Items.Remove(item)) result.Add(item);
            }
            return name == "symmetric_difference" ? result : PyNone.Instance;
        }
        if (name == "intersection") return SetIntersection(self, args);
        PySet copy = MaterializeSet(self);
        foreach (object? source in args)
        {
            if (name == "difference") DifferenceUpdate(copy, source);
            else SetExtend(copy, source);
        }
        return copy;
    }

    // CLR空HashSet不会探测hash，但Python空集合查询仍需调用hash并拒绝不可hash值。
    private static bool SetFamilyContains(PySet target, object? value)
    {
        if (target.Count != 0) return target.Contains(value);
        _ = PyHash.Of(value);
        return false;
    }

    private static PySet MaterializeSet(object? source)
    {
        var result = new PySet();
        SetExtend(result, source);
        return result;
    }

    private static void DifferenceUpdate(PySet target, object? source)
    {
        if (ReferenceEquals(target, source)) { target.Clear(); return; }
        CheckSetCachedSource(source);
        IPyIterator iterator = PyIter.Create(source);
        while (iterator.MoveNext())
        {
            object? value = iterator.Current();
            if (target.Count == 0) _ = PyHash.Of(value);
            else target.Discard(value);
        }
    }

    private static PySet SetIntersection(PySet self, object?[] sources)
    {
        if (sources.Length == 0) return MaterializeSet(self);
        PySet current = self;
        foreach (object? source in sources)
        {
            if (ReferenceEquals(current, source)) { current = MaterializeSet(current); continue; }
            CheckSetCachedSource(source);
            var next = new PySet();
            // 精确set源按CP选择较小一方迭代；相等大小保留other顺序及元素身份。
            // 一般iterable不能交换，因为消费顺序与短路是可观察行为。
            if (source is PySet or PyFrozenSet)
            {
                CheckSetCachedSource(current);
                var otherItems = source is PySet set ? set.Items : ((PyFrozenSet)source).Items;
                bool iterateSelf = current.Count < otherItems.Count;
                var selected = iterateSelf ? current.Items : otherItems;
                var lookup = iterateSelf ? otherItems : current.Items;
                foreach (object value in selected)
                    if (lookup.Contains(value)) next.Add(value);
                current = next;
                continue;
            }
            IPyIterator iterator = PyIter.Create(source);
            while (iterator.MoveNext())
            {
                object? value = iterator.Current();
                if (value is PyInstance or PyTuple or PyFrozenSet or PyBaseException
                    && ContainsUserHash(value, new System.Collections.Generic.HashSet<object>(System.Collections.Generic.ReferenceEqualityComparer.Instance)))
                    throw new PyNotImplementedError("set intersection cached-hash operations of user objects are not supported yet");
                if (SetFamilyContains(current, value))
                {
                    next.Add(value);
                    if (next.Count == current.Count) break;
                }
            }
            current = next;
        }
        return current;
    }

    // HashSet不暴露缓存hash；精确set源含用户hash时不偷偷重复回调。
    private static void CheckSetCachedSource(object? source)
    {
        System.Collections.Generic.IEnumerable<object>? items = source switch
        {
            PySet set => set.Items, PyFrozenSet frozen => frozen.Items, _ => null,
        };
        if (items is null) return;
        var visited = new System.Collections.Generic.HashSet<object>(System.Collections.Generic.ReferenceEqualityComparer.Instance);
        foreach (object value in items)
            if (ContainsUserHash(value, visited))
                throw new PyNotImplementedError("set cached-hash operations of user objects are not supported yet");
    }
}
