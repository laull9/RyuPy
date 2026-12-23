"""实际PE验证：Runtime末端mixed相等冷分派不得修改实际普通和混合比较生成PE。"""
import json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv):return subprocess.check_output(argv,stderr=subprocess.PIPE)
def main():
    old,new,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    tool=out/"tool";tool.mkdir();base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    # Reuse the actual PE decoder; opt-in filter only limits which runtime methods
    # are decoded (the same original decoder, not source shape or fake IL).
    audit=tool/"Program.cs";code=audit.read_text()
    anchor="var m=r.GetMethodDefinition(h); var b=m.RelativeVirtualAddress==0?null:pe.GetMethodBody(m.RelativeVirtualAddress);"
    replacement='var m=r.GetMethodDefinition(h); if(args.Length>1 && !args.Skip(1).Any(s=>names.Entity(h).StartsWith(s+"[",StringComparison.Ordinal))) continue; var b=m.RelativeVirtualAddress==0?null:pe.GetMethodBody(m.RelativeVirtualAddress);'
    assert code.count(anchor)==1;audit.write_text(code.replace(anchor,replacement))
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def read(cli,case,tag):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        target=out/(tag+"-"+case);run(cli,"--native","build",src,"-o",target)
        return json.loads(run("dotnet",reader,target/"internal"/(case+".dll")))["Methods"]
    def norm(rows):
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    for case in ("control","mixed","mixed_nested","mixed_values"):
        a,b=[read(cli,case,tag) for cli,tag in ((old,"old"),(new,"new"))]
        assert norm(a)==norm(b),f"{case}: 真实生成业务PE应保持原有比较ABI"
        print("GENERATED_PE_IDENTICAL",case,len(a),flush=True)
    roots=("PyHash::EqualCore","PyHash::HashCore","PyHash::GeneralEqual","PyOps::Compare","PyOps::CompareValue","PySet::SetEquals","PyFrozenSet::SetEquals")
    runtime=[]
    for tag in ("old","new"):
        p=out/(tag+"-mixed")/"internal"/"RyuPy.Runtime.dll"
        assert p.is_file() and p.read_bytes()[:2]==b"MZ",p
        rows=json.loads(run("dotnet",reader,p,*("RyuPy.Runtime."+x for x in roots)))["Methods"]
        assert all(any("RyuPy.Runtime."+x+"[" in r["Name"] for r in rows) for x in roots),(tag,[r["Name"] for r in rows])
        runtime.append(rows)
    old_rows,new_rows=runtime
    assert norm(r for r in old_rows if "::GeneralEqual[" not in r["Name"])==norm(r for r in new_rows if "::GeneralEqual[" not in r["Name"]), "实际Runtime精确Hash/Equal与同类SetEquals物理IL必须不变"
    for rows in runtime:
        row,=[r for r in rows if "::GeneralEqual[" in r["Name"]]
        il=row["IL"]
        for typ in ("PySet", "PyFrozenSet"):
            calls=[j for j,i in enumerate(il) if i["Op"] in ("call","callvirt") and "RyuPy.Runtime."+typ+"::SetEquals[" in str(i["Arg"])]
            assert len(calls)==1,(typ,calls)
            j=calls[0];tail=il[j+1:j+2]
            assert tail and tail[0]["Op"]=="ret",(typ,[i for i in il[j-4:j+4]])
            print("ACTUAL_SAME_TYPE_SET_EQUALS_DIRECT_RETURN",typ,[(i["Offset"],i["Op"],i["Arg"]) for i in il[j-2:j+2]],flush=True)
    print("ACTUAL_RUNTIME_EQ_HASH_FAST_IL_IDENTICAL; SAME_TYPE_SET_EQUALS_STILL_DIRECT",flush=True)
if __name__=="__main__":main()
