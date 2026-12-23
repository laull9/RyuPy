// 仅选中的普通类终结消费新ABI；其它对象继续走原布局/原PIC。
namespace RyuPy.Runtime;
public static partial class PyOps
{
    /// <summary>在实际普通类完成且公开前冻结唯一实例字典布局，不替换类对象。</summary>
    public static void FinalizeReflectedOrdinaryClass(object value)
    {
        if (value is not PyClass cls)
            throw new PyNotImplementedError("reflected instance dictionary requires a real class");
        cls.RequestReflectedInstanceDictionary();
        FinalizeOrdinaryClass(cls);
    }

    private static object? BuiltinVars(object?[] args, string[] names)
    {
        if (names.Length != 0) throw new PyTypeError("vars() takes no keyword arguments");
        if (args.Length == 0) throw new PyNotImplementedError("vars() without an argument requires the actual caller locals");
        if (args.Length != 1) throw new PyTypeError($"vars expected at most 1 argument, got {args.Length}");
        // 旧类字典接口返回快照而不是mappingproxy；不能在vars下冒充权威视图。
        if (args[0] is PyClass)
            throw new PyNotImplementedError("vars(type) requires a real class namespace view");
        try { return PyObject.GetAttr(args[0], "__dict__"); }
        catch (PyAttributeError) { throw new PyTypeError("vars() argument must have __dict__ attribute"); }
    }
}
