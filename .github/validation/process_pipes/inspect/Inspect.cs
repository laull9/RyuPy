// 只读静态 PE 证据。解析 IL 指令与 MethodRef 身份，不用程序集加载或字节子串作证明。
using System.Buffers.Binary;
using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Security.Cryptography;

static class Checks
{
    static readonly Dictionary<short, OpCode> Codes = typeof(OpCodes).GetFields(BindingFlags.Static|BindingFlags.Public)
        .Where(f=>f.FieldType==typeof(OpCode)).Select(f=>(OpCode)f.GetValue(null)!).ToDictionary(op=>op.Value);
    static void Need(bool ok,string why) { if(!ok) throw new InvalidDataException(why); }
    record struct Row(int At, OpCode Op, int Operand);
    static List<Row> Decode(byte[] bytes)
    {
        List<Row> list=[];
        for(int i=0; i<bytes.Length;)
        {
            int at=i;
            short index=bytes[i++];
            if(index==254) index=unchecked((short)(0xfe00|bytes[i++]));
            var op=Codes[index];
            int n=op.OperandType switch
            {
                OperandType.InlineNone=>0,
                OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar=>1,
                OperandType.InlineVar=>2,
                OperandType.InlineR or OperandType.InlineI8=>8,
                OperandType.InlineSwitch=>checked(4+4*BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i))),
                _=>4,
            };
            Need(n>=0 && n<=bytes.Length-i,"IL operand");
            int value=n==4 ? BinaryPrimitives.ReadInt32LittleEndian(bytes.AsSpan(i)) : n==1 ? (sbyte)bytes[i] : 0;
            list.Add(new(at,op,value)); i+=n;
        }
        return list;
    }

    static string Target(MetadataReader r, Row row, string? signature=null)
    {
        Need(row.Op==OpCodes.Call,"direct call");
        var token=MetadataTokens.EntityHandle(row.Operand);
        if(token.Kind!=HandleKind.MemberReference) return "";
        var m=r.GetMemberReference((MemberReferenceHandle)token);
        if(m.Parent.Kind!=HandleKind.TypeReference) return "";
        var ty=r.GetTypeReference((TypeReferenceHandle)m.Parent);
        if(ty.ResolutionScope.Kind!=HandleKind.AssemblyReference) return "";
        var ar=r.GetAssemblyReference((AssemblyReferenceHandle)ty.ResolutionScope);
        if(signature!=null) Need(Convert.ToHexString(r.GetBlobBytes(m.Signature))==signature,"call signature");
        if(r.GetString(ar.Name)=="RyuPy.Runtime") Need(ar.Version==new Version(1,0,0,0)
            && r.GetBlobBytes(ar.PublicKeyOrToken).Length==0,"runtime ABI");
        return r.GetString(ar.Name)+":"+r.GetString(ty.Namespace)+"."+r.GetString(ty.Name)+"."+r.GetString(m.Name);
    }

    public static int Main(string[] args)
    {
        try { return Read(args); }
        catch(InvalidDataException e) { Console.Error.WriteLine(e.Message); return 2; }
    }

    static int Read(string[] args)
    {
        string role=args[0],file=args[1];
        byte[] bytes=File.ReadAllBytes(file);
        if (args.Length==4 && args[3]=="bad-name")
        {
            var symbol=System.Text.Encoding.UTF8.GetBytes((args[2]=="full"?"Initialize":"InitializeCompiledBase")+"ProcessPipesV1"+(char)0);
            int offset=bytes.AsSpan().IndexOf(symbol);
            Need(offset>0,"mutation not located");
            bytes[offset]=(byte)'X'; // 只改内存镜像；必须由实际 MethodRef 名字检查拒绝。
        }
        using var pe=new PEReader(new MemoryStream(bytes));
        var r=pe.GetMetadataReader();
        bool host=role=="owner";
        Need(host||role=="guest"||role=="old","role");
        Need(r.GetString(r.GetAssemblyDefinition().Name)==(host?"Owner":"Guest"),"assembly");
        string[] refs=r.AssemblyReferences.Select(x=>r.GetString(r.GetAssemblyReference(x).Name)).ToArray();
        Need(refs.Count(x=>x=="RyuPy.Runtime")==1 && !refs.Contains("RyuPy.CPython"),"refs");
        var entry=MetadataTokens.EntityHandle(pe.PEHeaders.CorHeader!.EntryPointTokenOrRelativeVirtualAddress);
        var main=r.GetMethodDefinition((MethodDefinitionHandle)entry);
        var owner=r.GetTypeDefinition(main.GetDeclaringType());
        Need(r.GetString(owner.Namespace)==(host?"":"RyuPy.Generated") &&
            r.GetString(owner.Name)==(host?"Owner":"Module") && r.GetString(main.Name)=="Main"
            && (main.Attributes&MethodAttributes.Static)!=0,"entry");
        Need(Convert.ToHexString(r.GetBlobBytes(main.Signature))=="0001081D0E","int Main(string[])");
        if(host)
        {
            var calls=new List<string>();
            foreach(var h in r.MethodDefinitions)
            {
                var method=r.GetMethodDefinition(h);
                if(method.RelativeVirtualAddress==0) continue;
                foreach(var inst in Decode(pe.GetMethodBody(method.RelativeVirtualAddress).GetILBytes()!))
                    if(inst.Op==OpCodes.Call) calls.Add(Target(r,inst));
            }
            Need(calls.Count(x=>x=="RyuPy.Runtime:RyuPy.Runtime.PyProcessPipeHostV1.RunLinuxX64Cp31213")==1,"host grant");
            Need(calls.Count(x=>x=="Guest:RyuPy.Generated.Module.Main")==1,"host guest");
        }
        else
        {
            var b=pe.GetMethodBody(main.RelativeVirtualAddress);
            var il=Decode(b.GetILBytes()!);
            Need(il.Count==23 && il[3].Op==OpCodes.Ldarg_0 && il[22].Op==OpCodes.Ret,"shape");
            string init=Target(r,il[4],"0002010E1D0E");
            string exit=Target(r,il[21],"00010808");
            string suffix=role=="guest"?"ProcessPipesV1":"";
            Need(init=="RyuPy.Runtime:RyuPy.Runtime.PySystem.Initialize"+(args[2]=="full"?"":"CompiledBase")+suffix,"wrong init "+init);
            Need(exit=="RyuPy.Runtime:RyuPy.Runtime.Builtins.Finish"+(role=="guest"?suffix:"Exit"),"wrong exit "+exit);
            Need(b.LocalVariablesInitialized && b.ExceptionRegions.Length==3,"EH");
            int j=0;
            foreach(var eh in b.ExceptionRegions)
            {
                int pos=new[]{9,12,16}[j], end=new[]{12,16,20}[j++];
                Need(eh.Kind==ExceptionRegionKind.Catch && eh.TryOffset==il[2].At &&
                    eh.TryOffset+eh.TryLength==il[9].At && eh.HandlerOffset==il[pos].At &&
                    eh.HandlerOffset+eh.HandlerLength==il[end].At,"EH position");
            }
            foreach(int i in new[]{8,11,15,19}) Need((il[i].Op==OpCodes.Leave||il[i].Op==OpCodes.Leave_S)
                && il[i+1].At+il[i].Operand==il[20].At,"leave");
            Console.WriteLine($"{role} {init} {exit} EH=3 leaves=4");
        }
        Console.WriteLine($"{role} {Convert.ToHexString(SHA256.HashData(bytes))}");
        return 0;
    }
}
