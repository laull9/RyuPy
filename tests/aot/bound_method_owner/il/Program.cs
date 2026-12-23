// 只读取所交付 Runtime PE 的 IL；比较关键成功路径语义操作数，忽略不同构建可重排的 metadata token。
using System.Reflection;
using System.Reflection.Emit;
using System.Runtime.Loader;

if (args.Length is < 1 or > 2 || (args.Length == 2 && args[1] is not ("--method-cache" or "--generated"))) throw new ArgumentException("需要实际 Runtime 程序集");
string path = Path.GetFullPath(args[0]);
AssemblyLoadContext.Default.Resolving += (_, name) => {
    string candidate = Path.Combine(Path.GetDirectoryName(path)!, name.Name + ".dll");
    return File.Exists(candidate) ? AssemblyLoadContext.Default.LoadFromAssemblyPath(candidate) : null;
};
var assembly = AssemblyLoadContext.Default.LoadFromAssemblyPath(path);
var ops = typeof(OpCodes).GetFields().Where(f => f.FieldType == typeof(OpCode))
    .Select(f => (OpCode)f.GetValue(null)!).ToDictionary(o => unchecked((ushort)o.Value));
var targets = new (string type, string method)[] {
    ("PyBoundMethod","Invoke"), ("PyObject","Bind"), ("PyObject","InvokeBound"),
    ("PyObject","InvokePrepared"), ("PyObject","GetInstanceAttr"), ("PyObject","SetInstanceAttr"),
    ("PyClass","Invoke"), ("PyFunction","Invoke"), ("PyOps","CallValue"), ("PyOps","CallMethod"),
    ("PyPic","CallMethodFallback"), ("PyPic","GetAttr"),
};
if (args.Length == 2 && args[1]=="--method-cache") targets = [..targets,
    ("PyPic","CallMethod0"), ("PyPic","CallMethod1"), ("PyPic","CallMethod2"), ("PyPic","CallMethod3"),
    ("PyPic","CallMethodFast"), ("PyPic","TryGetMethodEntry"), ("PyPic","MethodEntryMatches"),
    ("PyPic","PreparedFor"), ("PyPic","InvokePreparedMethod")];
bool generated = args.Length == 2 && args[1]=="--generated";
if (generated) {
    targets=assembly.GetTypes().SelectMany(t => t.GetMethods(BindingFlags.Static|BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly)
        .Select(m=>(type:t.FullName!, method:m.Name))).Distinct().OrderBy(p=>p.type,StringComparer.Ordinal).ThenBy(p=>p.method,StringComparer.Ordinal).ToArray();
    if(targets.Length==0) throw new InvalidDataException("未找到已编译方法");
}
foreach (var target in targets)
{
    Type t = assembly.GetType((generated?"":"RyuPy.Runtime.") + target.type, true)!;
    var methods = t.GetMethods(BindingFlags.Static|BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.DeclaredOnly)
        .Where(m=>m.Name==target.method).OrderBy(m=>m.ToString(), StringComparer.Ordinal).ToArray();
    if (methods.Length == 0) throw new InvalidDataException("缺少目标 "+target);
    foreach (var m in methods)
    {
        var body = m.GetMethodBody() ?? throw new InvalidDataException("无 IL");
        byte[] code=body.GetILAsByteArray()!;
        Console.WriteLine($"{t.FullName}::{m} max={body.MaxStackSize} init={body.InitLocals} locals={string.Join(',',body.LocalVariables.Select(l=>l.LocalType.ToString()))}");
        foreach (var eh in body.ExceptionHandlingClauses)
            Console.WriteLine($"EH {eh.Flags} {eh.TryOffset}:{eh.TryLength} {eh.HandlerOffset}:{eh.HandlerLength} {(eh.Flags==ExceptionHandlingClauseOptions.Clause ? eh.CatchType?.FullName : null)}");
        for (int i=0;i<code.Length;)
        {
            ushort id=code[i++]; if(id==0xFE) id=(ushort)(0xFE00|code[i++]); var op=ops[id];
            var ot=op.OperandType;
            int count=ot switch {
                OperandType.InlineNone=>0, OperandType.ShortInlineBrTarget or OperandType.ShortInlineI or OperandType.ShortInlineVar=>1,
                OperandType.InlineVar=>2, OperandType.InlineI8 or OperandType.InlineR=>8,
                OperandType.InlineSwitch=>4+4*BitConverter.ToInt32(code,i), _=>4
            };
            string operand=Convert.ToHexString(code.AsSpan(i,count));
            if(ot is OperandType.InlineField or OperandType.InlineMethod or OperandType.InlineType or OperandType.InlineTok)
            {
                var member=m.Module.ResolveMember(BitConverter.ToInt32(code,i),t.GetGenericArguments(),m.GetGenericArguments())!;
                operand=member.DeclaringType?.FullName+"::"+member;
            }
            else if(ot==OperandType.InlineString) operand=m.Module.ResolveString(BitConverter.ToInt32(code,i));
            else if(ot==OperandType.InlineSig) operand=Convert.ToHexString(m.Module.ResolveSignature(BitConverter.ToInt32(code,i)));
            Console.WriteLine($"{op.Name} {operand}"); i+=count;
        }
    }
}
