"""真实编译程序及内嵌 runtime 的符号化 PE 结构；普通调用/读取无变更。"""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv): return subprocess.check_output(argv,stderr=subprocess.PIPE)
def main():
    old,new,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    tool=out/"tool";tool.mkdir();base=HERE.parents[1]/"validation/foreach_pe_audit"
    shutil.copyfile(base/"PeAudit.csproj",tool/"PeAudit.csproj")
    body=(base/"Program.cs").read_text();anchor="var m=r.GetMethodDefinition(h); var b="
    assert body.count(anchor)==1
    part="""var m=r.GetMethodDefinition(h);
            var owner=r.GetString(r.GetTypeDefinition(m.GetDeclaringType()).Name);
            var name=r.GetString(m.Name);
            if(args.Length==2 && !(
                (owner=="PyObject" && name is ("Bind" or "InvokeBound" or "GetAttr" or "TryMethod1" or "TryMethod" or "MayHaveMethods"))
                || (owner=="PyOps" && name is ("ContextMethod" or "BindContext" or "CallValue"))
                || (owner=="PyPic" && name.StartsWith("Call")))) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(anchor,part))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    runtime=[]
    for case in ("controls","main","resource"):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        sides=[]
        for arm,cli in (("old",old),("new",new)):
            target=out/(arm+"-"+case);run(cli,"--native","build",src,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
            if case=="controls": runtime.append(norm(target/"internal/RyuPy.Runtime.dll","runtime"))
        assert sides[0]==sides[1],case
    a,b=runtime
    keys=[k for k in a if "PyOps::BindContext[" not in k]
    assert len(keys)>=10 and all(a[k]==b[k] for k in keys)
    key,=[k for k in b if "PyOps::BindContext[" in k]
    assert any("PyUserGetter::TryResolve[" in str(v) for _,op,v in b[key][-1] if op in ("call","callvirt"))
    print("三个真实用户 PE 不变；普通热调用/绑定与 ContextMethod 入口自身实际 IL 不变",len(keys),
        hashlib.sha256(json.dumps([b[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
if __name__=="__main__":main()
