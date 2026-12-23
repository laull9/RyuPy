"""当前 GetItem 内建快路逐指令保留；只有末尾 cold fallback 的方法引用可变化。"""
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
              (owner=="PyObject" && name is ("Bind" or "InvokeBound" or "GetAttr" or "TryMethod1" or "TryMethod")) ||
              (owner=="PyOps" && name is ("GetItem" or "GetString")) ||
              (owner=="PyList" && name.StartsWith("GetItem")) ||
              (owner=="PyTuple" && name.StartsWith("GetItem")) ||
              (owner=="PyDict" && name is ("Get" or "TryGet")) ||
              (owner=="PyIter" && name is ("Create" or "CreateFromObject" or "MoveNext")) ||
              owner=="PyZipLongestProtocol" || owner=="PyBisect")) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(anchor,part))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    runtime=[]
    for case in ("control","main","ordered"):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        sides=[]
        for arm,cli in (("old",old),("new",new)):
            target=out/(arm+"-"+case);run(cli,"--native","build",src,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
            if case=="control":runtime.append(norm(target/"internal/RyuPy.Runtime.dll","runtime"))
        assert sides[0]==sides[1],case
    oldrt,newrt=runtime
    target,=[k for k in oldrt if "PyOps::GetItem[" in k]
    keys=[k for k in oldrt if k!=target]
    assert len(keys)>=15 and oldrt.keys()==newrt.keys() and all(oldrt[k]==newrt[k] for k in keys)
    oldbody,newbody=oldrt[target],newrt[target]
    replacement="RyuPy.Runtime.PyOps::TrySubscriptionSpecial["
    leaf="RyuPy.Runtime.PyObject::TryMethod1["
    ins=[(offset,op,v.replace(replacement,leaf) if op=="call" and isinstance(v,str) else v) for offset,op,v in newbody[-1]]
    assert sum(replacement in str(v) for _,op,v in newbody[-1])==1
    assert oldbody==newbody[:-1]+[ins]
    print("真实 GetItem 仅末尾 fallback 的方法引用变更，内建路径每条 IL 指令及签名均保持")
    print("三个实际用户 PE 与普通容器、私有 indexed/iter 路径不变",len(keys),
          hashlib.sha256(json.dumps([newrt[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
if __name__=="__main__":main()
