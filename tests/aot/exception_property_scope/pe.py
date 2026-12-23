"""实际PE验证：普通热点物理等同、真实编译accessor签名的Legacy V1来源和静态delegate形态。"""
import json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def run(*argv):return subprocess.check_output(argv,stderr=subprocess.PIPE)
def main():
    old,new,out=map(lambda p:Path(p).resolve(),sys.argv[1:]);out.mkdir(parents=True)
    tool=out/"tool";tool.mkdir();base=HERE.parents[1]/"validation/foreach_pe_audit"
    for f in ("PeAudit.csproj","Program.cs"):shutil.copyfile(base/f,tool/f)
    run("dotnet","build",tool/"PeAudit.csproj","-c","Release","-o",tool/"bin-audit")
    reader=tool/"bin-audit/PeAudit.dll"
    def read(cli,case,tag):
        src=out/(case+".py");shutil.copyfile(HERE/src.name,src)
        target=out/(tag+"-"+case);run(cli,"--native","build",src,"-o",target)
        return json.loads(run("dotnet",reader,target/"internal"/(case+".dll")))["Methods"]
    def norm(rows):
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    control_old,control_new=[read(cli,"control",tag) for cli,tag in ((old,"old"),(new,"new"))]
    assert norm(control_old)==norm(control_new),"普通property/exception method实际物理PE必须不变"
    a,b=[read(cli,"main",tag) for cli,tag in ((old,"old"),(new,"new"))]
    assert norm(a)==norm(b),"Runtime冷修复不修改生成业务PE"
    def call(i,name):return i["Op"]=="call" and name in str(i["Arg"])
    definitions=[]
    for m in b:
        il=m["IL"]
        if any(call(i,"FunctionDefinitionWithSource[") for i in il):
            print(m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in il],flush=True)
        for j,i in enumerate(il):
            if not call(i,"PyOps::FunctionDefinitionWithSource[") or j<4:continue
            sig,name,line,src=il[j-4:j]
            if name["Op"]=="ldstr" and name["Arg"]=="Details.status":
                assert sig["Op"]=="ldsfld" and src["Op"]=="ldsfld" and line["Op"].startswith("ldc.i"),(sig,name,line,src)
                definitions.append((sig["Arg"],src["Arg"],i["Offset"]))
    assert len(definitions)==3 and len({x[0] for x in definitions})==3 and len({x[1] for x in definitions})==1,definitions
    source=definitions[0][1]
    sources=[(m,j) for m in b for j,i in enumerate(m["IL"]) if call(i,"PyTraceback::CreateLegacyCodeSourceV1[") and j+1<len(m["IL"]) and m["IL"][j+1]["Op"]=="stsfld" and m["IL"][j+1]["Arg"]==source]
    assert len(sources)==1,sources
    constructors=[]
    for m in b:
        il=m["IL"]
        for j,i in enumerate(il):
            if i["Op"]!="ldsfld" or i["Arg"] not in {x[0] for x in definitions}:continue
            tail=il[j+1:j+5]
            if len(tail)<4 or tail[0]["Op"]!="ldnull" or tail[1]["Op"]!="ldftn" or tail[2]["Op"]!="newobj" or "PyCall::.ctor" not in str(tail[2]["Arg"]):continue
            ctor=[v for v in il[j+4:j+50] if v["Op"]=="newobj" and "PyFunction::.ctor" in str(v["Arg"])]
            assert ctor,tail
            constructors.append((i["Arg"],i["Offset"],tail[1]["Arg"],ctor[0]["Offset"]))
    assert len(constructors)==3 and {x[0] for x in constructors}=={x[0] for x in definitions},constructors
    print("实际三个独立accessor签名同Legacy V1源、实际PyCall静态目标null与PyFunction物理构造",definitions,constructors,"；普通与异常fixture生成PE全部不变",flush=True)
if __name__=="__main__":main()
