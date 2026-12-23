"""只读真实用户 PE / Runtime，普通对象热分派和内建迭代不受新冷 next helper 影响。"""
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
              || (owner=="PyIter" && name is ("Create" or "MoveNext" or "Current" or "CreateFromObject")) ||
              (owner=="PyOps" && name is ("ContextMethod" or "IterStart" or "IterNextOk" or "IterValue" or "ExtendList" or "BuiltinNext" or "ListExtendCall")) ||
              (owner=="PyList" && name=="ExtendExact") ||
              (owner=="PyInstanceIterator" && name=="MoveNext") ||
              (owner=="PyToolIterator" && name=="TryReadItem") ||
              owner=="PyZipLongestProtocol" ||
              (owner=="PyPic" && name is ("Binary" or "Compare" or "CallMethod")))) continue;
            var b="""
    (tool/"Program.cs").write_text(body.replace(anchor,part))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def norm(path,*args):
        rows=json.loads(run("dotnet",reader,path,*args))["Methods"]
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    runtime=[]
    for case in ("control","main","resource"):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        sides=[]
        for arm,cli in (("old",old),("new",new)):
            target=out/(arm+"-"+case);run(cli,"--native","build",src,"-o",target)
            sides.append(norm(target/"internal"/(case+".dll")))
            if case=="control":runtime.append(norm(target/"internal/RyuPy.Runtime.dll","runtime"))
        assert sides[0]==sides[1],case
    a,b=runtime
    changes=("PyOps::BuiltinNext[","PyOps::ListExtendCall[","PyInstanceIterator::MoveNext[","PyToolIterator::TryReadItem[")
    keys=[k for k in a if not any(c in k for c in changes)]
    assert len(keys)>=16 and a.keys()==b.keys() and all(a[k]==b[k] for k in keys)
    for target in changes:
        key,=[k for k in b if target in k]
        expected="PyIteratorNext::TryDescriptor[" if "ListExtendCall" in target else "PyIteratorNext::TryCall["
        assert any(expected in str(v) for _,op,v in b[key][-1] if op in ("call","callvirt")),target
    print("三个真实用户 PE 不变；普通内建迭代/对象协议/私有 zip_longest 实际 IL 不变",len(keys),
          hashlib.sha256(json.dumps([b[k] for k in sorted(keys)],sort_keys=True).encode()).hexdigest())
if __name__=="__main__":main()
