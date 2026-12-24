// 仅分析实际嵌入 runtime DLL 的PE与符号；不运行被分析assembly，不计时。
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

static class Program
{
    static string Hash(byte[] data) => Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant();
    static string AttrType(MetadataReader md, CustomAttribute attr)
    {
        if (attr.Constructor.Kind == HandleKind.MemberReference)
        {
            var parent = md.GetMemberReference((MemberReferenceHandle)attr.Constructor).Parent;
            if (parent.Kind == HandleKind.TypeReference)
            {
                var t=md.GetTypeReference((TypeReferenceHandle)parent);
                return md.GetString(t.Namespace)+"."+md.GetString(t.Name);
            }
            if (parent.Kind == HandleKind.TypeDefinition)
            {
                var t=md.GetTypeDefinition((TypeDefinitionHandle)parent);
                return md.GetString(t.Namespace)+"."+md.GetString(t.Name);
            }
        }
        if (attr.Constructor.Kind == HandleKind.MethodDefinition)
        {
            var t=md.GetTypeDefinition(md.GetMethodDefinition((MethodDefinitionHandle)attr.Constructor).GetDeclaringType());
            return md.GetString(t.Namespace)+"."+md.GetString(t.Name);
        }
        return attr.Constructor.Kind.ToString();
    }
    static void Main(string[] args)
    {
        if(args.Length!=1)throw new ArgumentException("实际runtime DLL");
        string path=Path.GetFullPath(args[0]);
        using var stream=File.OpenRead(path);
        using var pe=new PEReader(stream);
        var md=pe.GetMetadataReader();
        var assembly=md.GetAssemblyDefinition();
        var module=md.GetModuleDefinition();
        var attrs=assembly.GetCustomAttributes().Select(h =>
        {
            var attr=md.GetCustomAttribute(h);
            string kind=AttrType(md,attr);
            string? value=null;
            if (kind.EndsWith("AssemblyInformationalVersionAttribute") ||
                kind.EndsWith("AssemblyFileVersionAttribute") ||
                kind.EndsWith("AssemblyMetadataAttribute"))
            {
                var b=md.GetBlobReader(attr.Value);
                if (b.ReadUInt16()!=1)throw new InvalidDataException("custom attribute prolog");
                value=b.ReadSerializedString();
                if(kind.EndsWith("AssemblyMetadataAttribute")) value += "=" + b.ReadSerializedString();
            }
            return new {Kind=kind,Raw=Convert.ToHexString(md.GetBlobBytes(attr.Value)),Value=value};
        }).ToArray();
        var methods=md.MethodDefinitions.Select(h =>
        {
            var m=md.GetMethodDefinition(h);
            var t=md.GetTypeDefinition(m.GetDeclaringType());
            var body=m.RelativeVirtualAddress!=0?pe.GetMethodBody(m.RelativeVirtualAddress):null;
            return new {Token=MetadataTokens.GetToken(h),Name=md.GetString(t.Namespace)+"."+md.GetString(t.Name)+"::"+md.GetString(m.Name),
                Signature=Convert.ToHexString(md.GetBlobBytes(m.Signature)),
                IL=body is null?null:Hash(body.GetILBytes()??[]),
                Local=body is null||body.LocalSignature.IsNil?null:Convert.ToHexString(md.GetBlobBytes(md.GetStandaloneSignature(body.LocalSignature).Signature)),
                EH=body?.ExceptionRegions.Select(x=>new {Kind=x.Kind.ToString(),x.TryOffset,x.TryLength,x.HandlerOffset,x.HandlerLength,x.FilterOffset,Catch=MetadataTokens.GetToken(x.CatchType)}).ToArray()};
        }).ToArray();
        var debug=new List<object>();
        foreach(var entry in pe.ReadDebugDirectory())
        {
            if(entry.Type==DebugDirectoryEntryType.CodeView)
            {
                var cv=pe.ReadCodeViewDebugDirectoryData(entry);
                debug.Add(new {Kind=entry.Type.ToString(),cv.Path,cv.Guid,cv.Age,entry.DataSize});
            }
            else if(entry.Type==DebugDirectoryEntryType.EmbeddedPortablePdb)
            {
                using var provider=pe.ReadEmbeddedPortablePdbDebugDirectoryData(entry);
                var pdb=provider.GetMetadataReader();
                var docs=pdb.Documents.Select(h =>
                {
                    var d=pdb.GetDocument(h);
                    return new {Name=pdb.GetString(d.Name),Hash=Convert.ToHexString(pdb.GetBlobBytes(d.Hash)),
                        Algorithm=pdb.GetGuid(d.HashAlgorithm),Language=pdb.GetGuid(d.Language)};
                }).ToArray();
                var custom=pdb.CustomDebugInformation.Select(h=>
                {
                    var d=pdb.GetCustomDebugInformation(h);
                    var kind=pdb.GetGuid(d.Kind);
                    var data=pdb.GetBlobBytes(d.Value);
                    return new {Kind=kind,Token=MetadataTokens.GetToken(d.Parent),Sha=Hash(data),Size=data.Length,
                        SourceLink=kind==new Guid("cc110556-a091-4d38-9fec-25ab9a351a6a")?Encoding.UTF8.GetString(data):null};
                }).ToArray();
                debug.Add(new {Kind=entry.Type.ToString(),entry.DataSize,Documents=docs,Custom=custom});
            }
            else debug.Add(new {Kind=entry.Type.ToString(),entry.DataSize});
        }
        var result=new {Path=path,Sha=Hash(File.ReadAllBytes(path)),Mvid=md.GetGuid(module.Mvid),
            AssemblyName=md.GetString(assembly.Name),assembly.Version,Attributes=attrs,
            Metadata=Hash(pe.GetMetadata().GetContent().ToArray()),PETime=pe.PEHeaders.CoffHeader.TimeDateStamp,
            MethodCount=methods.Length,Methods=methods,Debug=debug};
        Console.WriteLine(JsonSerializer.Serialize(result,new JsonSerializerOptions{WriteIndented=true}));
    }
}
