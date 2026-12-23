"""实际PE：左端类对象取值与外部迭代；真实生成器构建/恢复读取模块字段，最终公开类。"""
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
    assert norm(read(old,"control","old"))==norm(read(new,"control","new")),"普通genexpr/普通类的物理PE应等同"
    rows=read(new,"eager","new")
    for m in rows:
        if any("Eager" in str(i["Arg"]) or "PyGenerator::" in str(i["Arg"]) for i in m["IL"]):
            print(m["Name"],[(i["Offset"],i["Op"],i["Arg"]) for i in m["IL"]],flush=True)
    def call(i,name):return i["Op"]=="call" and name in str(i["Arg"])
    def slot(i,prefix="ldloc"):
        op=i["Op"]
        if op.startswith(prefix+".") and op[-1].isdigit():return int(op[-1])
        return i["Arg"] if op in (prefix,prefix+".s") else None
    hits=[(m,j) for m in rows for j,i in enumerate(m["IL"]) if call(i,"PyOps::FinalizeOrdinaryClass[")]
    assert len(hits)==1,hits
    m,finish=hits[0];il=m["IL"]
    owner=slot(il[finish-1]);assert owner is not None
    gets=[j for j,i in enumerate(il) if call(i,"PyOps::ClassNamespaceGet[") and j>=2 and il[j-1]["Arg"]=="source" and slot(il[j-2])==owner]
    starts=[j for j,i in enumerate(il) if call(i,"PyOps::IterStart[")]
    assert len(gets)==len(starts)==1 and gets[0]<starts[0]<finish,(gets,starts)
    # 真实class source捕获进入同一cursor，再送入实际genexpr函数对象。
    source_local=slot(il[gets[0]+1],"stloc")
    cursor=slot(il[starts[0]+1],"stloc")
    assert source_local is not None and slot(il[starts[0]-1])==source_local and cursor is not None
    calls=[j for j,i in enumerate(il) if any(call(i,f"{target}::CallValue1[") for target in ("PyPic","PyOps")) and j>=2 and slot(il[j-1])==cursor]
    assert len(calls)==1 and starts[0]<calls[0]<finish,calls
    target=slot(il[calls[0]-2]);assert target is not None
    gen_functions=[j for j,i in enumerate(il[:starts[0]]) if i["Op"]=="newobj" and "PyFunction::.ctor" in str(i["Arg"]) and slot(il[j+1],"stloc")==target]
    assert len(gen_functions)==1,gen_functions
    ctor=gen_functions[0]
    thunk_refs=[i["Arg"] for i in il[max(0,ctor-30):ctor] if i["Op"]=="ldftn"]
    assert len(thunk_refs)==1 and any(i["Op"]=="ldstr" and i["Arg"]=="<genexpr>" for i in il[max(0,ctor-30):ctor]),thunk_refs
    thunk=[r for r in rows if r["Name"]==thunk_refs[0]]
    factories=[r for r in rows if r is not m and any(i["Op"]=="newobj" and "PyGenerator::.ctor" in str(i["Arg"]) for i in r["IL"])]
    assert len(thunk)==len(factories)==1 and any(i["Op"]=="call" and i["Arg"]==factories[0]["Name"] for i in thunk[0]["IL"]),(thunk,factories)
    writes=[j for j,i in enumerate(il) if any(call(i,f"{target}::SetAttr[") for target in ("PyOps","PyPic")) and any(x["Op"]=="ldstr" and x["Arg"]=="items" for x in il[max(0,j-8):j])]
    guards=[j for j,i in enumerate(il) if call(i,"PyModuleInstances::ClassCellGuard[")]
    assert len(writes)==len(guards)==1 and starts[0]<writes[0]<finish<guards[0] and slot(il[guards[0]-1])==owner,(writes,guards)
    stores=[(j,i) for j,i in enumerate(il) if i["Op"]=="stsfld" and re.search(r"__mv\d+_Eager:",str(i["Arg"]))]
    before=[(j,i) for j,i in stores if j<guards[0]]
    pub=[(j,i) for j,i in stores if j>guards[0]]
    assert len(before)==2 and len(pub)==1 and all(i["Arg"]==pub[0][1]["Arg"] for _,i in before),stores
    assert il[before[0][0]-1]["Op"]=="ldnull",before
    oldstore=before[1][0]
    prior=slot(il[oldstore-1])
    assert prior is not None and slot(il[oldstore-2],"stloc")==prior and il[oldstore-3]["Op"]=="ldstr" and il[oldstore-3]["Arg"]=="old",il[oldstore-5:oldstore+1]
    field=pub[0][1]["Arg"]
    resume=[r for r in rows if r is not m and any(call(i,"PyOps::IterNextOk[") for i in r["IL"])]
    assert len(resume)==1 and any(i["Op"]=="ldftn" and i["Arg"]==resume[0]["Name"] for i in factories[0]["IL"]),resume
    resume_il=resume[0]["IL"]
    reads=[j for j,i in enumerate(resume_il) if i["Op"]=="ldsfld" and i["Arg"]==field and resume_il[j+1]["Op"]=="ldstr" and resume_il[j+1]["Arg"]=="Eager" and call(resume_il[j+2],"PyErrors::LoadName[")]
    assert len(reads)==1 and not any(call(i,"PyOps::ClassNamespaceGet[") for i in resume_il),resume
    # 同一个外层RHS中，生成器结束后的尾项仍应读类上真实的同名属性，与resume区分。
    outer_shadow=[j for j,i in enumerate(il) if call(i,"PyOps::ClassNamespaceGet[") and j>=2 and il[j-1]["Arg"]=="Eager" and slot(il[j-2])==owner]
    assert len(outer_shadow)==1 and calls[0]<outer_shadow[0]<writes[0] and slot(il[writes[0]-3])==owner,(outer_shadow,writes)
    internal=[(j,i) for j,i in enumerate(il) if guards[0]<j<pub[0][0] and i["Op"]=="stsfld" and "__class_" in str(i["Arg"]) and slot(il[j-1])==owner]
    assert len(internal)==1 and all(i["Arg"] not in [x["Arg"] for x in il[:guards[0]] if x["Op"]=="stsfld"] for _,i in internal),internal
    producer=il[pub[0][0]-1]
    assert slot(producer)==owner or producer["Op"]=="ldsfld" and producer["Arg"]==internal[0][1]["Arg"],producer
    print("实际PE：当前class owner",owner,"ClassNamespaceGet",il[gets[0]]["Offset"],"IterStart",il[starts[0]]["Offset"],"SetAttr(items)",il[writes[0]]["Offset"],"Finalize",il[finish]["Offset"],"Guard",il[guards[0]]["Offset"],"publishes",pub[0][1]["Offset"],"；真实generator.resume同模块字段，旧普通PE等同",flush=True)
if __name__=="__main__":main()
