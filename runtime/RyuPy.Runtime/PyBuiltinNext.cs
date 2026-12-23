// 公开 next 的既有运行时迭代器分派；独立于编译代码调用。
namespace RyuPy.Runtime;
public static partial class PyOps
{
    private static object? BuiltinNext(object?[] args, string[] names)
    {
        RejectUnknownKeywords("next", names);
        if (args.Length is < 1 or > 2)
        {
            throw new PyTypeError($"next expected 1 or 2 arguments, got {args.Length}");
        }
#if NATIVE_ASYNC_GENERATORS
        if (args[0] is PyAsyncGenerator.Operation operation)
            return operation.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
#endif
        if (args[0] is PyCoroutineIterator coroutine)
            return coroutine.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyGenerator generator)
            return generator.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyFilter filter)
            return filter.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PySliceIterator slice)
            return slice.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyEnumerateIter enumerate)
            return enumerate.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyZipIter zip)
            return zip.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyCallableIterator callable)
            return callable.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyMap map)
            return map.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyStarMap starMap)
            return starMap.Next(args.Length == 2 ? args[1] : null, args.Length == 2);
        if (args[0] is PyInstance instance)
        {
            try
            {
                if (PyObject.TryMethod(instance, "__next__", [], out object? next))
                {
                    return next;
                }
            }
            catch (PyStopIteration)
            {
                if (args.Length == 2)
                {
                    return args[1];
                }
                throw;
            }
            if (args.Length == 2)
            {
                return args[1];
            }
            throw new PyTypeError(
                $"'{instance.Class.Name}' object is not an iterator"
            );
        }
        IPyIterator iterator = args[0] is IPyIterator it
            ? it
            : throw new PyTypeError(
                $"'{PyRepr.TypeName(args[0])}' object is not an iterator"
            );
        if (iterator.MoveNext())
        {
            return iterator.Current();
        }
        if (args.Length == 2)
        {
            return args[1];
        }
        throw new PyStopIteration(null);
    }
}
