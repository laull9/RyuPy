// GNUTranslations 的私有整数查找内核。目录源由调用方显式传入，不推测宿主 prefix，
// 不读取真实环境、注册模块或触发 provider。语义参考 CPython 3.12.13 Lib/gettext.py。
using System;
using System.Collections.Generic;
using System.Numerics;

namespace RyuPy.Runtime;

// 单个解释器、单线程、固定 GNU 类的缓存。查找函数返回源内唯一的规范化文件标识，
// 文件不存在返回 null；读取函数只接收已解析的标识，I/O 失败须抛 PyOSError。
internal sealed class PyTranslationStore(Func<string, string, string?> locate, Func<string, byte[]> read)
{
    private readonly Dictionary<string, PyMoCatalog> cache = new(StringComparer.Ordinal);

    internal List<string> Find(string domain, IReadOnlyDictionary<string, string> environment,
        IEnumerable<string>? languages = null, bool all = true)
    {
        var found = new List<string>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (string name in languages ?? Preferences(environment))
        {
            foreach (string candidate in PyLocaleNames.Expand(name))
            {
                if (!seen.Add(candidate)) continue;
                if (candidate == "C") return found;
                if (locate(domain, candidate) is not string id) continue;
                found.Add(id);
                if (!all) return found;
            }
        }
        return found;
    }

    private static IEnumerable<string> Preferences(IReadOnlyDictionary<string, string> environment)
    {
        foreach (string key in new[] { "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG" })
        {
            if (!environment.TryGetValue(key, out string? value) || value.Length == 0) continue;
            foreach (string name in value.Split(':')) yield return name;
            break;
        }
        yield return "C";
    }

    internal PyTranslations Load(string domain, IReadOnlyDictionary<string, string> environment,
        IEnumerable<string>? languages = null, bool fallback = false)
    {
        var ids = Find(domain, environment, languages);
        if (ids.Count == 0 && !fallback)
            throw new PyFileNotFoundError("No translation file found for domain");
        var chain = new List<PyMoCatalog>();
        foreach (string id in ids)
        {
            if (!cache.TryGetValue(id, out PyMoCatalog? catalog))
            {
                catalog = PyMoCatalog.Parse(read(id));
                cache.Add(id, catalog);
            }
            chain.Add(catalog);
        }
        // 复用已解析数据，不共享上次调用的后继目录。
        return new PyTranslations(chain);
    }

    // dgettext 等只吞加载时的 OSError，绝不能把查找时的求值错误变为原文。
    internal PyTranslations ForDomain(string domain, IReadOnlyDictionary<string, string> environment)
    {
        try { return Load(domain, environment); }
        catch (PyOSError) { return new PyTranslations([]); }
    }
}

internal sealed class PyTranslations(List<PyMoCatalog> chain)
{
    internal string Get(string message, string? context = null) =>
        Lookup(message, null, context) ?? message;

    internal string NGet(string singular, string plural, BigInteger n, string? context = null) =>
        Lookup(singular, n, context) ?? (n.IsOne ? singular : plural);

    private string? Lookup(string message, BigInteger? count, string? context)
    {
        string key = context == null ? message : context + "\u0004" + message;
        foreach (var catalog in chain)
            if (catalog.Lookup(key, count) is string translation) return translation;
        return null;
    }
}
