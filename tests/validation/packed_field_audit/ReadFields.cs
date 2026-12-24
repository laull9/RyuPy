using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;
if(args.Length!=2)throw new ArgumentException("dll output");
using var pe=new PEReader(File.OpenRead(args[0]));
var md=pe.GetMetadataReader();int fields=0;bool ok=true;int initializers=0;bool initOk=true;
foreach(var th in md.TypeDefinitions)
{
    var t=md.GetTypeDefinition(th);string owner=md.GetString(t.Namespace)+"."+md.GetString(t.Name);
    foreach(var h in t.GetFields())
    {
        var f=md.GetFieldDefinition(h);string name=md.GetString(f.Name);
        if(!name.StartsWith("__lit_",StringComparison.Ordinal))continue;
        fields++;ok&=owner=="RyuPy.Generated.Module"&&(f.Attributes&FieldAttributes.FieldAccessMask)==FieldAttributes.Private&&(f.Attributes&FieldAttributes.Static)!=0;
    }
    foreach(var mh in t.GetMethods())
    {
        var m=md.GetMethodDefinition(mh);if(md.GetString(m.Name)!="__init_literals")continue;
        initializers++;initOk&=owner=="RyuPy.Generated.Module"&&(m.Attributes&MethodAttributes.MemberAccessMask)==MethodAttributes.Private&&(m.Attributes&MethodAttributes.Static)!=0;
    }
}
var note=new {assembly_sha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))).ToLowerInvariant(),literal_fields=fields,all_literal_fields_private_static=ok&&fields>0,literal_initializers=initializers,literal_initializer_private_static=initOk&&initializers==1};
File.WriteAllText(args[1],JsonSerializer.Serialize(note));
