// 仅目录 JIT 生产者签发的「部署位置」；不改变候选资格、代码体、诊断名或资源类型。
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.CompilerServices;
using System.Text.Json;

namespace RyuPy.Runtime;

public static partial class PyModules
{
    // 版本与具体成员只在编译器签发一次。这里仅查相对路径文法及原登记锚，不按模块名找文件。
    internal static string JitCatalogMember(JsonElement value, string file, bool isPackage, string anchor)
    {
        if (value.ValueKind != JsonValueKind.String || value.GetString() is not { Length: > 0 and <= 1024 } path)
            throw new PyValueError("invalid catalog member");
        string[] parts = path.Split('/');
        if (parts.Length < 3 || parts[0] != "compiler-sources" || parts[1].Length is 0 or > 255
            || !char.IsAsciiLetterOrDigit(parts[1][0]) || parts[1].EndsWith('.')
            || parts[^1] != file || !file.EndsWith(".py", StringComparison.Ordinal)
            || file.Length > 255 || isPackage != (file == "__init__.py")
            || !anchor.EndsWith("/" + path, StringComparison.Ordinal))
            throw new PyValueError("catalog member disagrees with registered path");
        foreach (char c in parts[1])
            if (!char.IsAsciiLetterOrDigit(c) && c is not ('.' or '-' or '_'))
                throw new PyValueError("invalid catalog namespace");
        for (int i = 2; i < parts.Length; i++)
        {
            string item = i == parts.Length - 1 ? parts[i][..^3] : parts[i];
            if (item.Length > 255 || item.Contains('.') || !ValidClosedName(item))
                throw new PyValueError("invalid catalog source component");
        }
        return path;
    }

    // 权威是生成代码传入的计划，不扫描目录或读取外置报告。旧目录 JIT 不保证保留源码，
    // 这里只计算初始位置；删改源文件不会触发重编译或改变候选的可执行性。
    private static void BindJitCatalog(JsonElement members, Dictionary<string, Registration> locations,
        Dictionary<string, string> errors)
    {
        if (!OperatingSystem.IsLinux() || !RuntimeFeature.IsDynamicCodeSupported)
            throw new PyValueError("catalog deployment requires Linux directory JIT");
        string root = PyApplicationLayout.JitCatalogRoot(AppContext.BaseDirectory);
        var names = StrictKeys(members);
        if (names.Count == 0 || names.Count > locations.Count)
            throw new PyValueError("empty or oversized catalog deployment");
        foreach (var member in members.EnumerateObject())
        {
            string name = member.Name;
            if (errors.ContainsKey(name) || Cache.ContainsKey(name)
                || !locations.TryGetValue(name, out var location)
                || !CandidateCode.TryGetValue(name, out var code)
                || !code.MetadataEnabled || !code.FileBackedByGlobal
                || code.Package != location.Package || code.File != location.File
                || code.ResourceLocation is not { Kind: 1 } source
                || source != location.ResourceLocation || code.ResolvedFile != location.ResolvedFile
                || source.Anchor != code.ResolvedFile)
                throw new PyValueError("catalog deployment disagrees with source registration");

            string path = Path.Combine(root, JitCatalogMember(member.Value, code.File, source.IsPackage, source.Anchor));
            var instance = code.InstanceCode;
            if (instance is not null && (instance.Name != name || instance.Package != code.Package
                || instance.File != code.ResolvedFile || instance.IsPackage != source.IsPackage))
                throw new PyValueError("catalog deployment disagrees with instance code");
            // 先只改本次解码的私有副本。两种执行 ABI 与 finder 使用同一个已解析的初值。
            locations[name] = new Registration(code.Package, code.File, code.Init, code.Get, code.Set,
                path, true, new ResourceLocation(source.IsPackage, 1, path), true,
                instance is null ? null : instance with { File = path });
        }
        foreach (string name in names) CandidateCode[name] = locations[name];
    }
}
