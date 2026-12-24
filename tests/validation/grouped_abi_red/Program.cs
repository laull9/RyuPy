using System.Reflection;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;
using System.Text.Json;
static Dictionary<string,(int Flags,string Sig)> Read(string path){
    using var stream=File.OpenRead(path);using var pe=new PEReader(stream);var r=pe.GetMetadataReader();
    var type=r.TypeDefinitions.Select(r.GetTypeDefinition).Single(t=>r.GetString(t.Namespace)=="RyuPy.Runtime"&&r.GetString(t.Name)=="PySystem");
    var result=new Dictionary<string,(int,string)>(StringComparer.Ordinal);
    foreach(var mh in type.GetMethods()){
        var m=r.GetMethodDefinition(mh);var name=r.GetString(m.Name);
        if((m.Attributes&MethodAttributes.MemberAccessMask)!=MethodAttributes.Public||
            !(name.StartsWith("Initialize",StringComparison.Ordinal)||name.StartsWith("RegisterClosedNative",StringComparison.Ordinal)||name.StartsWith("FinishClosedNative",StringComparison.Ordinal)))continue;
        var flags=(int)m.Attributes;var sig=Convert.ToHexString(r.GetBlobBytes(m.Signature)).ToLowerInvariant();
        if(!result.TryAdd(name,(flags,sig)))throw new Exception("unexpected overload "+name);
        Console.WriteLine("ACTUAL_PUBLIC_METHODDEF "+Path.GetFileName(Path.GetDirectoryName(path))+" "+name+" "+flags+" "+sig);
    }
    Console.WriteLine("ABI_RUNTIME_SHA "+path+" "+Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(path))).ToLowerInvariant());
    return result;
}
var old=Read(args[0]);var current=Read(args[1]);
var oldNames=new[]{"Initialize","InitializeClosedNativeCore","InitializeCompiledBase","RegisterClosedNativeMath","FinishClosedNativeRegistration"};
if(!old.Keys.Order().SequenceEqual(oldNames.Order()))throw new Exception("unexpected old ABI set");
foreach(var n in oldNames)if(current[n]!=old[n])throw new Exception("old signature changed "+n);
if(old["Initialize"]!=(150,"0002010e1d0e")||old["InitializeClosedNativeCore"]!=old["Initialize"]||old["InitializeCompiledBase"]!=old["Initialize"]||old["RegisterClosedNativeMath"]!=(150,"000001")||old["FinishClosedNativeRegistration"]!=(150,"000001"))throw new Exception("old exact signatures differ");
var groupNames=new[]{"Math","RegexTextWrap","Collections","Types","Functools","ContextTyping","Future","DateTime","String","Warnings","Os"}.Select(n=>"RegisterClosedNativePlan"+n).ToArray();
var extra=groupNames.Concat(new[]{"InitializeClosedNativeCorePlan","FinishClosedNativeRegistrationPlan"}).ToArray();
if(!current.Keys.Except(old.Keys).Order().SequenceEqual(extra.Order()))throw new Exception("unexpected new ABI set");
foreach(var n in groupNames)if(current[n]!=(150,"000001"))throw new Exception("group signature "+n);
if(current["InitializeClosedNativeCorePlan"]!=old["Initialize"]||current["FinishClosedNativeRegistrationPlan"]!=(150,"00010108"))throw new Exception("new init/finish signature");
Console.WriteLine("ACTUAL_LEGACY_PUBLIC_ABI_PRESERVED_EXACT_5_NEW_13");
