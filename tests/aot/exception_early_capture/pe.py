"""实际旧/默认/实验的物理 PE：仅显式接收者判据改变，不声称性能。"""
import hashlib,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv):return subprocess.check_output(argv,stderr=subprocess.PIPE)
def main():
    old,default,early,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    tool=out/"tool";tool.mkdir();base=HERE.parents[1]/"validation/foreach_pe_audit"
    shutil.copyfile(base/"PeAudit.csproj",tool/"PeAudit.csproj")
    body=(base/"Program.cs").read_text();anchor="var m=r.GetMethodDefinition(h); var b="
    assert body.count(anchor)==1
    part="""var m=r.GetMethodDefinition(h);
            var owner=r.GetString(r.GetTypeDefinition(m.GetDeclaringType()).Name);
            var name=r.GetString(m.Name);
            if(args.Length==2 && !(
              (owner=="PyObject" && name is ("Bind" or "InvokeBound" or "GetAttr" or "TryMethod1" or "TryMethod" or "TypeOf")) ||
              (owner=="PyOps" && (name is ("GetItem" or "Binary" or "Unary" or "Compare" or "CallMethod" or "CallValue" or "PrepareMethod" or "IsModule" or "CaptureModuleTarget" or "CaptureMethodTarget" or "CaptureActualModuleTarget" or "RequiresEarlyMethodCapture" or "CallCapturedMethod"))) ||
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
    for case in ("main","shapes","control"):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        sides=[]
        for arm,cli in (("old",old),("default",default),("early",early)):
            target=out/(arm+"-"+case);run(cli,"--native","build",src,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
            if case=="control":runtime.append(norm(target/"internal/RyuPy.Runtime.dll","runtime"))
        assert sides[0]==sides[1]==sides[2],case
    a,b,c=runtime;keys=a.keys()
    assert len(keys)>=25 and keys==b.keys()==c.keys() and a==b, [k for k in keys if a[k]!=b.get(k)]
    target,=[k for k in keys if "PyOps::RequiresEarlyMethodCapture[" in k]
    assert [k for k in keys if b[k]!=c[k]]==[target]
    assert any("PyBaseException" in str(arg) for _,op,arg in c[target][-1] if op=="isinst")
    assert any("get_ForeignObject" in str(arg) for _,op,arg in c[target][-1] if op in ("call","callvirt"))
    print("三真实用户 PE 不变，默认物理保护组全部不变；显式仅 RequiresEarlyMethodCapture 改变",len(keys),
          hashlib.sha256(json.dumps([a[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
if __name__=="__main__":main()
