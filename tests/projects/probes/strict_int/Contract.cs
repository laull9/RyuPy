// 对照三个真实 PE。默认候选的类型集合、原始签名及方法 IL 必须和 A 完全相同。
using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text;

static string Digest(string path, bool trial)
{
    using var stream = File.OpenRead(path);
    using var pe = new PEReader(stream);
    var md = pe.GetMetadataReader();
    using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
    int layouts = 0, entries = 0, values = 0;
    foreach (var handle in md.TypeDefinitions)
    {
        var type = md.GetTypeDefinition(handle);
        string name = md.GetString(type.Namespace) + "." + md.GetString(type.Name);
        hash.AppendData(Encoding.UTF8.GetBytes(name + "\0"));
        if (name == "RyuPy.Runtime.PyStrictInt")
        {
            layouts++;
            if ((type.Attributes & TypeAttributes.Sealed) == 0) throw new Exception("布局非密封");
            var nested = type.GetNestedTypes().Select(md.GetTypeDefinition).Single(t => md.GetString(t.Name) == "Value");
            foreach (string key in new[] { "Bits", "Layout" })
            {
                var field = nested.GetFields().Select(md.GetFieldDefinition).Single(f => md.GetString(f.Name) == key);
                if ((field.Attributes & FieldAttributes.InitOnly) == 0) throw new Exception("整数载荷可写");
            }
            values++;
        }
        foreach (var h in type.GetMethods())
        {
            var m = md.GetMethodDefinition(h);
            var sig = md.GetBlobBytes(m.Signature);
            string method = md.GetString(m.Name);
            if (method == "PrepareStrictIntClass")
            {
                entries++;
                if (name != "RyuPy.Runtime.PyOps" || Convert.ToHexString(sig) != "00021C0E1D1C" ||
                    (m.Attributes & MethodAttributes.MemberAccessMask) != MethodAttributes.Public ||
                    (m.Attributes & MethodAttributes.Static) == 0)
                    throw new Exception("冷入口签名不符");
            }
            hash.AppendData(Encoding.UTF8.GetBytes(method + "\0"));
            hash.AppendData(sig);
            if (m.RelativeVirtualAddress != 0)
                hash.AppendData(pe.GetMethodBody(m.RelativeVirtualAddress).GetILBytes()!);
        }
    }
    int required = trial ? 1 : 0;
    if (layouts != required || entries != required || values != required)
        throw new Exception("试验布局或 ABI 泄漏/缺失");
    var digest = Convert.ToHexString(hash.GetHashAndReset());
    Console.WriteLine($"{path}: types={md.TypeDefinitions.Count} entries={entries} digest={digest}");
    return digest;
}

if (args.Length != 3) throw new Exception("必须提供 A、未开开关 B、显式 B");
string a = Digest(args[0], false), off = Digest(args[1], false), b = Digest(args[2], true);
if (a != off || a == b) throw new Exception("默认 PE 发生变化或试验未启用");
