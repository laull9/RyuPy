using System.Reflection;
using System.Reflection.Emit;
using System.Reflection.Metadata;
using System.Reflection.Metadata.Ecma335;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using System.Security.Cryptography;
using System.Buffers.Binary;

if(args.Length!=2) throw new ArgumentException("usage: AuditPE input.dll summary.json");
using var pe=new PEReader(File.OpenRead(args[0]));
if(!pe.HasMetadata) throw new InvalidDataException("not a CLR assembly");
var md=pe.GetMetadataReader();
var opcodes=typeof(OpCodes).GetFields(BindingFlags.Public|BindingFlags.Static)
    .Where(f=>f.FieldType==typeof(OpCode)).Select(f=>(OpCode)f.GetValue(null)!)
    .GroupBy(op=>unchecked((ushort)op.Value)).ToDictionary(g=>g.Key,g=>g.First());
string Name(EntityHandle h)
{
    switch(h.Kind)
    {
        case HandleKind.TypeReference:
            var tr=md.GetTypeReference((TypeReferenceHandle)h);
            return md.GetString(tr.Namespace)+"."+md.GetString(tr.Name);
        case HandleKind.TypeDefinition:
            var td=md.GetTypeDefinition((TypeDefinitionHandle)h);
            return md.GetString(td.Namespace)+"."+md.GetString(td.Name);
        case HandleKind.TypeSpecification:
            return "TypeSpec:"+Convert.ToHexString(md.GetBlobBytes(md.GetTypeSpecification((TypeSpecificationHandle)h).Signature));
        case HandleKind.MethodDefinition:
            var method=md.GetMethodDefinition((MethodDefinitionHandle)h);
            return Name(method.GetDeclaringType())+"::"+md.GetString(method.Name);
        case HandleKind.MemberReference:
            var member=md.GetMemberReference((MemberReferenceHandle)h);
            return Name(member.Parent)+"::"+md.GetString(member.Name);
        case HandleKind.MethodSpecification:
            var ms=md.GetMethodSpecification((MethodSpecificationHandle)h);
            return Name(ms.Method)+"<spec:"+Convert.ToHexString(md.GetBlobBytes(ms.Signature))+">";
        case HandleKind.FieldDefinition:
            return "Field:"+md.GetString(md.GetFieldDefinition((FieldDefinitionHandle)h).Name);
        default:return h.Kind.ToString()+":"+MetadataTokens.GetToken(h).ToString("X8");
    }
}
var records=new List<object>();
var fields=new Dictionary<string,object>();
var references=new Dictionary<string,Dictionary<string,int>>();
var initializer=new List<object>();
var packedCalls=new List<object>();
var packedSignatures=new HashSet<string>();
var runtimeSignatures=new List<string>();
var dispatchCalls=new List<object>();
foreach(var th in md.TypeDefinitions){var td=md.GetTypeDefinition(th);string owner=md.GetString(td.Namespace)+"."+md.GetString(td.Name);foreach(var fh in td.GetFields()){var f=md.GetFieldDefinition(fh);var n=md.GetString(f.Name);if(n.StartsWith("__lit_",StringComparison.Ordinal)||n=="__packed_literal_pool_v1"){fields.Add(n,new{owner,private_static=(f.Attributes&FieldAttributes.FieldAccessMask)==FieldAttributes.Private&&(f.Attributes&FieldAttributes.Static)!=0,signature=Convert.ToHexString(md.GetBlobBytes(f.Signature))});}}foreach(var mh in td.GetMethods()){var m=md.GetMethodDefinition(mh);if(owner=="RyuPy.Runtime.PyOps"&&md.GetString(m.Name)=="MakePackedLiteralTuple")runtimeSignatures.Add(Convert.ToHexString(md.GetBlobBytes(m.Signature)));}}
int boxes=0,boxHelpers=0,arrays=0,allInstructions=0;
{
    foreach(var h in md.MethodDefinitions)
    {
        var m=md.GetMethodDefinition(h);
        if(m.RelativeVirtualAddress==0) continue;
        var body=pe.GetMethodBody(m.RelativeVirtualAddress);
        var il=body.GetILBytes()??throw new InvalidDataException("no IL bytes for RVA");
        var name=md.GetString(m.Name);
        var type=Name(m.GetDeclaringType());int token=MetadataTokens.GetToken(h);
        int p=0,n=0,boxI64=0,boxHelper=0,newObjectArray=0;
        var previous=new Queue<(string op,string target,string operand)>();
        while(p<il.Length)
        {
            int at=p;ushort code=il[p++];
            if(code==0xfe)
            {
                if(p>=il.Length)throw new InvalidDataException("truncated opcode");
                code=(ushort)(0xfe00|il[p++]);
            }
            if(!opcodes.TryGetValue(code,out var op))throw new InvalidDataException($"unknown opcode: {code:X}");
            int sz;bool entity=false;
            switch(op.OperandType)
            {
                case OperandType.InlineNone: sz=0;break;
                case OperandType.ShortInlineI: case OperandType.ShortInlineBrTarget: case OperandType.ShortInlineVar: sz=1;break;
                case OperandType.InlineVar:sz=2;break;
                case OperandType.InlineBrTarget:case OperandType.InlineI:case OperandType.ShortInlineR:
                case OperandType.InlineString:case OperandType.InlineSig:sz=4;break;
                case OperandType.InlineField:case OperandType.InlineMethod:case OperandType.InlineTok:case OperandType.InlineType:
                    sz=4;entity=true;break;
                case OperandType.InlineI8:case OperandType.InlineR:sz=8;break;
                case OperandType.InlineSwitch:
                    if(il.Length-p<4)throw new InvalidDataException("truncated switch");
                    int count=BinaryPrimitives.ReadInt32LittleEndian(il.AsSpan(p,4));
                    if(count<0||count>(il.Length-p-4)/4)throw new InvalidDataException("invalid switch");
                    sz=4+count*4;break;
                default:throw new InvalidDataException($"unsupported operand type {op.OperandType}");
            }
            if(sz>il.Length-p)throw new InvalidDataException("truncated operand");
            string operand=Convert.ToHexString(il.AsSpan(p,sz));
            string target=entity?Name(MetadataTokens.EntityHandle(BinaryPrimitives.ReadInt32LittleEndian(il.AsSpan(p,4)))):"";
            string opname=op.Name??throw new InvalidDataException("missing opcode name");
            if(name=="__init_literals")initializer.Add(new{at,op=opname,operand,target});
            if(opname=="call"||opname=="callvirt"){
                if(target.StartsWith("RyuPy.Runtime.PyPic::",StringComparison.Ordinal)||target.Contains("::CallCapturedMethod",StringComparison.Ordinal)||target.Contains("::PicCaptured",StringComparison.Ordinal)||target.StartsWith("RyuPy.Runtime.PyOps::Compare",StringComparison.Ordinal)||target=="RyuPy.Runtime.PyOps::Binary"||target=="RyuPy.Runtime.PyOps::Unary"||target=="RyuPy.Runtime.PyOps::Truthy")dispatchCalls.Add(new{method=name,type,offset=at,target,op=opname});
            }
            if(target.StartsWith("Field:__lit_",StringComparison.Ordinal)||target=="Field:__packed_literal_pool_v1")
            {
                string field=target[6..];
                if(!references.TryGetValue(field,out var counts)){counts=new();references[field]=counts;}
                string key=name+"|"+opname;
                counts[key]=counts.GetValueOrDefault(key)+1;
            }
            if(target=="RyuPy.Runtime.PyOps::MakePackedLiteralTuple")
            {
                if(opname!="call"||previous.Count!=2)throw new InvalidDataException("unexpected packed helper dispatch");
                var prev=previous.ToArray();
                if(prev[0].op!="ldsfld"||prev[0].target!="Field:__packed_literal_pool_v1"||prev[1].op!="ldstr")
                    throw new InvalidDataException("unexpected packed helper inputs");
                int stringToken=BinaryPrimitives.ReadInt32LittleEndian(Convert.FromHexString(prev[1].operand));
                if((stringToken&unchecked((int)0xff000000))!=0x70000000)throw new InvalidDataException("not a user-string token");
                var data=md.GetUserString(MetadataTokens.UserStringHandle(stringToken&0x00ffffff));
                packedCalls.Add(new {method=name,type,offset=at,units=data.Select(c=>(int)c).ToArray()});
                var handle=MetadataTokens.EntityHandle(BinaryPrimitives.ReadInt32LittleEndian(il.AsSpan(p,4)));
                if(handle.Kind!=HandleKind.MemberReference)throw new InvalidDataException("packed helper is not actual MemberRef");
                packedSignatures.Add(Convert.ToHexString(md.GetBlobBytes(md.GetMemberReference((MemberReferenceHandle)handle).Signature)));
            }
            if(previous.Count==2)previous.Dequeue();
            previous.Enqueue((opname,target,operand));
            if(op.Value==OpCodes.Box.Value&&target=="System.Int64")boxI64++;
            if((op.Value==OpCodes.Call.Value||op.Value==OpCodes.Callvirt.Value)&&target=="RyuPy.Runtime.PyOps::BoxInt")boxHelper++;
            if(op.Value==OpCodes.Newarr.Value&&target=="System.Object")newObjectArray++;
            p+=sz;n++;
        }
        if(p!=il.Length)throw new InvalidDataException("method was not fully read");
        boxes+=boxI64;boxHelpers+=boxHelper;arrays+=newObjectArray;allInstructions+=n;
        records.Add(new {token=token.ToString("X8"),type,name,il_bytes=il.Length,eh=body.ExceptionRegions.Length,
            instructions=n,box_i64=boxI64,box_int_helper=boxHelper,new_object_array=newObjectArray});
    }
}
File.WriteAllText(args[1],JsonSerializer.Serialize(new{
    assembly_sha256=Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(args[0]))).ToLowerInvariant(),
    pe_file_bytes=new FileInfo(args[0]).Length,field_definitions=md.FieldDefinitions.Count,
    literal_static_fields=md.FieldDefinitions.Count(h=>md.GetString(md.GetFieldDefinition(h).Name).StartsWith("__lit_",StringComparison.Ordinal)),
    fields,references,initializer,packed_calls=packedCalls,packed_member_signatures=packedSignatures.ToArray(),runtime_method_signatures=runtimeSignatures,
    dispatch_calls=dispatchCalls,methods=records,box_i64_sites=boxes,box_int_helper_sites=boxHelpers,new_object_array_sites=arrays,instructions=allInstructions
}));
