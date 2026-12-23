// 原生标准库冷注册；re的实际compile见证仅交给textwrap首次导入，不改普通调用热路。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>原生标准库的显式注册表：只公开已实现API，缺失属性正常抛AttributeError。</summary>
public static partial class PyNativeModules
{
    private static bool _registered;
    private static bool baseComplete;

    /// <summary>系统入口初始化时登记；不运行任何第三方或用户代码。</summary>
    public static void Register()
    {
        if (_registered)
        {
            // 保原先登记中的重入短路；只有已完成的基础启动才能补齐可选模块。
            if (baseComplete) PyNativeInspectRegistration.Ensure();
            return;
        }
        _registered = true;
        RegisterPrefix();
        PyNativeInspectRegistration.Ensure();
        RegisterSuffix();
        baseComplete = true;
    }

    // 编译产品只调用基础冷注册；所有原模块顺序保留，inspect由独立完整路径补齐。
    internal static void RegisterBase()
    {
        if (_registered) return;
        _registered = true;
        RegisterPrefix();
        RegisterSuffix();
        baseComplete = true;
    }

    private static void RegisterPrefix()
    {
#if NATIVE_UUID_VALUES
        if (Environment.GetEnvironmentVariable("RYUPY_TEST_UUID_VALUES") == "1")
            PyUuid.Register();
#endif
        // 直接复用同一受限内建字典；其它静态内建尚未支持动态重绑，不能假装写入生效。
        PyModules.RegisterNativeLazy("builtins", "", "", static () => { },
            static key => PyModuleBuiltins.Default.TryGet(key, out var value) ? value
                : PyModuleBuiltins.IsUnsupported(key)
                    ? throw new PyNotImplementedError($"builtin '{key}' is not implemented")
                    : throw new PyAttributeError($"module 'builtins' has no attribute '{key}'"),
            static (_, _, _) => throw new PyNotImplementedError("rebinding the builtins module is not supported"));
        PyModules.RegisterBootstrapDictionary("io", new Dictionary<string, object?>
        {
            ["StringIO"] = new PyNativeType("StringIO", "_io", PyIO.CreateStringIO,
                value => value is PyIOTextMemory, "TextIOBase", "IOBase"),
            ["BytesIO"] = new PyNativeType("BytesIO", "_io", PyIO.CreateBytesIO,
                value => value is PyIOBinary binary && binary.TypeName == "BytesIO", "BufferedIOBase", "IOBase"),
            ["IOBase"] = new PyNativeType("IOBase", "io", null, value => value is PyIOStream or PyStandardStream),
            ["TextIOBase"] = new PyNativeType("TextIOBase", "io", null,
                value => value is PyIOTextMemory || PyTextStreamIdentity.Accepts(value), "IOBase"),
            ["BufferedIOBase"] = new PyNativeType("BufferedIOBase", "io", null,
                value => value is PyIOBinary binary && binary.TypeName != "FileIO", "IOBase"),
            ["TextIOWrapper"] = PyTextStreamIdentity.Type,
            ["open"] = Forward("open", PyIO.Open),
            ["UnsupportedOperation"] = PyType.Get("UnsupportedOperation"),
        }, (key, _) =>
        {
            if (key == "UnsupportedOperation") throw new PyNotImplementedError("rebinding io.UnsupportedOperation is not supported");
        });
        PyErrno.Register();
        PyStat.Register();
        PyModules.RegisterBootstrapDictionary("codecs", PyCodecs.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("zlib", PyCompression.ZlibAttributes());
        PyModules.RegisterBootstrapDictionary("gzip", PyCompression.GzipAttributes());

        PyModules.RegisterBootstrapDictionary("binascii", PyBinascii.CreateAttributes(), (key, _) =>
        {
            if (key == "Error") throw new PyNotImplementedError("rebinding binascii.Error is not supported");
        });
        PyModules.RegisterBootstrapDictionary("base64", PyBase64.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("hashlib", PyHashlib.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("hmac", PyHmac.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("unicodedata", PyUnicodeData.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("html", PyHtml.CreateAttributes());
        // 原生 XML 包只提供已验收的真实 Element 核心，不伪造源码 metadata。
        PyModules.RegisterBootstrapDictionary("xml", new Dictionary<string, object?>());
        PyModules.RegisterBootstrapDictionary("xml.etree", new Dictionary<string, object?>());
        var elementTree = PyXmlElementTree.CreateAttributes();
        PyModules.RegisterBootstrapDictionary("xml.etree.ElementTree", elementTree, PyXmlElementTree.BeforeSet);
        PyXmlTreeBuilder.RegisterFactories(elementTree);
        PyModules.RegisterBootstrapDictionary("math", PyMathModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("decimal", PyDecimal.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("sqlite3", PySqlite.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("bisect", PyBisect.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("time", PyTimeModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("traceback", PyTracebackModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("_thread", PyThreadIdentity.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("threading", new Dictionary<string, object?>
        {
            ["local"] = PyThreadLocal.Type,
        });
        PyModules.RegisterBootstrapDictionary("json", PyJsonModule.CreateAttributes(), (key, _) =>
        {
            if (key == "JSONDecodeError")
                throw new PyNotImplementedError("rebinding json.JSONDecodeError is not supported");
        });
        // 捕获实际登记字典的compile身份；不提前Import，不为见证另建一份re。
        var regex = PyRegex.CreateAttributes();
        var dedentCompile = new PyTextDedentCompile((PyFunction)regex["compile"]!);
        PyModules.RegisterBootstrapDictionary("re", regex, (key, _) =>
        {
            if (key == "error")
                throw new PyNotImplementedError("rebinding re.error is not supported");
        });
        PyTextWrap.Register(dedentCompile);
        PyModules.RegisterDeclaredPackage("collections", PyCollections.CreateAttributes());
        PyModules.RegisterDeclaredChild("collections.abc", PyAbc.CreateAttributes());
        PyModules.Import("collections.abc");
        // 只登记已闭合的真实类型，不提前导入，保留源码同名模块覆盖和普通属性重绑定。
        PyModules.RegisterBootstrapDictionary("weakref", new Dictionary<string, object?>
        {
            ["WeakKeyDictionary"] = PyWeakKeyDictionary.Type,
        });
        PyModules.RegisterBootstrapDictionary("types", new Dictionary<string, object?>
        {
            ["MappingProxyType"] = PyMappingProxy.Type,
            ["TracebackType"] = PyNativeTraceback.Type,
            ["ModuleType"] = PyModuleIdentity.Root,
        });
        PyModules.RegisterBootstrapDictionary("itertools", PyItertools.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("functools", PyFunctools.CreateAttributes());
    }

    // 完整首次登记保持functools→inspect→operator的通知顺序；基础路径不引用inspect。
    private static void RegisterSuffix()
    {
        PyModules.RegisterBootstrapDictionary("operator", PyOperator.CreateAttributes());
        PyContextLib.RegisterWithTyping();
        PyModules.RegisterBootstrapDictionary("__future__", PyFuture.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("logging", PyLogging.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("getopt", PyGetopt.CreateAttributes(), (key, _) =>
        {
            if (key is "GetoptError" or "error")
                throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError("rebinding getopt." + key + " is not supported"));
        });
        PyModules.RegisterBootstrapDictionary("argparse", PyArgparse.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("optparse", PyOptparse.CreateAttributes(), (key, _) =>
        {
            if (Array.IndexOf(PyOptparse.ErrorNames, key) >= 0)
                throw new PyNotImplementedError("rebinding optparse." + key + " is not supported");
        });
        PyModules.RegisterBootstrapDictionary("copy", PyCopy.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("shutil", PyShutil.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("zipfile", PyZipfile.CreateAttributes(), (key, _) =>
        {
            if (key == "BadZipFile") throw new PyNotImplementedError("rebinding zipfile.BadZipFile is not supported");
        });
        PyModules.RegisterBootstrapDictionary("datetime", PyDateTimeModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("random", PyRandomModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("string", PyStringModule.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("enum", PyEnum.CreateAttributes(), (key, _) =>
        {
            if (key is "Enum" or "Flag" or "auto")
                throw new PyNotImplementedError($"rebinding enum.{key} is not supported");
        });
        PyModules.RegisterBootstrapDictionary("atexit", PyAtexit.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("warnings", PyWarnings.CreateAttributes(), PyWarnings.BeforeSet);
        PyModules.RegisterBootstrapDictionary("unittest", PyUnittest.CreateAttributes(), (key, _) =>
        {
            if (key == "TestCase")
                throw new PyNotImplementedError("rebinding unittest.TestCase is not supported");
        });
        PyModules.RegisterBootstrapDictionary("dataclasses", PyDataclasses.CreateAttributes(), (key, _) =>
        {
            if (key == "FrozenInstanceError")
                throw new PyNotImplementedError("rebinding dataclasses.FrozenInstanceError is not supported");
        });
        var os = PyOs.CreateAttributes();
        os["environ"] = new PyEnvironment();
        os["getenv"] = PyNativeFunctions.Create("getenv", ["key", "default"], [null, PyNone.Instance], 1,
            args => PyEnvironment.Get(args[0], args[1]));
        os["putenv"] = PyNativeFunctions.Create("putenv", ["key", "value"], [null, null], 2, args =>
        { PyEnvironment.Set(args[0], args[1]); return PyNone.Instance; });
        os["unsetenv"] = PyNativeFunctions.Create("unsetenv", ["key"], [null], 1, args =>
        { PyEnvironment.Unset(args[0]); return PyNone.Instance; });
        PyModules.RegisterBootstrapDictionary("os", os);
        var paths=PyOsPath.CreateAttributes();
#if RYUPY_NATIVE_ORIGIN
        if(!PyModules.PublishDeclaredAliasIfRequested("os","path",OperatingSystem.IsWindows()?"ntpath":"posixpath",paths))
#endif
        {
            PyModules.RegisterBootstrapDictionary("os.path",paths);
            PyModules.Import("os.path");
        }
        PyModules.RegisterBootstrapDictionary("pathlib", PyPaths.CreateAttributes());
        PyModules.RegisterDeclaredPackage("urllib", new Dictionary<string, object?>());
        PyModules.RegisterDeclaredChild("urllib.parse", PyUrlParse.CreateAttributes());
        PyModules.RegisterDeclaredChild("urllib.request", PyHttp.RequestAttributes());
        PyModules.RegisterDeclaredChild("urllib.error", PyHttp.ErrorAttributes());
        PyModules.RegisterDeclaredPackage("http", new Dictionary<string, object?>());
        PyModules.RegisterDeclaredChild("http.client", PyHttp.ClientAttributes());
        PyModules.RegisterBootstrapDictionary("ssl", PySsl.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("importlib", PyImportlib.CreateAttributes());
        PyImportlibMetadata.Register();
        PyModules.RegisterBootstrapDictionary("importlib.resources", PyImportlibResources.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("importlib.machinery", PyModuleSpec.CreateAttributes());
        PyModules.RegisterBootstrapDictionary("importlib.util", PyImportlibUtil.CreateAttributes());
    }

    private static PyFunction Forward(string name, Func<object?[], string[], object?[], object?> call) =>
        new(name, PySignature.Create(name, [], [], []), (_, args, names, values) => call(args, names, values), [], false);
}
