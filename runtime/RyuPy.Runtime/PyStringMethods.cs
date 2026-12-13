// 根字符串方法复用原文本算法；参数只读取真实文本，不经过__str__。
namespace RyuPy.Runtime;

internal static class PyStringMethods
{
    internal static bool Has(string name) => PyTextPredicates.Has(name) || (name == "title" && PyProvider.Current is not null) || name is "encode" or "upper" or "lower" or "strip" or "lstrip"
        or "rstrip" or "split" or "splitlines" or "join" or "replace" or "find" or "rfind"
        or "index" or "rindex" or "count" or "startswith" or "endswith" or "format"
        or "partition" or "rpartition" or "expandtabs" or "translate";
    internal static object? Invoke(object receiver, string name, object?[] args, string[] names, object?[] values, bool bound)
    {
        if (name == "encode") return PyOps.EncodeText(receiver, args, names, values);
        if (name == "translate") return PyTextTranslate.Invoke(receiver, args, names);
        if (name == "split") return PyTextSplit.Invoke(receiver, args, names, values);
        if (PyTextPredicates.Has(name)) return PyTextPredicates.Invoke(PyStringLayout.RequireRaw(receiver), args, names, name);
        if (name == "expandtabs") return PyTextExpandTabs.Invoke(receiver, args, names, values);
        // format的终端writer可返回原模板子类，必须在仅提取raw文本之前保住receiver。
        if (name == "format") return PyStringTemplate.Format(receiver, args, names, values);
        // partition未命中保source身份，命中保separator身份，不能提前剥离真实子类。
        if (name is "partition" or "rpartition") return PyTextPartition.Invoke(receiver, name, args, names);
        string text = PyStringLayout.RequireRaw(receiver);
        return PyOps.StringRootMethod(text, name, args, names, values, bound);
    }
}

public static partial class PyOps
{
    internal static object? StringRootMethod(string text, string name, object?[] args, string[] names, object?[] values, bool bound)
    {
        if (name == "title") return PyTextProviderMethods.Title(text, args, names, values);
        if (PyTextSearch.Has(name)) return PyTextSearch.Invoke(text, name, args, names);
        if (name is "startswith" or "endswith")
            return PyTextAffix.Match(text, name, args, names, qualified: !bound);
        // 仅准备本入口绑定错误，正文中的用户真假/迭代回调不被广catch。
        try
        {
            ValidatePreparedArity(text, name, args.Length);
            RejectPreparedKeywords(text, name, names);
        }
        catch (PyBaseException error) { throw (PyBaseException)PyErrors.PrepareRaise(error); }
        return StringMethod(text, name, args);
    }
    internal static object RepeatRootString(string text, object count)
    {
        int times = RepeatCount(text, count);
        return times == 0 || text.Length == 0 ? string.Empty
            : PyUnicodePoints.Repeat(text, times);
    }
}
