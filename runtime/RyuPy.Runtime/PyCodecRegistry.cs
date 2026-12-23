// 原生标准codec正缓存：规范化的原始查找键保留独立身份，已知未实现/真正未知不混淆。
// 仅实际codecs注册调用Bind，不执行任意搜索/第三方模块或按消费者名称授权。
using System;
using System.Collections.Generic;
using System.Runtime.CompilerServices;
using System.Text;

namespace RyuPy.Runtime;

internal sealed class PyCodecRegistry
{
    private readonly Dictionary<string, PyCodecInfo> entries = new(StringComparer.Ordinal);
    private readonly Dictionary<PyCodecKind, PyCodecSpec> specs = new();
    private readonly Api lookup;
    private static readonly ConditionalWeakTable<Dictionary<string, object?>, PyCodecRegistry> Registrations = new();

    private PyCodecRegistry() => lookup = new(this, "lookup");

    internal static Dictionary<string, object?> Bind(Dictionary<string, object?> members)
    {
        var registry = new PyCodecRegistry();
        members.Add("CodecInfo", PyCodecInfo.Type);
        members.Add("lookup", registry.lookup);
        members.Add("encode", new Api(registry, "encode"));
        members.Add("decode", new Api(registry, "decode"));
        Registrations.Add(members, registry);
        return members;
    }

    // 旧codec文件实验只接受其原模块真实lookup；公开改绑同名值仍由原模块缓存guard拒绝。
    internal static bool HasOriginalLookup(Dictionary<string, object?> members) =>
        Registrations.TryGetValue(members, out var registry)
        && members.TryGetValue("lookup", out var value) && ReferenceEquals(value, registry.lookup);

    internal object Lookup(object? value)
    {
        if (!PyStringLayout.TryGet(value, out string raw))
            throw PyCodecSpec.Own(new PyTypeError($"lookup() argument must be str, not {(value is null or PyNone ? "None" : PyRepr.TypeName(value))}"));
        PyCodecSpec.ValidateOption(value!, raw);
        string key = Normalize(raw);
        lock (entries)
        {
            if (entries.TryGetValue(key, out var cached)) return cached;
            string module = PyLocaleAliases.Codec(key) ?? PyLocaleAliases.Codec(key.Replace('.', '_')) ?? key;
            PyCodecKind kind = module switch
            {
                "utf_8" => PyCodecKind.Utf8, "ascii" => PyCodecKind.Ascii, "latin_1" => PyCodecKind.Latin1,
                _ => throw Unresolved(module, raw),
            };
            if (!specs.TryGetValue(kind, out var spec)) specs.Add(kind, spec = new(kind));
            var result = spec.Info();
            entries.Add(key, result);
            return result;
        }
    }

    // CP原型已验证ASCII小写/点与标点段，包括非ASCII、前后分隔符、dotted alias独立cache键。
    private static string Normalize(string text)
    {
        var key = new StringBuilder(text.Length);
        bool pending = false;
        for (int i = 0; i < text.Length;)
        {
            char ch = text[i];
            i += PyText.CodePointWidth(text, i);
            if (ch != '.' && !char.IsAsciiLetterOrDigit(ch))
            {
                pending = key.Length != 0;
                continue;
            }
            if (pending) key.Append('_');
            pending = false;
            key.Append(char.ToLowerInvariant(ch));
        }
        return key.ToString();
    }

    // 只识别真实标准codec模块边界，不声称这些已执行；平台专用mbcs/oem在非Windows不存在。
    // 名称取自CP标准encodings公开模块库存，本轮双CP验证已选正/负族。
    private static readonly HashSet<string> KnownModules = new((
        "ascii,base64_codec,big5,big5hkscs,bz2_codec,charmap,cp037,cp1006,cp1026,cp1125,cp1140,cp1250,cp1251,cp1252,cp1253,cp1254,cp1255,cp1256,cp1257,cp1258,cp273,cp424,cp437,cp500,cp720,cp737,cp775,cp850,cp852,cp855,cp856,cp857,cp858,cp860,cp861,cp862,cp863,cp864,cp865,cp866,cp869,cp874,cp875,cp932,cp949,cp950,euc_jis_2004,euc_jisx0213,euc_jp,euc_kr,gb18030,gb2312,gbk,hex_codec,hp_roman8,hz,idna,"
        + "iso2022_jp,iso2022_jp_1,iso2022_jp_2,iso2022_jp_2004,iso2022_jp_3,iso2022_jp_ext,iso2022_kr,iso8859_1,iso8859_10,iso8859_11,iso8859_13,iso8859_14,iso8859_15,iso8859_16,iso8859_2,iso8859_3,iso8859_4,iso8859_5,iso8859_6,iso8859_7,iso8859_8,iso8859_9,johab,koi8_r,koi8_t,koi8_u,kz1048,latin_1,mac_arabic,mac_croatian,mac_cyrillic,mac_farsi,mac_greek,mac_iceland,mac_latin2,mac_roman,mac_romanian,mac_turkish,palmos,ptcp154,punycode,quopri_codec,raw_unicode_escape,rot_13,shift_jis,shift_jis_2004,shift_jisx0213,tis_620,undefined,unicode_escape,utf_16,utf_16_be,utf_16_le,utf_32,utf_32_be,utf_32_le,utf_7,utf_8,utf_8_sig,uu_codec,zlib_codec").Split(','), StringComparer.Ordinal);

    private static PyBaseException Unresolved(string module, string raw) => PyCodecSpec.Own(
        KnownModules.Contains(module) || (OperatingSystem.IsWindows() && module is ("mbcs" or "oem"))
            ? new PyNotImplementedError("native codec not implemented: " + raw) : new PyLookupError("unknown encoding: " + raw));

    private sealed class Api(PyCodecRegistry registry, string method) : PyNativeObject, IPyNativeCallable
    {
        public override string TypeName => "builtin_function_or_method";
        public override object? GetAttr(string name) => name switch
        {
            "__name__" or "__qualname__" => method, "__module__" => "_codecs",
            "__class__" => PyType.Get("builtin_function_or_method"), _ => throw Missing(name),
        };

        public object? Invoke(object?[] args, string[] names, object?[] values)
        {
            if (method == "lookup")
            {
                if (names.Length != 0) throw PyCodecSpec.Own(new PyTypeError("_codecs.lookup() takes no keyword arguments"));
                if (args.Length != 1) throw PyCodecSpec.Own(new PyTypeError($"_codecs.lookup() takes exactly one argument ({args.Length} given)"));
                return registry.Lookup(args[0]);
            }
            var a = PyInspectModule.Arguments(method, ["obj","encoding","errors"], ["pos","pos","pos"],
                [null,"utf-8","strict"], 1, args, names, values);
            if (!PyStringLayout.TryGet(a[1], out var encoding))
                throw PyCodecSpec.Own(new PyTypeError($"{method}() argument 'encoding' must be str, not {(a[1] is null or PyNone ? "None" : PyRepr.TypeName(a[1]))}"));
            if (!PyStringLayout.TryGet(a[2], out var errors))
                throw PyCodecSpec.Own(new PyTypeError($"{method}() argument 'errors' must be str, not {(a[2] is null or PyNone ? "None" : PyRepr.TypeName(a[2]))}"));
            PyCodecSpec.ValidateOption(a[1]!, encoding);
            PyCodecSpec.ValidateOption(a[2]!, errors);
            var info = (PyCodecInfo)registry.Lookup(a[1]);
            // CP C registry执行原始四元组槽；实例的同名可变字段不改变已登记的函数。
            var result = PyOps.CallValue(info.Items[method == "encode" ? 0 : 1], [a[0],errors], [], []);
            if (result is not PyTuple { Length: 2 } pair) throw PyCodecSpec.Own(new PyTypeError("codec must return a tuple (object, integer)"));
            return pair.Items[0];
        }
    }
}
