// 内建 ValueError 的非绑定根初始化器。只更新原对象的位置参数，不再派发子类 __init__。
namespace RyuPy.Runtime;

internal sealed class ValueErrorInitializer : PyNativeObject, IPyNativeCallable
{
    internal static readonly ValueErrorInitializer Instance = new();
    private ValueErrorInitializer() { }
    public override string TypeName => "wrapper_descriptor";
    public override string PythonRepr() => "<slot wrapper '__init__' of 'ValueError' objects>";
    public override object? GetAttr(string name) => name switch
    {
        "__name__" => "__init__",
        "__qualname__" => "ValueError.__init__",
        "__objclass__" => PyType.Get("ValueError"),
        "__class__" => PyType.Get(TypeName),
        _ => throw Missing(name),
    };

    private static T Own<T>(T error) where T : PyBaseException => (T)PyErrors.PrepareRaise(error);

    public object Invoke(object?[] args, string[] names, object?[] values)
    {
        // 先检查实际接收者，再检查关键字；位置参数在所有检查通过之前不可发布。
        if (args.Length == 0)
            throw Own(new PyTypeError("descriptor '__init__' of 'ValueError' object needs an argument"));
        if (args[0] is PyBaseException { ForeignObject: not null } or PyUnsupportedOperation)
            throw Own(new PyNotImplementedError("ValueError.__init__ requires a native ValueError layout"));
        if (args[0] is not PyValueError error)
            throw Own(new PyTypeError($"descriptor '__init__' requires a 'ValueError' object but received a '{PyRepr.TypeName(args[0])}'"));
        if (names.Length != 0)
            throw Own(new PyTypeError($"{error.PyTypeName}() takes no keyword arguments"));
        error.InitializePositionalArguments(args[1..]);
        return PyNone.Instance;
    }
}
