// 仅由显式运行配置启用：import 的执行归属来自冻结计划与真实注册令牌，不从观测报告推导。
using System.Collections.Frozen;
using System.Text.Json;
using RyuPy.Runtime;

namespace RyuPy.CPython;

internal sealed class CilImportPolicy
{
    private readonly FrozenSet<string> sources, interfaces, packages;
    private readonly Dictionary<string, object> registrations = new(StringComparer.Ordinal);
    private long denied, reverseLoads, interfaceLoads, importNames;

    private CilImportPolicy(HashSet<string> compiled, HashSet<string> builtins)
    {
        sources = compiled.ToFrozenSet(StringComparer.Ordinal);
        interfaces = builtins.ToFrozenSet(StringComparer.Ordinal);
        packages = compiled.Where(n => n.Contains('.')).Select(n => n[..n.LastIndexOf('.')])
            .ToFrozenSet(StringComparer.Ordinal);
        if (!sources.Contains("__main__") || !packages.IsSubsetOf(sources) || packages.Contains("__main__"))
            throw Invalid("缺少 __main__ 或普通父包");
        if (sources.Any(n => n.Split('.')[0] is "sys" or "builtins"))
            throw Invalid("编译源与内建接口冲突");
        if (interfaces.Any(n => n is not ("sys" or "builtins")))
            throw Invalid("仅支持精确 sys、builtins 内建接口");
    }

    private static InvalidDataException Invalid(string reason) => new("cil_import_policy: " + reason);

    internal static CilImportPolicy? Read(JsonElement root)
    {
        if (!root.TryGetProperty("cil_import_policy", out JsonElement policy)) return null;
        if (root.EnumerateObject().GroupBy(p => p.Name, StringComparer.Ordinal).Any(g => g.Count() > 1))
            throw Invalid("配置键重复");
        if (root.TryGetProperty("entry_script", out _) ||
            root.TryGetProperty("native_inspect_profile", out JsonElement inspect) && inspect.ValueKind != JsonValueKind.False)
            throw Invalid("不允许委派入口或动态 inspect");
        if (policy.ValueKind != JsonValueKind.Object || policy.EnumerateObject().Count() != 3 ||
            !policy.TryGetProperty("schema", out JsonElement schema) || schema.ValueKind != JsonValueKind.Number ||
            !schema.TryGetInt32(out int version) || version != 1)
            throw Invalid("要求 schema=1 和两个精确名称数组");
        return new(ReadNames(policy, "compiled_modules"), ReadNames(policy, "builtin_interfaces"));
    }

    private static HashSet<string> ReadNames(JsonElement policy, string field)
    {
        if (!policy.TryGetProperty(field, out JsonElement array) || array.ValueKind != JsonValueKind.Array)
            throw Invalid(field + " 必须为数组");
        var names = new HashSet<string>(StringComparer.Ordinal);
        foreach (JsonElement item in array.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.String || item.GetString() is not { } name ||
                name.Split('.').Any(part => part.Length == 0 || char.IsAsciiDigit(part[0]) ||
                    part.Any(c => c != '_' && !char.IsAsciiLetterOrDigit(c))) || !names.Add(name))
                throw Invalid(field + " 要求唯一 ASCII 模块名");
        }
        return names;
    }

    private PyImportError Deny(string name, string reason)
    {
        Interlocked.Increment(ref denied);
        return new PyImportError($"cil_import_policy: {reason}: {name}");
    }

    // PyModules.Registry 先写后通知；后续每次真实 import 都要比对令牌，不能靠一次注册永久授权。
    internal bool Register(string name)
    {
        object? token = PyModules.StockModuleRegistration(name);
        if (!sources.Contains(name))
        {
            if (token is not null) throw Deny(name, "未登记的编译源码");
            return false;
        }
        if (token is null || !PyModules.TryGetRegisteredPackage(name, out bool package) ||
            packages.Contains(name) && !package || name == "__main__" && package ||
            PyModules.TryCached(name, out _) || name != "__main__" && Native.rp_cil_cached(name) != 0 ||
            !registrations.TryAdd(name, token))
            throw Deny(name, "编译注册来源冲突");
        return true;
    }

    internal void RequireRegistered(string name)
    {
        if (name == "__main__" && registrations.Count != sources.Count)
            throw Deny(name, "编译模块注册尚未完整");
        if (!registrations.TryGetValue(name, out object? token) ||
            !ReferenceEquals(token, PyModules.StockModuleRegistration(name)))
            throw Deny(name, "没有匹配的编译模块注册");
    }

    internal bool Owns(string name)
    {
        if (interfaces.Contains(name)) return true;
        RequireRegistered(name);
        return false;
    }

    // CPython 先查 sys.modules 再进入 finder，必须在执行真实 IMPORT_NAME 前拦截命中路径。
    internal void CheckImportName(CPythonHost host, object? token, string caller, string? package,
        object? importer, string name, long level, object? fromlist)
    {
        Interlocked.Increment(ref importNames);
        RequireRegistered(caller);
        if (!ReferenceEquals(token, registrations[caller]) || !host.IsCanonicalCompiledBuiltin(importer, "__import__"))
            throw Deny(caller, "调用来源或 __import__ 已替换");
        if (level < 0) throw Deny(name, "非法导入层级");
        if (level > 0)
        {
            if (string.IsNullOrEmpty(package)) throw Deny(name, "相对导入缺少真实包名");
            while (--level > 0)
            {
                int dot = package.LastIndexOf('.');
                if (dot < 0) throw Deny(name, "相对导入越出包根");
                package = package[..dot];
            }
            name = name.Length == 0 ? package : package + "." + name;
        }
        if (interfaces.Contains(name)) Native.rp_decref(Acquire(name));
        else
        {
            CheckCompiledCache(host, name);
            for (int dot = name.IndexOf('.'); dot >= 0; dot = name.IndexOf('.', dot + 1))
                CheckCompiledCache(host, name[..dot]);
        }
        if (fromlist is null or PyNone) return;
        object?[] members = fromlist switch
        {
            object?[] array => array,
            PyTuple tuple => tuple.Items,
            _ => throw Deny(name, "未知 fromlist"),
        };
        foreach (object? member in members)
        {
            if (member is not string part || part.Length == 0 || part == "*" || part.Contains('\0'))
                throw Deny(name, "非法 fromlist");
            string child = name + "." + part;
            // 真属性无需模块授权；已有同名 CP 缓存、或可触发的编译子模块须核实身份。
            if (sources.Contains(child) || Native.rp_cil_cached(child) != 0) CheckCompiledCache(host, child);
        }
    }

    private void CheckCompiledCache(CPythonHost host, string name)
    {
        RequireRegistered(name);
        nint expected = 0;
        if (PyModules.TryCached(name, out PyModule? module))
        {
            if (module.ForeignObject is not PythonObject { IsDisposed: false } foreign ||
                !ReferenceEquals(foreign.Host, host)) throw Deny(name, "缺少编译模块对象");
            expected = foreign.Pointer;
        }
        if (Native.rp_cil_cache_matches(name, expected) == 0) throw Deny(name, "编译模块缓存不一致");
    }

    internal void CheckReverse(string name, int op)
    {
        // sys/builtins 已由启动冻结，若它们重新进入 finder 就不是原缓存对象，绝不继续搜盘。
        RequireRegistered(name);
        if (op == 21) Interlocked.Increment(ref reverseLoads);
    }

    internal nint Acquire(string name, bool systemStream = false)
    {
        if (!interfaces.Contains(name) && !(systemStream && name == "sys"))
            throw Deny(name, "不允许通过 CPython provider 导入");
        nint value = Native.rp_cil_interface(name == "sys" ? 0 : 1);
        if (value == 0) throw Deny(name, "内建模块身份已改变");
        if (!systemStream) Interlocked.Increment(ref interfaceLoads);
        return value;
    }

    internal void Write(Utf8JsonWriter writer)
    {
        writer.WriteStartObject("cil_import_policy");
        writer.WriteNumber("schema", 1);
        writer.WriteString("coverage", "managed_import_and_native_finder_only");
        writer.WriteBoolean("runtime_complete", false);
        writer.WriteBoolean("startup_covered", false);
        writer.WriteBoolean("python_cache_hits_covered", false);
        writer.WriteNumber("compiled_declarations", sources.Count);
        writer.WriteNumber("compiled_registrations", registrations.Count);
        writer.WriteNumber("import_name_checks", importNames);
        writer.WriteNumber("builtin_acquisitions", interfaceLoads);
        writer.WriteNumber("reverse_load_requests", reverseLoads);
        writer.WriteNumber("denials", denied);
        writer.WriteEndObject();
    }
}
