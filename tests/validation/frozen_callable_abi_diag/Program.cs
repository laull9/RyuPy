// 比较真实失败JIT PE的成员签名Blob与实际加载Runtime MethodDef，不从名字推断类型。
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;

static void Require(bool value, string text) {if (!value) throw new InvalidOperationException(text);}
static string Sha(string p)=>Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(p))).ToLowerInvariant();
using var pf=File.OpenRead(args[0]);using var pe=new PEReader(pf);var pm=pe.GetMetadataReader();
using var rf=File.OpenRead(args[1]);using var re=new PEReader(rf);var rm=re.GetMetadataReader();
var target="RequireFrozenCallableValue";
var member=pm.MemberReferences.Select(h=>pm.GetMemberReference(h)).Single(x=>pm.GetString(x.Name)==target);
var old=pm.MemberReferences.Select(h=>pm.GetMemberReference(h)).Single(x=>pm.GetString(x.Name)=="SetDynamic");
var owner=rm.TypeDefinitions.Select(h=>rm.GetTypeDefinition(h)).Single(x=>rm.GetString(x.Name)=="PyModules"&&rm.GetString(x.Namespace)=="RyuPy.Runtime");
var actual=owner.GetMethods().Select(h=>rm.GetMethodDefinition(h)).Single(x=>rm.GetString(x.Name)==target);
var oldActual=owner.GetMethods().Select(h=>rm.GetMethodDefinition(h)).Single(x=>rm.GetString(x.Name)=="SetDynamic");
byte[] m=pm.GetBlobBytes(member.Signature),o=pm.GetBlobBytes(old.Signature),a=rm.GetBlobBytes(actual.Signature),oa=rm.GetBlobBytes(oldActual.Signature);
Console.WriteLine($"ACTUAL_ABI_PE {Sha(args[0])} RUNTIME {Sha(args[1])}");
Console.WriteLine($"ACTUAL_FROZEN_MEMBERREF {Convert.ToHexString(m)} RUNTIME_METHODDEF {Convert.ToHexString(a)}");
Console.WriteLine($"ACTUAL_OLD_SETDYNAMIC_MEMBERREF {Convert.ToHexString(o)} RUNTIME_METHODDEF {Convert.ToHexString(oa)}");
Require(a.SequenceEqual(new byte[]{0,2,1,0x1c,0x1c}),"actual Runtime uses primitive object signature");
Require(o[^1]==0x1c&&oa[^1]==0x1c,"existing actual SetDynamic third param matches primitive object");
var reader=pm.GetBlobReader(member.Signature);
Require(reader.ReadByte()==0&&reader.ReadCompressedInteger()==2&&reader.ReadByte()==1,"actual static void two parameters");
for(int n=0;n<2;n++)
{
    Require(reader.ReadByte()==0x12,"actual member param class encoding");
    int coded=reader.ReadCompressedInteger();
    Require((coded&3)==1,"actual TypeRef class token");
    var tr=pm.GetTypeReference(MetadataTokens.TypeReferenceHandle(coded>>2));
    var name=pm.GetString(tr.Namespace)+"."+pm.GetString(tr.Name);
    Require(name=="System.Object","actual class object type");
    Console.WriteLine($"ACTUAL_FROZEN_CLASS_PARAM {n} {name} coded={coded}");
}
Require(reader.RemainingBytes==0&&!m.SequenceEqual(a),"actual ABI mismatch");
Console.WriteLine("COMPLETE_ACTUAL_FROZEN_ABI_MISMATCH");
