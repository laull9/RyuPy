// 原生 NullHandler 的普通实例状态与明确无输出协议；不借用 StreamHandler 的流或格式化路径。
namespace RyuPy.Runtime;

internal sealed class PyLoggingNullHandler(long level) : PyNativeObject
{
    internal long Level = level;
    private string? _name;
    private object? _formatter;
    private PyList _filters = new();
    private bool _closed;

    public override string TypeName => "NullHandler";

    // NullHandler.handle/emit 无条件返回 None，不应用 Filterer，也不读取 record。
    // 使用真实 record ABI 接到 Logger 内部，但不访问/转换它的消息。
    internal void Handle(PyLoggingRecord _) { }

    private static PyFunction One(string name, string parameter, System.Func<object?, object?> body) =>
        PyNativeFunctions.Create(name, [parameter], [null], 1, a => body(a[0]));

    private void SetName(object? value)
    {
        if (value is null or PyNone) _name = null;
        else if (value is string text) _name = text;
        else throw new PyNotImplementedError("native NullHandler name currently requires str or None");
    }

    public override object? GetAttr(string name) => name switch
    {
        "__class__" => PyLoggingTypes.NullHandler,
        "level" => Level,
        "name" or "_name" => _name ?? (object)PyNone.Instance,
        "formatter" => _formatter ?? PyNone.Instance,
        "filters" => _filters,
        "lock" => PyNone.Instance,
        "_closed" => _closed,
        "setLevel" => One(name, "level", value => { Level = PyLogging.Level(value); return null; }),
        "get_name" => PyLogging.Zero(name, () => _name ?? (object)PyNone.Instance),
        "set_name" => One(name, "name", value => { SetName(value); return null; }),
        "setFormatter" => One(name, "fmt", value => { _formatter = value; return null; }),
        "createLock" or "acquire" or "release" or "flush" => PyLogging.Zero(name, () => null),
        "close" => PyLogging.Zero(name, () => { _closed = true; return null; }),
        "handle" or "emit" => One(name, "record", _ => null),
        // 允许用户操作真实 filters 列表；NullHandler.handle 从不调用这些项。
        // 通用 Filterer 调度与公开 LogRecord/Formatter 协议暂不支持。
        "filter" or "addFilter" or "removeFilter" or "format" or "handleError" =>
            throw new PyNotImplementedError("native NullHandler does not support the general Handler/Filterer protocol: " + name),
        _ => throw Missing(name),
    };

    public override void SetAttr(string name, object? value)
    {
        switch (name)
        {
            case "level":
                // setLevel 负责等级名解析；仅支持原生 int/bool 的直接等级赋值。
                if (value is not (long or int or bool))
                    throw new PyNotImplementedError("native NullHandler direct level assignment requires int");
                Level = PyLogging.Level(value);
                break;
            case "name": SetName(value); break;
            case "formatter": _formatter = value; break;
            case "filters":
                _filters = value as PyList ?? throw new PyNotImplementedError("native NullHandler filters requires list");
                break;
            case "lock":
                if (value is not (null or PyNone))
                    throw new PyNotImplementedError("native NullHandler custom lock is not supported");
                break;
            default: base.SetAttr(name, value); break;
        }
    }
}
