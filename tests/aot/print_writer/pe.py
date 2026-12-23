"""解码真实 CLI 产物及其随附 Runtime。只为节约内存预筛类型/方法，不改原有 PE 解码。"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent

def run(*cmd):
    return subprocess.run(cmd,check=True,capture_output=True).stdout

def main():
    old,new,work=(Path(i).resolve() for i in sys.argv[1:])
    source=work/"main.py";work.mkdir(parents=True)
    shutil.copyfile(HERE/"typed.py",source)
    tool=work/"reader";tool.mkdir()
    base=HERE.parents[1]/"validation/foreach_pe_audit"
    shutil.copyfile(base/"PeAudit.csproj",tool/"PeAudit.csproj")
    body=(base/"Program.cs").read_text()
    key="var m=r.GetMethodDefinition(h); var b="
    assert body.count(key)==1
    selected="""var m=r.GetMethodDefinition(h);
            var owner=r.GetString(r.GetTypeDefinition(m.GetDeclaringType()).Name);
            var n=r.GetString(m.Name);
            if(args.Length==2 && !(
                (owner=="Builtins" && n is ("WriteObject" or "WriteI64" or "WriteF64" or "WriteBool" or "WriteStr" or "WriteSep" or "WriteNewline" or "PrintTarget")) ||
                (owner=="PySystem" && n is ("Write" or "WriteStdout" or "WritePrintedObject")) ||
                (owner=="PyStandardStream" && n=="Write") || (owner=="PyOps" && n=="BuiltinPrint"))) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(key,selected))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]: [r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],
                                 [(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    values=[]
    for arm,cli in (("old",old),("new",new)):
        target=work/arm
        run(cli,"--native","build",source,"-o",target)
        values.append([norm(target/"internal/main.dll"),norm(target/"internal/RyuPy.Runtime.dll","runtime")])
    (a,ar),(b,br)=values
    assert a==b
    paths=[n for n in ar if "::WriteObject[" not in n and "::BuiltinPrint[" not in n]
    assert len(paths)==16,[len(paths),paths]
    assert all(ar[k]==br[k] for k in paths)
    def calls(methods,method):
        return [str(v) for k,row in methods.items() if method in k for _,op,v in row[-1] if op in ("call","callvirt")]
    actual=calls(b,"::m0_emit[")
    assert sum("Builtins::WriteObject[" in c for c in actual)==4 and any("Builtins::PrintTarget[" in c for c in actual),actual
    assert sum("PySystem::WritePrintedObject[" in c for c in calls(br,"Builtins::WriteObject["))==2
    assert any("PySystem::WritePrintedObject[" in c for c in calls(br,"PyOps::BuiltinPrint["))
    digest=hashlib.sha256(json.dumps([br[k] for k in sorted(paths)],sort_keys=True).encode()).hexdigest()
    print("真实用户 PE 指令不变；此例 ABI 仍为 4 次 WriteObject；16 个普通 Runtime 输出方法指令不变",digest)
if __name__=="__main__": main()
