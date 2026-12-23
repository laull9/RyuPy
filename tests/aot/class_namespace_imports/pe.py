"""解码真实PE，核实导入后写类namespace及终结/guard后实际公开owner。"""
import json,re,shutil,subprocess,sys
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
        src=out/(case+".py");shutil.copyfile(HERE/case/"main.py",src)
        target=out/(tag+"-"+case);run(cli,"--native","build",src,"-o",target)
        return json.loads(run("dotnet",reader,target/"internal"/(case+".dll")))["Methods"]
    def norm(rows):
        return {r["Name"]:[r["Signature"],r["MaxStack"],r["InitLocals"],r["Locals"],r["EH"],[(i["Offset"],i["Op"],i["Arg"]) for i in r["IL"]]] for r in rows}
    assert norm(read(old,"safe_control","old"))==norm(read(new,"safe_control","new")),"已有模块/函数导入与普通类物理PE不变"
    rows=read(new,"publication","new")
    def is_call(i,s):return i["Op"]=="call" and s in str(i["Arg"])
    hits=[(m,j) for m in rows for j,i in enumerate(m["IL"]) if is_call(i,"::FinalizeOrdinaryClass[")]
    assert len(hits)==1,hits
    m,finish=hits[0];il=m["IL"]
    print([(i["Offset"],i["Op"],i["Arg"]) for i in il],flush=True)
    def slot(ins,prefix):
        op=ins["Op"]
        if op.startswith(prefix+".") and op[-1].isdigit():return int(op[-1])
        return ins["Arg"] if op in (prefix,prefix+".s") else None
    owner=slot(il[finish-1],"ldloc");assert owner is not None
    imports=[j for j,i in enumerate(il) if is_call(i,"PyModules::Import[")]
    assert len(imports)==1 and imports[0]<finish and il[imports[0]-1]["Op"]=="ldstr" and il[imports[0]-1]["Arg"]=="math",imports
    writes=[j for j,i in enumerate(il) if any(is_call(i,f"{target}::SetAttr[") for target in ("PyOps","PyPic")) and any(x["Op"]=="ldstr" and x["Arg"]=="local" for x in il[max(0,j-8):j])]
    assert len(writes)==1 and imports[0]<writes[0]<finish,writes
    guards=[j for j,i in enumerate(il) if is_call(i,"PyModuleInstances::ClassCellGuard[")]
    assert len(guards)==1 and finish<guards[0] and slot(il[guards[0]-1],"ldloc")==owner,guards
    stores=[(j,i) for j,i in enumerate(il) if i["Op"]=="stsfld" and re.search(r"__mv\d+_Owner:",str(i["Arg"]))]
    oldstores=[(j,i) for j,i in stores if j<guards[0]]
    published=[(j,i) for j,i in stores if j>guards[0]]
    assert len(oldstores)==len(published)==1 and oldstores[0][1]["Arg"]==published[0][1]["Arg"] and il[oldstores[0][0]-1]["Op"]=="ldnull",stores
    field=published[0][1]["Arg"]
    assert any(is_call(i,"PyErrors::LoadName[") and j>=2 and r["IL"][j-1]["Arg"]=="Owner" and r["IL"][j-2]["Op"]=="ldsfld" and r["IL"][j-2]["Arg"]==field for r in rows for j,i in enumerate(r["IL"]))
    internal=[(j,i) for j,i in enumerate(il) if guards[0]<j<published[0][0] and i["Op"]=="stsfld" and "__class_" in str(i["Arg"]) and slot(il[j-1],"ldloc")==owner]
    assert len(internal)==1 and all(i["Arg"] not in [x["Arg"] for x in il[:guards[0]] if x["Op"]=="stsfld"] for _,i in internal),internal
    producer=il[published[0][0]-1]
    assert slot(producer,"ldloc")==owner or producer["Op"]=="ldsfld" and producer["Arg"]==internal[0][1]["Arg"],producer
    print("实际PE：ImportModule",il[imports[0]]["Offset"],"SetAttr",il[writes[0]]["Offset"],"Finalize",il[finish]["Offset"],"Guard",il[guards[0]]["Offset"],"public owner",published[0][1]["Offset"],";旧普通物理PE等同",flush=True)
if __name__=="__main__":main()
