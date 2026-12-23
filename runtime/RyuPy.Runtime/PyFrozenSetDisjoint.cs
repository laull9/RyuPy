// 精确 frozenset.isdisjoint：只读查询独立绑定，不向冻结集暴露可变 set 方法。
namespace RyuPy.Runtime;

public static partial class PyOps
{
    internal static bool IsFrozenDisjointRoot(PyType type, string name) =>
        name == "isdisjoint" && ReferenceEquals(type, PyType.Get("frozenset"));

    internal sealed class FrozenDisjointDescriptor : PyNativeObject, IPyNativeCallable
    {
        internal static readonly FrozenDisjointDescriptor Instance = new();
        public override string TypeName => "method_descriptor";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" => "isdisjoint",
            "__qualname__" => "frozenset.isdisjoint",
            "__objclass__" => PyType.Get("frozenset"),
            "__class__" => PyType.Get(TypeName),
            _ => throw Missing(name),
        };
        public override string PythonRepr() => "<method 'isdisjoint' of 'frozenset' objects>";

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            // 先检查位置 self，再按已绑定方法检查关键字和位置参数个数。
            if (args.Length == 0)
                throw new PyTypeError("unbound method frozenset.isdisjoint() needs an argument");
            if (args[0] is not PyFrozenSet self)
                throw new PyTypeError($"descriptor 'isdisjoint' for 'frozenset' objects doesn't apply to a '{PyRepr.TypeName(args[0])}' object");
            return FrozenDisjoint(self, args, names, 1);
        }
    }

    internal static bool FrozenDisjoint(PyFrozenSet self, object?[] args, string[] names, int offset = 0)
    {
        if (names.Length != 0) throw new PyTypeError("frozenset.isdisjoint() takes no keyword arguments");
        if (args.Length - offset != 1)
            throw new PyTypeError($"frozenset.isdisjoint() takes exactly one argument ({args.Length - offset} given)");
        object? other = args[offset];
        if (ReferenceEquals(self, other)) return self.Count == 0;
        if (other is PySet or PyFrozenSet)
        {
            // 精确集合遍历较小一方；不能重放本应使用缓存的用户哈希。
            var items = other is PySet set ? set.Items : ((PyFrozenSet)other).Items;
            bool iterateSelf = self.Count < items.Count;
            CheckSetCachedSource(iterateSelf ? self : other);
            var lookup = iterateSelf ? items : self.Items;
            foreach (object value in iterateSelf ? self.Items : items)
                if (lookup.Contains(value)) return false;
            return true;
        }
        // 一般迭代器只读取至首个命中；即使 self 为空，仍需消费、哈希和传播异常。
        IPyIterator iterator = PyIter.Create(other);
        while (iterator.MoveNext())
        {
            object? value = iterator.Current();
            if (self.Count == 0) _ = PyHash.Of(value);
            else if (self.Contains(value)) return false;
        }
        return true;
    }
}
