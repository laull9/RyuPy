"""旧/新实际用户PE与普通调用、传播、traceback协议的物理IL保护组。"""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv):return subprocess.check_output(argv,stderr=subprocess.PIPE)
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
              (owner=="PyObject" && name is ("Bind" or "InvokeBound" or "GetAttr" or "TryMethod1" or "TryMethod" or "TypeOf")) ||
              (owner=="PyOps" && name is ("GetItem" or "Binary" or "Unary" or "Compare" or "CallValue" or "PrepareMethod" or "IsModule" or "CaptureModuleTarget" or "CaptureMethodTarget")) ||
              (owner=="PyPic" && (name.StartsWith("Call") || name is ("Binary" or "Compare"))) ||
              (owner=="PyBuiltinMethod" && name is ("Invoke" or "SameMethod" or "IdentityHash")) ||
              (owner=="PyErrors" && name is ("PrepareRaise" or "ExceptionTraceback" or "TracebackReceive" or "EnterHandler" or "ExitHandler")) ||
              (owner=="PyTraceback" && name is ("Format" or "FormatParts" or "ReceiveException")))) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(anchor,part))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    runtime=[]
    for case in ("main","inherit","control"):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        sides=[]
        for arm,cli in (("old",old),("new",new)):
            target=out/(arm+"-"+case);run(cli,"--native","build",src,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
            if case=="control":runtime.append(norm(target/"internal/RyuPy.Runtime.dll","runtime"))
        assert sides[0]==sides[1],case
    oldrt,newrt=runtime
    keys=oldrt.keys()
    assert len(keys)>=20 and keys==newrt.keys() and all(oldrt[k]==newrt[k] for k in keys),[k for k in keys if oldrt[k]!=newrt.get(k)]
    print("三个真实用户 PE 与普通调用/传播/traceback 保护组不变",len(keys),
          hashlib.sha256(json.dumps([newrt[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
if __name__=="__main__":main()
