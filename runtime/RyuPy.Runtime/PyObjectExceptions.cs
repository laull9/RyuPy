// 原生类型及异常的属性读取；独立于普通实例描述符，保留异常对象身份。
namespace RyuPy.Runtime;

public static partial class PyObject
{
    // 仅当首次读取整数根的祖先元数据时创建元组，保留每个根自身的引用身份。
    private static class IntegerRoots
    {
        internal static readonly PyTuple IntBases = new([PyBaseObject.Type]);
        internal static readonly PyTuple BoolBases = new([PyType.Get("int")]);
        internal static readonly PyTuple IntMro = new([PyType.Get("int"), PyBaseObject.Type]);
        internal static readonly PyTuple BoolMro = new([PyType.Get("bool"), PyType.Get("int"), PyBaseObject.Type]);
    }

    private static object? GetTypeAttr(PyType type, string name) =>
        ReferenceEquals(type, PyBaseObject.Type) ? PyBaseObject.TypeAttribute(name)
        : ReferenceEquals(type, PyType.Get("dict")) && PyDictDescriptors.IsAttribute(name) ? PyDictDescriptors.Unbound(name)
        : ReferenceEquals(type, PyType.Get("list")) && PyListDescriptors.IsAttribute(name) ? PyListDescriptors.Unbound(name)
        : ReferenceEquals(type, PyModuleIdentity.Root) ? PyModuleConstructor.TypeAttribute(name)
        : ReferenceEquals(type, PySlice.Type) ? PySliceMembers.TypeAttribute(name)
        : PyOps.IsFrozenDisjointRoot(type, name) ? PyOps.FrozenDisjointDescriptor.Instance
        : PyBinaryTranslateDescriptors.Has(type, name) ? PyBinaryTranslateDescriptors.Unbound(type)
        : PyBinaryClassificationDescriptors.Has(type, name) ? PyBinaryClassificationDescriptors.Unbound(type, name)
        : ReferenceEquals(type, PyType.Get("str")) && PyStringDescriptors.IsMethod(name)
            ? PyStringDescriptors.Unbound(name) : name switch
        {
#if NATIVE_INT_SUBCLASS
            "__new__" or "__int__" or "__index__" or "__hash__" when ReferenceEquals(type, PyType.Get("int"))
                => PyIntSubclass.Unbound(name),
#endif
            "from_bytes" when PyOps.IsByteIntegerRoot(type) => PyOps.BindIntFromBytes(type),
            "add_note" when PyExceptionNotes.IsRoot(type) => PyExceptionNotes.Unbound,
            "__init__" when PyExceptionInitializer.IsRoot(type) => PyExceptionInitializer.Unbound(type),
            "__init__" when ReferenceEquals(type, PyType.Get("ValueError")) => ValueErrorInitializer.Instance,
            "__class__" => PyType.Get("type"), // PyType载体的真实元类固定点，不扩展实例反射。
            "__name__" or "__qualname__" when type.Name == "zlib.error" => "error",
            "__name__" or "__qualname__" when type.Name.StartsWith("sqlite3.", System.StringComparison.Ordinal) => type.Name[8..],
            "__module__" when type.Name.StartsWith("sqlite3.", System.StringComparison.Ordinal) => "sqlite3",
            "__name__" or "__qualname__" => type.Name,
            "__module__" when type.Name == "zlib.error" => "zlib",
            "__module__" when type.Name == "BadGzipFile" => "gzip",
            "__module__" when type.Name == "JSONDecodeError" => "json.decoder",
            "__module__" when type.Name == "error" => "re",
            "__module__" when type.Name == "BadZipFile" => "zipfile",
            "__module__" when type.Name is "URLError" or "HTTPError" => "urllib.error",
            "__module__" when type.Name is "SSLError" or "SSLCertVerificationError" => "ssl",
            "__module__" when type.Name is "HTTPException" or "InvalidURL" or "IncompleteRead" => "http.client",

            "__module__" when type.Name == "Error" => "binascii",
            "__module__" when type.Name == "ParseError" => "xml.etree.ElementTree",
            "__module__" when type.Name == "SyntaxError" => "builtins",
            "__module__" when type.Name == "GetoptError" => "getopt",
            "msg" or "opt" when type.Name == "GetoptError" => "",
            "__module__" when PyOptParseExceptions.IsType(type.Name) => "optparse",
            "__module__" when PyTyping.IsMetadataType(type.Name) => "typing",
            "__module__" when type.Name == "complex" => "builtins",
            "__module__" when type.Name is "ellipsis" or "NoneType" or "int" or "bool" => "builtins",
            "__base__" when type.Name == "int" => PyBaseObject.Type,
            "__base__" when type.Name == "bool" => PyType.Get("int"),
            "__bases__" when type.Name == "int" => IntegerRoots.IntBases,
            "__bases__" when type.Name == "bool" => IntegerRoots.BoolBases,
            "__mro__" when type.Name == "int" => IntegerRoots.IntMro,
            "__mro__" when type.Name == "bool" => IntegerRoots.BoolMro,
            _ => throw new PyAttributeError($"type object '{type.Name}' has no attribute '{name}'"),
        };

    private static object? GetExceptionAttr(PyBaseException exception, string name)
    {
        if (name == "__traceback__")
        {
            if (exception.PythonClass is { } tracebackOwner && tracebackOwner.TryLookup(name, out _, out _))
                throw new PyNotImplementedError("native exception traceback overrides are not supported");
            return PyErrors.ExceptionTraceback(exception);
        }
        if (PyExceptionNotes.IsName(name)) return PyExceptionNotes.Read(exception, name);
        if (name == "__suppress_context__") return exception.SuppressContextFlag;
        if (name == "name" && exception is PyImportError importError) return ReadImportErrorName(importError);
        // 用户异常类上定义的方法 / 属性优先（`e.describe()` 之类）。
        if (exception.PythonClass is not null
            && exception.PythonClass.TryLookup(name, out PyClass owner, out object? raw))
        {
            return Bind(raw, owner, exception);
        }
        if (exception.PythonClass is not null
            && exception.UserAttributes.TryGetValue(name, out object? value))
        {
            return value;
        }
        if (name == "__init__" && PyExceptionInitializer.TryBoundInitializer(exception, out var initializer)) return initializer;
        if (name == "args" && exception is not PyValueError
            && PyExceptionInitializer.TryArgumentTuple(exception, out var arguments)) return arguments;
        return name switch
        {
            "name" when exception is PyNameError && exception.UserAttributes.TryGetValue("name", out var missing) => missing,
            "name" or "path" when exception is PyImportError =>
                exception.UserAttributes.TryGetValue(name, out object? importValue) ? importValue : PyNone.Instance,
            "msg" when exception is PyRegexError regex => regex.MessageText,
            "pattern" when exception is PyRegexError regex => regex.Pattern,
            "pos" when exception is PyRegexError regex => regex.Position,
            "lineno" when exception is PyRegexError regex => regex.LineNumber,
            "colno" when exception is PyRegexError regex => regex.ColumnNumber,
            "msg" when exception is PyJSONDecodeError json => json.Msg,
            "doc" when exception is PyJSONDecodeError json => json.Doc,
            "pos" when exception is PyJSONDecodeError json => json.Pos,
            "lineno" when exception is PyJSONDecodeError json => json.LineNo,
            "colno" when exception is PyJSONDecodeError json => json.ColNo,
            "args" when exception is PyValueError valueError => valueError.ArgumentTuple,
            "args" => new PyTuple(exception.Args),
            "value" when exception is PyStopIteration stop => stop.Value ?? PyNone.Instance,
            "code" when exception is PySystemExit exit => exit.Code ?? PyNone.Instance,
            "__cause__" => (object?)exception.Cause ?? PyNone.Instance,
            "__context__" => (object?)exception.Context ?? PyNone.Instance,
            "__class__" => (object?)exception.PythonClass ?? PyType.Get(exception.PyTypeName),
#if RYUPY_NATIVE_CODEC_FILE
            _ when exception is PyCodecFile.BadInput or PyCodecFile.BadOutput => PyCodecFile.Field(exception, name),
#endif
            _ when exception is PySyntaxError syntax => syntax.Field(name),
            _ when exception is PyTextEncoder.Failure encoding => encoding.Field(name),
            _ when exception is PyCodecDecoder.Failure decoding => decoding.Field(name),
            _ when exception is PyGetoptError getopt => getopt.Field(name),
            _ when exception is PyOptParseError error => error.Field(name),
            _ when exception is PyURLError error => error.Attribute(name),
            "partial" when exception is PyIncompleteRead error => error.Partial,
            "expected" when exception is PyIncompleteRead error => (object?)error.Expected ?? PyNone.Instance,
            _ => throw new PyAttributeError(
                $"'{exception.PyTypeName}' object has no attribute '{name}'"
            ),
        };
    }

}
