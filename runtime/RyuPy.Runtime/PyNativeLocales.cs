// 纯原生产品的封闭 GNU gettext 子集。编译器按程序集 owner 签发完整目录（可以为空），
// 没有凭据不注册；运行时只查冻结字节，绝不从 cwd、PYTHONHOME、用户文件或宿主目录补齐。
using System;
using System.Collections.Generic;
using System.Text.Json;

namespace RyuPy.Runtime;

/// <summary>仅由静态导入 gettext 的 native 产品在用户代码前调用。</summary>
public static class PyNativeLocales
{
    private static readonly object Gate = new();
    private static Type? owner;
    private static string? inventory;

    /// <summary>绑定生成程序类型和仅含已声明 .mo 数据的封闭载荷。</summary>
    public static void Configure(Type productOwner, string payload)
    {
        if (productOwner == null || payload == null || payload.Length > 2 * 1024 * 1024)
            throw new PyValueError("invalid native locale inventory");
        lock (Gate)
        {
            if (owner != null)
            {
                if (ReferenceEquals(productOwner, owner) && inventory == payload) return;
                throw new PyNotImplementedError("conflicting native locale owner or inventory");
            }
            if (PyModules.TryCached("gettext", out _))
                throw new PyNotImplementedError("late native locale configuration");
            var store = Decode(payload);
            var functions = new Dictionary<string, object?>(StringComparer.Ordinal);
            // 参数名与原版 gettext 函数一致。未实现的 translation/install 等不挂到模块。
            foreach (string prefix in new[] { "", "d" })
            {
                bool domain = prefix.Length != 0;
                foreach (string extra in new[] { "", "p" })
                {
                    bool context = extra.Length != 0;
                    foreach (bool plural in new[] { false, true })
                    {
                        string name = prefix + (plural ? "n" : "") + extra + "gettext";
                        List<string> args = [];
                        if (domain) args.Add("domain");
                        if (context) args.Add("context");
                        if (plural) args.AddRange(["msgid1", "msgid2", "n"]);
                        else args.Add("message");
                        functions[name] = PyNativeFunctions.Create(name, args.ToArray(), new object?[args.Count],
                            args.Count, values => Lookup(store, domain, context, plural, values));
                    }
                }
            }
            // 无目录基础类也须由真实产品owner签发；不扩大或绕开冻结GNU目录合同。
            functions["NullTranslations"] = PyNullTranslations.Build();
            PyModules.RegisterNative("gettext", functions);
            inventory = payload;
            owner = productOwner;
        }
    }

    private static object Lookup(PyTranslationStore store, bool hasDomain, bool hasContext, bool plural, object?[] args)
    {
        int at = 0;
        string Text() => args[at++] as string
            ?? throw new PyNotImplementedError("native gettext requires string messages, contexts and domains");
        string domain = hasDomain ? Text() : "messages";
        string? context = hasContext ? Text() : null;
        string message = Text();
        if (plural && !PyInt.IsInt(args[^1]))
            throw new PyNotImplementedError("non-integer gettext plural counts are not supported");
        PyTranslations translation;
        try { translation = store.ForDomain(domain, PyEnvironment.LocaleValues); }
        catch (PyMoCatalog.ShortStructure)
        {
            throw new PyNotImplementedError("native gettext does not implement struct.error for truncated catalogs");
        }
        catch (NotSupportedException e) { throw new PyNotImplementedError(e.Message); }
        try
        {
            return plural ? translation.NGet(message, Text(), PyInt.ToBigInteger(args[^1]!), context)
                : translation.Get(message, context);
        }
        catch (NotSupportedException e) { throw new PyNotImplementedError(e.Message); }
    }

    private static PyTranslationStore Decode(string payload)
    {
        using JsonDocument data = JsonDocument.Parse(payload);
        var root = data.RootElement;
        string module = root.GetProperty("owner").GetString() ?? "";
        var catalogs = root.GetProperty("catalogs");
        if (root.GetProperty("schema_version").GetInt32() != 1 || module.Length == 0 ||
            catalogs.GetArrayLength() > 64)
            throw new PyValueError("invalid native locale owner or inventory");
        var ids = new Dictionary<(string, string), string>();
        var files = new Dictionary<string, byte[]>(StringComparer.Ordinal);
        foreach (var catalog in catalogs.EnumerateArray())
        {
            string lang = catalog.GetProperty("language").GetString()!;
            string domain = catalog.GetProperty("domain").GetString()!;
            byte[] bytes = Convert.FromHexString(catalog.GetProperty("mo_hex").GetString()!);
            // 此处是程序集私有的逻辑资源标识，不能传给宿主文件 API。
            string id = module + "/share/locale/" + lang + "/LC_MESSAGES/" + domain + ".mo";
            if (!ids.TryAdd((domain, lang), id) || !files.TryAdd(id, bytes))
                throw new PyValueError("duplicate native gettext catalog");
        }
        return new PyTranslationStore((domain, locale) => ids.GetValueOrDefault((domain, locale)),
            id => files[id]);
    }
}
