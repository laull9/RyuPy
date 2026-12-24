using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using System.Security.Cryptography;
using System.Reflection;
if(args.Length!=2)throw new ArgumentException();
using var pe=new PEReader(File.OpenRead(args[0]));
var md=pe.GetMetadataReader();
var sigs=new List<string>();var docs=new List<string>();var debug=new List<object>();
foreach(var th in md.TypeDefinitions)
{
    var t=md.GetTypeDefinition(th);
    if(md.GetString(t.Namespace)!="RyuPy.Runtime"||md.GetString(t.Name)!="PyOps")continue;
    foreach(var h in t.GetMethods())
    {
        var m=md.GetMethodDefinition(h);
        if(md.GetString(m.Name)=="MakePackedLiteralTuple")sigs.Add(Convert.ToHexString(md.GetBlobBytes(m.Signature)));
    }
}
foreach(var d in pe.ReadDebugDirectory())
{
    debug.Add(new{type=d.Type.ToString(),stamp=d.Stamp,size=d.DataSize});
    if(d.Type==DebugDirectoryEntryType.CodeView)
    {
        var cv=pe.ReadCodeViewDebugDirectoryData(d);
        debug.Add(new{codeview_guid=cv.Guid,cv.Age,cv.Path});
    }
    if(d.Type==DebugDirectoryEntryType.EmbeddedPortablePdb)
    {
        using var prov=pe.ReadEmbeddedPortablePdbDebugDirectoryData(d);
        var pdb=prov.GetMetadataReader();
        foreach(var dh in pdb.Documents)
            docs.Add(pdb.GetString(pdb.GetDocument(dh).Name));
    }
}
var asm=md.GetAssemblyDefinition();
var attrs=new List<object>();
foreach(var ah in asm.GetCustomAttributes())
{
    var a=md.GetCustomAttribute(ah);
    if(a.Constructor.Kind!=HandleKind.MemberReference)continue;
    var m=md.GetMemberReference((MemberReferenceHandle)a.Constructor);
    if(m.Parent.Kind!=HandleKind.TypeReference)continue;
    var tr=md.GetTypeReference((TypeReferenceHandle)m.Parent);
    var n=md.GetString(tr.Name);
    if(n.Contains("Version",StringComparison.Ordinal)||n.Contains("Metadata",StringComparison.Ordinal))
        attrs.Add(new{name=n,blob=Convert.ToHexString(md.GetBlobBytes(a.Value))});
}
var note=new{sha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))).ToLowerInvariant(),
    bytes=new FileInfo(args[0]).Length,version=asm.Version.ToString(),mvid=md.GetGuid(md.GetModuleDefinition().Mvid),helper_signatures=sigs,debug,documents=docs.Order().ToArray(),attrs};
File.WriteAllText(args[1],JsonSerializer.Serialize(note));
