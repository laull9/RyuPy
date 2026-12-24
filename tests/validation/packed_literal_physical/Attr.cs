using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;
var results=new Dictionary<string,object>();
foreach(var spec in args)
{
    var parts=spec.Split('=',2);var arm=parts[0];var path=parts[1];
    using var pe=new PEReader(File.OpenRead(path));var md=pe.GetMetadataReader();
    var attrs=new Dictionary<string,string?>();
    foreach(var ah in md.GetAssemblyDefinition().GetCustomAttributes()){
        var a=md.GetCustomAttribute(ah);
        if(a.Constructor.Kind!=HandleKind.MemberReference)continue;
        var m=md.GetMemberReference((MemberReferenceHandle)a.Constructor);
        if(m.Parent.Kind!=HandleKind.TypeReference)continue;
        var tr=md.GetTypeReference((TypeReferenceHandle)m.Parent);
        string n=md.GetString(tr.Name);
        if(n!="AssemblyProductAttribute"&&n!="AssemblyInformationalVersionAttribute"&&n!="AssemblyTitleAttribute"&&n!="AssemblyCompanyAttribute")continue;
        var reader=md.GetBlobReader(a.Value);
        if(reader.ReadUInt16()!=1)throw new InvalidDataException("attribute prolog");
        attrs.Add(n,reader.ReadSerializedString());
        if(reader.ReadUInt16()!=0||reader.RemainingBytes!=0)throw new InvalidDataException("unexpected named args");
    }
    if(!attrs.ContainsKey("AssemblyProductAttribute"))throw new InvalidDataException("missing product");
    var sha=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))).ToLowerInvariant();
    results.Add(arm,new{sha,attrs});
}
Console.WriteLine(JsonSerializer.Serialize(results));
