// 原生标准库冷注册；re的实际compile见证仅交给textwrap首次导入，不改普通调用热路。
using System;
using System.Collections.Generic;

namespace RyuPy.Runtime;

/// <summary>原生标准库的显式注册表：只公开已实现API，缺失属性正常抛AttributeError。</summary>
public static partial class PyNativeModules
{
    private static bool _registered;
    private static bool baseComplete;
    // 仅实验产品启动时写；旧宿主从未使用该状态时保持原路径和登记顺序。
    private static int closedState;
    private static bool closedCore;
    private static bool closedMath;
    internal static void RequireFullRegistration()
    {
        if (closedState != 0) throw new PyRuntimeError("closed native registration cannot mix with full startup");
    }
    internal static void BeginClosedRegistration()
    {
        if (_registered || closedState != 0) throw new PyRuntimeError("closed native registration requires a fresh startup");
        closedState = 1;
    }
    internal static void RegisterClosedCore()
    {
        if (closedState != 1 || closedCore || PyProvider.Current is not null) throw new PyRuntimeError("closed native registration is not open");
        closedState = 3; // 异常即保持不可重试状态，不能转旧完整路径。
        RegisterBuiltins();
        closedCore = true;
        closedState = 1;
    }
    internal static void RegisterClosedMath()
    {
        if (closedState != 1 || !closedCore || closedMath || PyProvider.Current is not null) throw new PyRuntimeError("closed native math registration is not open");
        closedState = 3;
        RegisterMath();
        closedMath = true;
        closedState = 1;
    }
    internal static void SealClosedRegistration()
    {
        if (closedState != 1 || !closedCore || PyProvider.Current is not null) throw new PyRuntimeError("closed native registration is not open");
        closedState = 2;
    }

    /// <summary>系统入口初始化时登记；不运行任何第三方或用户代码。</summary>
    public static void Register()
    {
        RequireFullRegistration();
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
        RequireFullRegistration();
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
        RegisterBuiltins();
        var io = PyNativeIoHierarchy.Attributes();
        io["open"] = Forward("open", PyIO.Open);
        io["UnsupportedOperation"] = PyType.Get("UnsupportedOperation");
        PyModules.RegisterNative("io", io, (key, _) =>
        {
            if (key == "UnsupportedOperation") throw new PyNotImplementedError("rebinding io.UnsupportedOperation is not supported");
        });
        PyErrno.Register();
        PyStat.Register();
        PyModules.RegisterNative("codecs", PyCodecRegistry.Bind(PyCodecs.CreateAttributes()));
        PyModules.RegisterNative("zlib", PyCompression.ZlibAttributes());
        PyModules.RegisterNative("gzip", PyCompression.GzipAttributes());

        PyModules.RegisterNative("binascii", PyBinascii.CreateAttributes(), (key, _) =>
        {
            if (key == "Error") throw new PyNotImplementedError("rebinding binascii.Error is not supported");
        });
        PyModules.RegisterNative("base64", PyBase64.CreateAttributes());
        PyModules.RegisterNative("hashlib", PyHashlib.CreateAttributes());
        PyModules.RegisterNative("hmac", PyHmac.CreateAttributes());
        PyModules.RegisterNative("unicodedata", PyUnicodeData.CreateAttributes());
        PyModules.RegisterNative("html", PyHtml.CreateAttributes());
        // 原生 XML 包只提供已验收的真实 Element 核心，不伪造源码 metadata。
        PyModules.RegisterNative("xml", new Dictionary<string, object?>());
        PyModules.RegisterNative("xml.etree", new Dictionary<string, object?>());
        var elementTree = PyXmlElementTree.CreateAttributes();
        PyModules.RegisterNative("xml.etree.ElementTree", elementTree, PyXmlElementTree.BeforeSet);
        PyXmlTreeBuilder.RegisterFactories(elementTree);
        RegisterMath();
        PyModules.RegisterNative("decimal", PyDecimal.CreateAttributes());
        PyModules.RegisterNative("sqlite3", PySqlite.CreateAttributes());
        PyModules.RegisterNative("bisect", PyBisect.CreateAttributes());
        PyModules.RegisterNative("time", PyTimeModule.CreateAttributes());
        PyModules.RegisterNative("traceback", PyTracebackModule.CreateAttributes());
        PyModules.RegisterNative("_thread", PyThreadIdentity.CreateAttributes());
        PyModules.RegisterNative("threading", new Dictionary<string, object?>
        {
            ["local"] = PyThreadLocal.Type,
        });
        PyModules.RegisterNative("json", PyJsonModule.CreateAttributes(), (key, _) =>
        {
            if (key == "JSONDecodeError")
                throw new PyNotImplementedError("rebinding json.JSONDecodeError is not supported");
        });
        RegisterRegexTextWrap();
        RegisterCollections();
        // 只登记已闭合的真实类型，不提前导入，保留源码同名模块覆盖和普通属性重绑定。
        PyModules.RegisterNative("weakref", new Dictionary<string, object?>
        {
            ["WeakKeyDictionary"] = PyWeakKeyDictionary.Type,
        });
        RegisterTypes();
        PyModules.RegisterNative("itertools", PyItertools.CreateAttributes());
        RegisterFunctools();
    }

    // 完整首次登记保持functools→inspect→operator的通知顺序；基础路径不引用inspect。
    private static void RegisterSuffix()
    {
        PyModules.RegisterNative("operator", PyOperator.CreateAttributes());
        RegisterContextTyping();
        RegisterFuture();
        PyModules.RegisterNative("logging", PyLogging.CreateAttributes());
        PyModules.RegisterNative("getopt", PyGetopt.CreateAttributes(), (key, _) =>
        {
            if (key is "GetoptError" or "error")
                throw (PyBaseException)PyErrors.PrepareRaise(new PyNotImplementedError("rebinding getopt." + key + " is not supported"));
        });
        PyModules.RegisterNative("argparse", PyArgparse.CreateAttributes());
        PyModules.RegisterNative("optparse", PyOptparse.CreateAttributes(), (key, _) =>
        {
            if (Array.IndexOf(PyOptparse.ErrorNames, key) >= 0)
                throw new PyNotImplementedError("rebinding optparse." + key + " is not supported");
        });
        PyModules.RegisterNative("copy", PyCopy.CreateAttributes());
        PyModules.RegisterNative("shutil", PyShutil.CreateAttributes());
        PyModules.RegisterNative("zipfile", PyZipfile.CreateAttributes(), (key, _) =>
        {
            if (key == "BadZipFile") throw new PyNotImplementedError("rebinding zipfile.BadZipFile is not supported");
        });
        RegisterDateTime();
        PyModules.RegisterNative("random", PyRandomModule.CreateAttributes());
        RegisterString();
        PyModules.RegisterNative("enum", PyEnum.CreateAttributes(), (key, _) =>
        {
            if (key is "Enum" or "Flag" or "auto")
                throw new PyNotImplementedError($"rebinding enum.{key} is not supported");
        });
        PyModules.RegisterNative("atexit", PyAtexit.CreateAttributes());
        RegisterWarnings();
        PyModules.RegisterNative("unittest", PyUnittest.CreateAttributes(), (key, _) =>
        {
            if (key == "TestCase")
                throw new PyNotImplementedError("rebinding unittest.TestCase is not supported");
        });
        PyModules.RegisterNative("dataclasses", PyDataclasses.CreateAttributes(), (key, _) =>
        {
            if (key == "FrozenInstanceError")
                throw new PyNotImplementedError("rebinding dataclasses.FrozenInstanceError is not supported");
        });
        RegisterOs();
        PyModules.RegisterNative("pathlib", PyPaths.CreateAttributes());
        PyModules.RegisterNative("urllib", new Dictionary<string, object?>());
        PyModules.RegisterNative("urllib.parse", PyUrlParse.CreateAttributes());
        PyModules.RegisterNative("urllib.request", PyHttp.RequestAttributes());
        PyModules.RegisterNative("urllib.error", PyHttp.ErrorAttributes());
        PyModules.RegisterNative("http", new Dictionary<string, object?>());
        PyModules.RegisterNative("http.client", PyHttp.ClientAttributes());
        PyModules.RegisterNative("ssl", PySsl.CreateAttributes());
        PyModules.RegisterNative("importlib", PyImportlib.CreateAttributes());
        PyImportlibMetadata.Register();
        PyModules.RegisterNative("importlib.resources", PyImportlibResources.CreateAttributes());
        PyModules.RegisterNative("importlib.machinery", PyModuleSpec.CreateAttributes());
        PyModules.RegisterNative("importlib.util", PyImportlibUtil.CreateAttributes());
    }

    // 这些私有whole-registrar helper只抽取原有登记序列；默认路径与已验Core/Math权限不变。
    private static void RegisterRegexTextWrap()
    {
        // 捕获实际登记字典的compile身份；不提前Import，不为见证另建一份re。
        var regex = PyRegex.CreateAttributes();
        var dedentCompile = new PyTextDedentCompile((PyFunction)regex["compile"]!);
        PyModules.RegisterNative("re", regex, (key, _) =>
        {
            if (key == "error")
                throw new PyNotImplementedError("rebinding re.error is not supported");
        });
        PyTextWrap.Register(dedentCompile);
    }

    private static void RegisterCollections()
    {
        PyModules.RegisterNative("collections", PyCollections.CreateAttributes());
        PyModules.RegisterNative("collections.abc", PyAbc.CreateAttributes());
        PyModules.Import("collections.abc");
    }

    private static void RegisterTypes()
    {
        PyModules.RegisterNative("types", new Dictionary<string, object?>
        {
            ["MappingProxyType"] = PyMappingProxy.Type,
            ["TracebackType"] = PyNativeTraceback.Type,
            ["ModuleType"] = PyModuleIdentity.Root,
            ["MethodType"] = PyType.Get("method"),
        });
    }

    private static void RegisterFunctools() => PyModules.RegisterNative("functools", PyFunctools.CreateAttributes());

    private static void RegisterContextTyping() => PyContextLib.RegisterWithTyping();

    private static void RegisterFuture() => PyModules.RegisterNative("__future__", PyFuture.CreateAttributes());

    private static void RegisterDateTime() => PyModules.RegisterNative("datetime", PyDateTimeModule.CreateAttributes());

    private static void RegisterString() => PyModules.RegisterNative("string", PyStringModule.CreateAttributes());

    private static void RegisterWarnings() => PyModules.RegisterNative("warnings", PyWarnings.CreateAttributes(), PyWarnings.BeforeSet);

    private static void RegisterOs()
    {
        var os = PyOs.CreateAttributes();
        os["environ"] = new PyEnvironment();
        os["getenv"] = PyNativeFunctions.Create("getenv", ["key", "default"], [null, PyNone.Instance], 1,
            args => PyEnvironment.Get(args[0], args[1]));
        os["putenv"] = PyNativeFunctions.Create("putenv", ["key", "value"], [null, null], 2, args =>
        { PyEnvironment.Set(args[0], args[1]); return PyNone.Instance; });
        os["unsetenv"] = PyNativeFunctions.Create("unsetenv", ["key"], [null], 1, args =>
        { PyEnvironment.Unset(args[0]); return PyNone.Instance; });
        PyModules.RegisterNative("os", os);
        PyModules.RegisterNative("os.path", PyOsPath.CreateAttributes());
        // os.path同时是os的公开属性；与import os.path返回同一模块对象。
        PyModules.Import("os.path");
    }

    private static void RegisterBuiltins()
    {
        // 直接复用同一受限内建字典；其它静态内建尚未支持动态重绑，不能假装写入生效。
        PyModules.RegisterNativeLazy("builtins", "", "", static () => { },
            static key => PyModuleBuiltins.Default.TryGet(key, out var value) ? value
                : PyModuleBuiltins.IsUnsupported(key)
                    ? throw new PyNotImplementedError($"builtin '{key}' is not implemented")
                    : throw new PyAttributeError($"module 'builtins' has no attribute '{key}'"),
            static (_, _, _) => throw new PyNotImplementedError("rebinding the builtins module is not supported"));
    }

    private static void RegisterMath() => PyModules.RegisterNative("math", PyMathModule.CreateAttributes());

    private static PyFunction Forward(string name, Func<object?[], string[], object?[], object?> call) =>
        new(name, PySignature.Create(name, [], [], []), (_, args, names, values) => call(args, names, values), [], false);
}
